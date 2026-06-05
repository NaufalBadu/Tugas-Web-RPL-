"""
app.py — rumahkita.id
Flask backbone: routes, auth, API endpoints, blueprint registration
"""

import os, sqlite3, json
from functools import wraps
from datetime import datetime, timedelta

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, jsonify, g
)
from werkzeug.security import generate_password_hash, check_password_hash

# ── App factory ───────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'rumahkita-dev-secret-2025')
app.config['DATABASE'] = os.path.join(app.root_path, 'rumahku.db')
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

# ================================================================
#  DATABASE
# ================================================================
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db: db.close()

def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rv  = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv

def execute(sql, args=()):
    db  = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid

def init_db():
    schema = os.path.join(app.root_path, 'schema_rumahku.sql')
    db = sqlite3.connect(app.config['DATABASE'])
    db.execute("PRAGMA foreign_keys = ON")
    with open(schema, 'r', encoding='utf-8') as f:
        db.executescript(f.read())
    db.commit()
    db.close()
    print("✅ Database diinisialisasi.")

# CLI command: flask init-db
@app.cli.command('init-db')
def init_db_command():
    init_db()
    print('Database siap.')

# ================================================================
#  AUTH HELPERS
# ================================================================
def get_current_user():
    uid = session.get('user_id')
    if not uid: return None
    return query("SELECT * FROM pengguna WHERE id_pengguna=?", (uid,), one=True)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            flash('Silakan masuk terlebih dahulu.', 'error')
            return redirect(url_for('auth_login'))
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = get_current_user()
            if not user or user['peran'] not in roles:
                flash('Akses ditolak.', 'error')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated
    return decorator

# Context processor: inject user + cart count into every template
@app.context_processor
def inject_globals():
    user = get_current_user()
    cart_count = 0
    if user:
        row = query(
            """SELECT COALESCE(SUM(jumlah),0) AS n FROM item_transaksi it
               JOIN transaksi t ON it.id_transaksi=t.id_transaksi
               WHERE t.id_pengguna=? AND t.status='menunggu'""",
            (user['id_pengguna'],), one=True
        )
        cart_count = row['n'] if row else 0
    return dict(current_user=user, cart_count=cart_count)

# ================================================================
#  HELPERS
# ================================================================
EMOJI_MAP = {
    'Cleaning Spray':'🧹','Extension Cords':'💡','Plant Fertilizer':'🌿',
    'Trash Cans':'🪣','Sponges':'🧽','Air Freshener':'🌸',
    'Power Strips':'🔌','Laundry Detergent':'🧴','Garden Hose':'🌿',
    'Dish Soap':'🫧','Paper Towels':'🧻','Lawn Mower':'🚜',
    'Trash Bags':'🗑','Cleaning Rags':'🧺','Vinegar':'🧴',
    'Light Bulbs':'💡','Broom':'🧹','Dustpan':'🧹',
    'Vacuum Cleaner':'🌡️','Olive Oil':'🫒',
}
def get_emoji(name):
    for k, v in EMOJI_MAP.items():
        if k.lower() in name.lower(): return v
    return '📦'

def paginate(items_query, page, per_page=20):
    offset = (page - 1) * per_page
    return items_query + f' LIMIT {per_page} OFFSET {offset}'

# ================================================================
#  MAIN ROUTES
# ================================================================

@app.route('/')
def index():
    # Hidden gems
    hidden_gems = query("""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai),1) AS rata_ulasan
        FROM produk p
        JOIN subkategori s  ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg    ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN ulasan u  ON p.id_produk=u.id_produk
        WHERE p.adalah_hidden_gem=1
        GROUP BY p.id_produk ORDER BY p.skor_gem DESC LIMIT 10
    """)
    # Trending (most transacted)
    produk_trending = query("""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               COUNT(it.id_item) AS jumlah_beli,
               ROUND(AVG(u.nilai),1) AS rata_ulasan,
               COUNT(u.id_ulasan) AS jumlah_ulasan
        FROM produk p
        JOIN subkategori s  ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg    ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN item_transaksi it ON p.id_produk=it.id_produk
        LEFT JOIN ulasan u  ON p.id_produk=u.id_produk
        GROUP BY p.id_produk ORDER BY jumlah_beli DESC LIMIT 8
    """)
    # New products
    produk_baru = query("""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai),1) AS rata_ulasan
        FROM produk p
        JOIN subkategori s  ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg    ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN ulasan u  ON p.id_produk=u.id_produk
        GROUP BY p.id_produk ORDER BY p.dibuat_pada DESC LIMIT 8
    """)
    # Rekomendasi (jika login)
    rekomendasi = []
    user = get_current_user()
    if user:
        rekomendasi = query("""
            SELECT r.label_alasan, r.skor, p.id_produk, p.nama_produk,
                   p.harga_usd, p.adalah_hidden_gem, s.nama AS subkategori
            FROM rekomendasi r
            JOIN produk p ON r.id_produk=p.id_produk
            JOIN subkategori s ON p.id_subkategori=s.id_subkategori
            WHERE r.id_pengguna=? ORDER BY r.skor DESC LIMIT 8
        """, (user['id_pengguna'],))

    gem_count = query("SELECT COUNT(*) AS n FROM produk WHERE adalah_hidden_gem=1", one=True)
    gem_count = gem_count['n'] if gem_count else 0

    # attach emoji
    for rows in [hidden_gems, produk_trending, produk_baru, rekomendasi]:
        for r in rows:
            r = dict(r)
            r['emoji'] = get_emoji(r.get('nama_produk',''))

    return render_template('index.html',
        hidden_gems=hidden_gems,
        produk_trending=produk_trending,
        produk_baru=produk_baru,
        rekomendasi=rekomendasi,
        gem_count=gem_count,
    )

# ── Search / Cari ─────────────────────────────────────────────
@app.route('/cari')
def cari():
    q          = request.args.get('q', '').strip()
    kategori   = request.args.get('kategori', '')
    sub        = request.args.get('sub', '')
    hidden_gem = request.args.get('hidden_gem', '')
    promo      = request.args.get('promo', '')
    min_price  = request.args.get('min_price', type=float)
    max_price  = request.args.get('max_price', type=float)
    sort       = request.args.get('sort', 'rekomendasi')
    page       = request.args.get('page', 1, type=int)
    per_page   = 20

    conditions, args = [], []
    if q:
        conditions.append("p.nama_produk LIKE ?"); args.append(f'%{q}%')
    if kategori and kategori != 'Semua':
        conditions.append("k.nama=?"); args.append(kategori)
    if sub:
        conditions.append("s.nama=?"); args.append(sub)
    if hidden_gem:
        conditions.append("p.adalah_hidden_gem=1")
    if promo:
        conditions.append("EXISTS(SELECT 1 FROM transaksi t JOIN item_transaksi it ON t.id_transaksi=it.id_transaksi WHERE it.id_produk=p.id_produk AND t.diskon_diterapkan=1)")
    if min_price is not None:
        conditions.append("p.harga_usd>=?"); args.append(min_price)
    if max_price is not None:
        conditions.append("p.harga_usd<=?"); args.append(max_price)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    sort_map = {
        'terlaris':   'jumlah_beli DESC',
        'terbaru':    'p.dibuat_pada DESC',
        'harga_asc':  'p.harga_usd ASC',
        'harga_desc': 'p.harga_usd DESC',
        'rating':     'rata_ulasan DESC',
        'rekomendasi':'p.adalah_hidden_gem DESC, p.skor_gem DESC',
    }
    order = sort_map.get(sort, 'p.adalah_hidden_gem DESC, p.skor_gem DESC')

    base_sql = f"""
        FROM produk p
        JOIN subkategori s  ON p.id_subkategori=s.id_subkategori
        JOIN kategori k     ON s.id_kategori=k.id_kategori
        JOIN pedagang pg    ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN item_transaksi it ON p.id_produk=it.id_produk
        LEFT JOIN ulasan u  ON p.id_produk=u.id_produk
        {where}
        GROUP BY p.id_produk
    """
    count_row   = query(f"SELECT COUNT(DISTINCT p.id_produk) AS n {base_sql}", args, one=True)
    total       = count_row['n'] if count_row else 0
    offset      = (page - 1) * per_page
    produk_list = query(
        f"""SELECT p.*, k.nama AS kategori, s.nama AS subkategori, pg.nama_toko,
                   COUNT(it.id_item) AS jumlah_beli,
                   ROUND(AVG(u.nilai),1) AS rata_ulasan,
                   COUNT(u.id_ulasan) AS jumlah_ulasan
            {base_sql} ORDER BY {order} LIMIT ? OFFSET ?""",
        args + [per_page, offset]
    )
    for p in produk_list:
        p = dict(p); p['emoji'] = get_emoji(p.get('nama_produk',''))

    return render_template('cari.html',
        produk_list=produk_list, total_produk=total,
        page=page, per_page=per_page,
    )

# ── Product detail ────────────────────────────────────────────
@app.route('/produk/<int:id>')
def produk_detail(id):
    produk = query("""
        SELECT p.*, k.nama AS kategori, s.nama AS subkategori,
               pg.nama_toko, pg.kota, pg.jenis_toko,
               ROUND(AVG(u.nilai),1) AS rata_ulasan,
               COUNT(u.id_ulasan) AS jumlah_ulasan
        FROM produk p
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN kategori k    ON s.id_kategori=k.id_kategori
        JOIN pedagang pg   ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN ulasan u ON p.id_produk=u.id_produk
        WHERE p.id_produk=? GROUP BY p.id_produk
    """, (id,), one=True)

    if not produk:
        flash('Produk tidak ditemukan.', 'error')
        return redirect(url_for('index'))

    # Recommendations
    rekomendasi = query("""
        SELECT p2.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai),1) AS rata_ulasan
        FROM produk p2
        JOIN subkategori s  ON p2.id_subkategori=s.id_subkategori
        JOIN pedagang pg    ON p2.id_pedagang=pg.id_pedagang
        LEFT JOIN ulasan u  ON p2.id_produk=u.id_produk
        WHERE p2.id_subkategori=(SELECT id_subkategori FROM produk WHERE id_produk=?)
          AND p2.id_produk != ?
        GROUP BY p2.id_produk ORDER BY p2.skor_gem DESC LIMIT 10
    """, (id, id))

    for r in rekomendasi:
        r = dict(r); r['emoji'] = get_emoji(r.get('nama_produk',''))

    # Wishlist ids
    wishlist_ids = []
    user = get_current_user()
    if user:
        rows = query("SELECT id_produk FROM rekomendasi WHERE id_pengguna=?",
                     (user['id_pengguna'],))
        wishlist_ids = [r['id_produk'] for r in rows]

    produk = dict(produk)
    produk['emoji'] = get_emoji(produk.get('nama_produk',''))

    return render_template('produk.html',
        produk=produk, rekomendasi=rekomendasi, wishlist_ids=wishlist_ids
    )

# ================================================================
#  AUTH ROUTES
# ================================================================

@app.route('/masuk', methods=['GET','POST'])
def auth_login():
    if session.get('user_id'):
        return redirect(url_for('index'))
    if request.method == 'POST':
        email     = request.form.get('email','').strip().lower()
        password  = request.form.get('kata_sandi','')
        ingat     = request.form.get('ingat_saya')
        user = query("SELECT * FROM pengguna WHERE email=?", (email,), one=True)
        if user and check_password_hash(user['kata_sandi'], password):
            session.permanent = bool(ingat)
            session['user_id'] = user['id_pengguna']
            flash(f'Selamat datang kembali, {user["nama"]}! 👋', 'success')
            nxt = request.args.get('next', url_for('index'))
            return redirect(nxt)
        flash('Email atau kata sandi salah.', 'error')
    return render_template('auth/login.html')

@app.route('/daftar', methods=['GET','POST'])
def auth_daftar():
    if session.get('user_id'):
        return redirect(url_for('index'))
    if request.method == 'POST':
        nama      = request.form.get('nama','').strip()
        email     = request.form.get('email','').strip().lower()
        password  = request.form.get('kata_sandi','')
        konfirm   = request.form.get('konfirmasi','')
        peran     = request.form.get('peran', 'pembeli')
        kota      = request.form.get('kota','')

        # Validasi
        if len(nama) < 2:
            flash('Nama terlalu pendek.', 'error')
        elif len(password) < 8:
            flash('Kata sandi minimal 8 karakter.', 'error')
        elif password != konfirm:
            flash('Kata sandi tidak cocok.', 'error')
        elif query("SELECT id_pengguna FROM pengguna WHERE email=?", (email,), one=True):
            flash('Email sudah terdaftar.', 'error')
        else:
            uid = execute(
                "INSERT INTO pengguna (nama,email,kata_sandi,peran,kota) VALUES (?,?,?,?,?)",
                (nama, email, generate_password_hash(password), peran, kota)
            )
            if peran == 'pedagang':
                execute(
                    "INSERT INTO pedagang (id_pengguna,nama_toko,kota,status) VALUES (?,?,?,'aktif')",
                    (uid, f'Toko {nama}', kota)
                )
            session['user_id'] = uid
            flash(f'Akun berhasil dibuat! Selamat datang, {nama} 🎉', 'success')
            return redirect(url_for('index'))
    return render_template('auth/daftar.html')

@app.route('/keluar')
def auth_logout():
    session.clear()
    flash('Kamu berhasil keluar.', 'info')
    return redirect(url_for('index'))

# ================================================================
#  CART ROUTES
# ================================================================

def get_or_create_cart(user_id):
    """Ambil transaksi aktif (status=menunggu) atau buat baru."""
    cart = query(
        "SELECT * FROM transaksi WHERE id_pengguna=? AND status='menunggu'",
        (user_id,), one=True
    )
    if not cart:
        cart_id = execute(
            "INSERT INTO transaksi (id_pengguna,metode_bayar,total_usd,status) VALUES (?,'Transfer Bank',0,'menunggu')",
            (user_id,)
        )
        return cart_id
    return cart['id_transaksi']

@app.route('/keranjang')
@login_required
def keranjang():
    user  = get_current_user()
    items = query("""
        SELECT it.*, p.nama_produk, p.harga_usd, p.adalah_hidden_gem,
               s.nama AS subkategori, pg.nama_toko
        FROM item_transaksi it
        JOIN produk p     ON it.id_produk=p.id_produk
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg  ON p.id_pedagang=pg.id_pedagang
        JOIN transaksi t  ON it.id_transaksi=t.id_transaksi
        WHERE t.id_pengguna=? AND t.status='menunggu'
    """, (user['id_pengguna'],))

    total = sum(i['harga_usd'] * i['jumlah'] for i in items)
    return render_template('keranjang.html', items=items, total=total)

@app.route('/checkout', methods=['GET','POST'])
@login_required
def checkout():
    user  = get_current_user()
    items = query("""
        SELECT it.*, p.nama_produk, p.harga_usd,
               s.nama AS subkategori, pg.nama_toko
        FROM item_transaksi it
        JOIN produk p    ON it.id_produk=p.id_produk
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        WHERE t.id_pengguna=? AND t.status='menunggu'
    """, (user['id_pengguna'],))

    if not items:
        flash('Keranjang kosong.', 'info')
        return redirect(url_for('keranjang'))

    if request.method == 'POST':
        alamat = request.form.get('alamat','')
        kota   = request.form.get('kota','')
        cart_id = get_or_create_cart(user['id_pengguna'])
        execute("INSERT INTO pesanan (id_transaksi,alamat_kirim,kota_kirim,status_pesanan) VALUES (?,?,?,'diproses')",
                (cart_id, alamat, kota))
        return redirect(url_for('pembayaran', id_transaksi=cart_id))

    total = sum(i['harga_usd'] * i['jumlah'] for i in items)
    return render_template('checkout.html', items=items, total=total)

@app.route('/pembayaran/<int:id_transaksi>')
@login_required
def pembayaran(id_transaksi):
    user = get_current_user()
    trx  = query("SELECT * FROM transaksi WHERE id_transaksi=? AND id_pengguna=?",
                 (id_transaksi, user['id_pengguna']), one=True)
    if not trx:
        flash('Transaksi tidak ditemukan.', 'error')
        return redirect(url_for('index'))
    items = query("""
        SELECT it.*, p.nama_produk FROM item_transaksi it
        JOIN produk p ON it.id_produk=p.id_produk
        WHERE it.id_transaksi=?
    """, (id_transaksi,))
    return render_template('pembayaran.html', transaksi=trx, items=items)

# ================================================================
#  API ENDPOINTS
# ================================================================

@app.route('/api/cart/add', methods=['POST'])
@login_required
def api_cart_add():
    data      = request.get_json() or {}
    id_produk = data.get('id_produk')
    jumlah    = max(1, int(data.get('jumlah', 1)))
    user      = get_current_user()

    produk = query("SELECT * FROM produk WHERE id_produk=?", (id_produk,), one=True)
    if not produk:
        return jsonify(ok=False, msg='Produk tidak ditemukan')
    if produk['stok'] < jumlah:
        return jsonify(ok=False, msg=f'Stok tidak cukup (tersisa {produk["stok"]})')

    cart_id = get_or_create_cart(user['id_pengguna'])
    existing = query(
        "SELECT * FROM item_transaksi WHERE id_transaksi=? AND id_produk=?",
        (cart_id, id_produk), one=True
    )
    if existing:
        new_qty = existing['jumlah'] + jumlah
        execute("UPDATE item_transaksi SET jumlah=? WHERE id_item=?",
                (min(new_qty, produk['stok']), existing['id_item']))
    else:
        execute(
            "INSERT INTO item_transaksi (id_transaksi,id_produk,jumlah,harga_satuan_usd) VALUES (?,?,?,?)",
            (cart_id, id_produk, jumlah, produk['harga_usd'])
        )
    # Update total
    total = query(
        "SELECT SUM(it.jumlah * it.harga_satuan_usd) AS t FROM item_transaksi it WHERE it.id_transaksi=?",
        (cart_id,), one=True
    )
    execute("UPDATE transaksi SET total_usd=? WHERE id_transaksi=?",
            (total['t'] or 0, cart_id))
    return jsonify(ok=True, msg='Produk ditambahkan ke keranjang')

@app.route('/api/cart/count')
@login_required
def api_cart_count():
    user = get_current_user()
    row  = query("""
        SELECT COALESCE(SUM(it.jumlah),0) AS n
        FROM item_transaksi it
        JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        WHERE t.id_pengguna=? AND t.status='menunggu'
    """, (user['id_pengguna'],), one=True)
    return jsonify(count=row['n'] if row else 0)

@app.route('/api/payment/simulate', methods=['POST'])
@login_required
def api_payment_simulate():
    data        = request.get_json() or {}
    id_transaksi = data.get('id_transaksi')
    metode       = data.get('metode_bayar', 'Transfer Bank')
    user         = get_current_user()

    trx = query("SELECT * FROM transaksi WHERE id_transaksi=? AND id_pengguna=?",
                (id_transaksi, user['id_pengguna']), one=True)
    if not trx:
        return jsonify(ok=False, msg='Transaksi tidak ditemukan')
    if trx['status'] != 'menunggu':
        return jsonify(ok=False, msg='Transaksi sudah diproses')

    execute("UPDATE transaksi SET status='dibayar', metode_bayar=? WHERE id_transaksi=?",
            (metode, id_transaksi))
    execute("UPDATE pesanan SET status_pesanan='diproses' WHERE id_transaksi=?",
            (id_transaksi,))
    return jsonify(ok=True, redirect=url_for('status_pesanan', id=id_transaksi))

@app.route('/api/wishlist/toggle', methods=['POST'])
@login_required
def api_wishlist_toggle():
    # Wishlist disimpan di localStorage, endpoint ini opsional untuk sync server
    return jsonify(ok=True)

@app.route('/api/produk/search')
def api_produk_search():
    q     = request.args.get('q','').strip()
    limit = min(int(request.args.get('limit', 8)), 20)
    if not q:
        return jsonify([])
    rows = query("""
        SELECT p.id_produk, p.nama_produk, p.harga_usd, p.adalah_hidden_gem,
               s.nama AS subkategori
        FROM produk p
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        WHERE p.nama_produk LIKE ?
        ORDER BY p.skor_gem DESC LIMIT ?
    """, (f'%{q}%', limit))
    return jsonify([dict(r) for r in rows])

@app.route('/api/ulasan/tambah', methods=['POST'])
@login_required
def api_tambah_ulasan():
    data      = request.get_json() or {}
    id_produk = data.get('id_produk')
    nilai     = int(data.get('nilai', 5))
    komentar  = data.get('komentar','')
    user      = get_current_user()

    if not (1 <= nilai <= 5):
        return jsonify(ok=False, msg='Nilai harus 1-5')
    existing = query("SELECT id_ulasan FROM ulasan WHERE id_pengguna=? AND id_produk=?",
                     (user['id_pengguna'], id_produk), one=True)
    if existing:
        execute("UPDATE ulasan SET nilai=?, komentar=? WHERE id_ulasan=?",
                (nilai, komentar, existing['id_ulasan']))
    else:
        execute("INSERT INTO ulasan (id_pengguna,id_produk,nilai,komentar) VALUES (?,?,?,?)",
                (user['id_pengguna'], id_produk, nilai, komentar))
    return jsonify(ok=True, msg='Ulasan berhasil disimpan')

# ================================================================
#  MISC ROUTES
# ================================================================

@app.route('/pesanan/<int:id>')
@login_required
def status_pesanan(id):
    user = get_current_user()
    trx  = query("""
        SELECT t.*, p.alamat_kirim, p.kota_kirim, p.status_pesanan, p.diperbarui_pada
        FROM transaksi t
        LEFT JOIN pesanan p ON t.id_transaksi=p.id_transaksi
        WHERE t.id_transaksi=? AND t.id_pengguna=?
    """, (id, user['id_pengguna']), one=True)
    if not trx:
        flash('Pesanan tidak ditemukan.', 'error')
        return redirect(url_for('index'))
    items = query("""
        SELECT it.*, p.nama_produk, p.harga_usd
        FROM item_transaksi it JOIN produk p ON it.id_produk=p.id_produk
        WHERE it.id_transaksi=?
    """, (id,))
    return render_template('status_pesanan.html', transaksi=trx, items=items)

# ── Placeholder routes (untuk url_for di templates) ───────────
@app.route('/pedagang/daftar')
def pedagang_daftar_toko():
    return redirect(url_for('auth_daftar') + '?peran=pedagang')

@app.route('/pedagang/dashboard')
@login_required
def pedagang_dashboard():
    return render_template('pedagang/dashboard.html')

@app.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    return render_template('admin/dashboard.html')

@app.route('/profil')
@login_required
def pembeli_profil():
    return render_template('pembeli/profil.html')

@app.route('/pesanan-saya')
@login_required
def pembeli_pesanan():
    user  = get_current_user()
    trxs  = query("""
        SELECT t.*, p.status_pesanan
        FROM transaksi t LEFT JOIN pesanan p ON t.id_transaksi=p.id_transaksi
        WHERE t.id_pengguna=? AND t.status != 'menunggu'
        ORDER BY t.tanggal DESC
    """, (user['id_pengguna'],))
    return render_template('pembeli/pesanan.html', transaksi_list=trxs)

@app.route('/wishlist')
@login_required
def pembeli_wishlist():
    return render_template('pembeli/wishlist.html')

# ── url_for aliases expected by base.html ─────────────────────
app.add_url_rule('/masuk',          endpoint='auth.login',         view_func=auth_login)
app.add_url_rule('/daftar',         endpoint='auth.daftar',        view_func=auth_daftar)
app.add_url_rule('/keluar',         endpoint='auth.logout',        view_func=auth_logout)
app.add_url_rule('/pedagang/daftar',endpoint='pedagang.daftar_toko',view_func=pedagang_daftar_toko)
app.add_url_rule('/pedagang/dashboard',endpoint='pedagang.dashboard',view_func=pedagang_dashboard)
app.add_url_rule('/admin/dashboard',endpoint='admin.dashboard',    view_func=admin_dashboard)
app.add_url_rule('/profil',         endpoint='pembeli.profil',     view_func=pembeli_profil)
app.add_url_rule('/pesanan-saya',   endpoint='pembeli.pesanan',    view_func=pembeli_pesanan)
app.add_url_rule('/wishlist',       endpoint='pembeli.wishlist',   view_func=pembeli_wishlist)

# ================================================================
#  ERROR HANDLERS
# ================================================================

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

if __name__ == '__main__':
    if not os.path.exists(app.config['DATABASE']):
        print("Database belum ada, inisialisasi...")
        with app.app_context():
            init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
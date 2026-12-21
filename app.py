"""
app.py — rumahkita.id
Flask backbone: routes, auth, API endpoints, blueprint registration
"""

import os, sqlite3, json, secrets
from urllib.parse import urlsplit
from functools import wraps
from datetime import datetime, timedelta, date

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, jsonify, g
)
from werkzeug.security import generate_password_hash, check_password_hash
from recommender import recommend_product_ids

# ── App factory ───────────────────────────────────────────────
app = Flask(__name__)
# Tanpa SECRET_KEY di environment, kunci acak dibuat tiap kali server dijalankan
# (pengguna harus login ulang setelah server restart).
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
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
#  CSRF
# ================================================================
def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_urlsafe(32)
    return session['_csrf']

app.jinja_env.globals['csrf_token'] = csrf_token

@app.before_request
def periksa_csrf():
    if request.method not in ('POST', 'PUT', 'PATCH', 'DELETE'):
        return
    kirim = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token', '')
    asli  = session.get('_csrf', '')
    if asli and secrets.compare_digest(kirim.encode(), asli.encode()):
        return
    pesan = 'Sesi formulir tidak valid. Muat ulang halaman lalu coba lagi.'
    if request.path.startswith('/api/'):
        return jsonify(ok=False, msg=pesan), 400
    flash(pesan, 'error')
    return redirect(request.path)

def url_aman(tujuan):
    """Hanya izinkan pengalihan ke halaman di situs ini."""
    if not tujuan or not tujuan.startswith('/') or tujuan.startswith('//'):
        return False
    if '\\' in tujuan or any(ord(c) < 32 for c in tujuan):
        return False
    bagian = urlsplit(tujuan)
    return not bagian.scheme and not bagian.netloc

# ================================================================
#  AUTH HELPERS
# ================================================================
_skema_siap = set()

@app.before_request
def siapkan_tabel_tambahan():
    """Buat tabel baru pada database lama tanpa menghapus data."""
    path = app.config['DATABASE']
    if path in _skema_siap:
        return
    db = get_db()
    db.execute("""CREATE TABLE IF NOT EXISTS wishlist (
        id_pengguna INTEGER NOT NULL REFERENCES pengguna(id_pengguna) ON DELETE CASCADE,
        id_produk   INTEGER NOT NULL REFERENCES produk(id_produk) ON DELETE CASCADE,
        dibuat_pada DATETIME DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (id_pengguna, id_produk))""")
    db.commit()
    _skema_siap.add(path)

# Keranjang = transaksi 'menunggu' yang belum dibuatkan pesanan.
KERANJANG = ("t.status='menunggu' AND NOT EXISTS "
             "(SELECT 1 FROM pesanan ps WHERE ps.id_transaksi=t.id_transaksi)")

KUPON = {'UMKM10': 10, 'HIDDEN5': 5, 'RUMAHKITA': 15}

def ongkos_kirim(metode, subtotal):
    if metode == 'express':
        return 18.0
    if metode == 'same_day':
        return 25.0
    return 0.0 if subtotal >= 150 else 8.0

def get_current_user():
    uid = session.get('user_id')
    if not uid: return None
    return query("SELECT * FROM pengguna WHERE id_pengguna=?", (uid,), one=True)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            if request.path.startswith('/api/'):
                return jsonify(ok=False, msg='Silakan masuk terlebih dahulu.'), 401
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
    wishlist_ids = []
    if user:
        row = query(
            f"""SELECT COALESCE(SUM(jumlah),0) AS n FROM item_transaksi it
               JOIN transaksi t ON it.id_transaksi=t.id_transaksi
               WHERE t.id_pengguna=? AND {KERANJANG}""",
            (user['id_pengguna'],), one=True
        )
        cart_count = row['n'] if row else 0
        wishlist_ids = [r['id_produk'] for r in query(
            "SELECT id_produk FROM wishlist WHERE id_pengguna=?", (user['id_pengguna'],))]
    return dict(current_user=user, cart_count=cart_count, wishlist_ids=wishlist_ids)

# ================================================================
#  HELPERS
# ================================================================
def get_emoji(name):
    return '📦'

def paginate(items_query, page, per_page=20):
    offset = (page - 1) * per_page
    return items_query + f' LIMIT {per_page} OFFSET {offset}'

def rows_with_emoji(rows):
    enriched = []
    for row in rows:
        item = dict(row)
        item['emoji'] = get_emoji(item.get('nama_produk', ''))
        enriched.append(item)
    return enriched

def rows_as_dicts(rows):
    return [dict(row) for row in rows]

def row_as_dict(row):
    return dict(row) if row else None

# ================================================================
#  MAIN ROUTES
# ================================================================

@app.route('/')
def index():
    # Hidden gems
    hidden_gems = query("""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai),1) AS rata_ulasan,
               COUNT(u.id_ulasan) AS jumlah_ulasan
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
               ROUND(AVG(u.nilai),1) AS rata_ulasan,
               COUNT(u.id_ulasan) AS jumlah_ulasan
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
                   p.harga_usd, p.adalah_hidden_gem, s.nama AS subkategori,
                   pg.nama_toko, ROUND(AVG(u.nilai),1) AS rata_ulasan,
                   COUNT(u.id_ulasan) AS jumlah_ulasan
            FROM rekomendasi r
            JOIN produk p ON r.id_produk=p.id_produk
            JOIN subkategori s ON p.id_subkategori=s.id_subkategori
            JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
            LEFT JOIN ulasan u ON p.id_produk=u.id_produk
            WHERE r.id_pengguna=?
            GROUP BY r.id_rekomendasi, p.id_produk
            ORDER BY r.skor DESC LIMIT 8
        """, (user['id_pengguna'],))

    gem_count = query("SELECT COUNT(*) AS n FROM produk WHERE adalah_hidden_gem=1", one=True)
    gem_count = gem_count['n'] if gem_count else 0
    total_produk = query("SELECT COUNT(*) AS n FROM produk", one=True)
    total_produk = total_produk['n'] if total_produk else 0

    # attach emoji
    hidden_gems = rows_with_emoji(hidden_gems)
    produk_trending = rows_with_emoji(produk_trending)
    produk_baru = rows_with_emoji(produk_baru)
    rekomendasi = rows_with_emoji(rekomendasi)
    produk_utama = rekomendasi or hidden_gems or produk_trending or produk_baru

    return render_template('index.html',
        hidden_gems=hidden_gems,
        produk_trending=produk_trending,
        produk_baru=produk_baru,
        rekomendasi=rekomendasi,
        produk_utama=produk_utama,
        gem_count=gem_count,
        total_produk=total_produk,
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
    if request.args.get('stok'):
        conditions.append("p.stok > 0")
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
    count_row = query(
        f"SELECT COUNT(*) AS n FROM (SELECT p.id_produk {base_sql}) AS hasil",
        args,
        one=True,
    )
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
    produk_list = rows_with_emoji(produk_list)
    filter_categories = rows_as_dicts(query("""
        SELECT k.nama, COUNT(p.id_produk) AS jumlah
        FROM kategori k
        LEFT JOIN subkategori s ON s.id_kategori=k.id_kategori
        LEFT JOIN produk p ON p.id_subkategori=s.id_subkategori
        GROUP BY k.id_kategori
        HAVING COUNT(p.id_produk) > 0
        ORDER BY k.id_kategori
    """))
    category_counts = {
        row['nama']: row['jumlah']
        for row in filter_categories
    }
    filter_subcategories = rows_as_dicts(query("""
        SELECT k.nama AS kategori, s.nama, COUNT(p.id_produk) AS jumlah
        FROM subkategori s
        JOIN kategori k ON s.id_kategori=k.id_kategori
        JOIN produk p ON p.id_subkategori=s.id_subkategori
        WHERE (? = '' OR k.nama = ?)
        GROUP BY s.id_subkategori
        HAVING COUNT(p.id_produk) > 0
        ORDER BY k.id_kategori, s.id_subkategori
    """, (kategori, kategori)))
    catalog_total = sum(category_counts.values())

    return render_template('cari.html',
        produk_list=produk_list, total_produk=total,
        catalog_total=catalog_total, category_counts=category_counts,
        filter_categories=filter_categories,
        filter_subcategories=filter_subcategories,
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

    # Recommendations from the DS model, filtered to products in the database.
    semua_produk = [
        dict(row) for row in query("SELECT id_produk, nama_produk FROM produk")
    ]
    rekomendasi_model = recommend_product_ids(
        dict(produk), semua_produk, limit=10
    )

    rekomendasi = []
    if rekomendasi_model:
        rec_ids = [product_id for product_id, _, _ in rekomendasi_model]
        placeholders = ",".join("?" for _ in rec_ids)
        rows = query(f"""
            SELECT p2.*, s.nama AS subkategori, pg.nama_toko,
                   ROUND(AVG(u.nilai),1) AS rata_ulasan
            FROM produk p2
            JOIN subkategori s  ON p2.id_subkategori=s.id_subkategori
            JOIN pedagang pg    ON p2.id_pedagang=pg.id_pedagang
            LEFT JOIN ulasan u  ON p2.id_produk=u.id_produk
            WHERE p2.id_produk IN ({placeholders})
            GROUP BY p2.id_produk
        """, rec_ids)
        by_id = {row["id_produk"]: dict(row) for row in rows}
        for product_id, score, _ in rekomendasi_model:
            item = by_id.get(product_id)
            if not item:
                continue
            item["emoji"] = get_emoji(item.get("nama_produk", ""))
            item["skor_rekomendasi"] = round(score, 3)
            item["label_alasan"] = "Mirip berdasarkan model content-based"
            rekomendasi.append(item)

    if not rekomendasi:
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
        rekomendasi = rows_with_emoji(rekomendasi)

    ulasan = rows_as_dicts(query("""
        SELECT u.nilai, u.komentar, u.dibuat_pada, p.nama
        FROM ulasan u JOIN pengguna p ON u.id_pengguna=p.id_pengguna
        WHERE u.id_produk=? ORDER BY u.dibuat_pada DESC
    """, (id,)))
    terjual = query("""
        SELECT COALESCE(SUM(it.jumlah),0) AS n FROM item_transaksi it
        JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        WHERE it.id_produk=? AND t.status NOT IN ('menunggu','dibatalkan')
    """, (id,), one=True)['n']

    produk = dict(produk)
    produk['emoji'] = get_emoji(produk.get('nama_produk',''))

    return render_template('produk.html',
        produk=produk, rekomendasi=rekomendasi, ulasan=ulasan, terjual=terjual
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
            session.clear()
            session.permanent = bool(ingat)
            session['user_id'] = user['id_pengguna']
            flash(f'Selamat datang kembali, {user["nama"]}! 👋', 'success')
            nxt = request.args.get('next')
            return redirect(nxt if url_aman(nxt) else url_for('index'))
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
        if peran not in ('pembeli', 'pedagang'):
            flash('Peran tidak valid.', 'error')
        elif len(nama) < 2:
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
    """Ambil keranjang aktif atau buat baru."""
    cart = query(
        f"SELECT * FROM transaksi t WHERE t.id_pengguna=? AND {KERANJANG}",
        (user_id,), one=True
    )
    if not cart:
        return execute(
            "INSERT INTO transaksi (id_pengguna,metode_bayar,total_usd,status) VALUES (?,'Transfer Bank',0,'menunggu')",
            (user_id,)
        )
    return cart['id_transaksi']

def isi_keranjang(user_id):
    return rows_as_dicts(query(f"""
        SELECT it.*, p.nama_produk, p.harga_usd, p.stok, p.adalah_hidden_gem,
               s.nama AS subkategori, pg.nama_toko
        FROM item_transaksi it
        JOIN produk p     ON it.id_produk=p.id_produk
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg  ON p.id_pedagang=pg.id_pedagang
        JOIN transaksi t  ON it.id_transaksi=t.id_transaksi
        WHERE t.id_pengguna=? AND {KERANJANG}
    """, (user_id,)))

@app.route('/keranjang')
@login_required
def keranjang():
    user  = get_current_user()
    items = isi_keranjang(user['id_pengguna'])
    total = sum(i['harga_usd'] * i['jumlah'] for i in items)
    recommendations = rows_with_emoji(query(f"""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai), 1) AS rata_ulasan
        FROM produk p
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN ulasan u ON p.id_produk=u.id_produk
        WHERE p.stok > 0
          AND p.id_produk NOT IN (
              SELECT it.id_produk
              FROM item_transaksi it
              JOIN transaksi t ON it.id_transaksi=t.id_transaksi
              WHERE t.id_pengguna=? AND {KERANJANG}
          )
        GROUP BY p.id_produk
        ORDER BY p.adalah_hidden_gem DESC, p.skor_gem DESC
        LIMIT 6
    """, (user['id_pengguna'],)))
    return render_template('keranjang.html', items=items, total=total,
                           recommendations=recommendations)

@app.route('/checkout', methods=['GET','POST'])
@login_required
def checkout():
    user = get_current_user()
    sumber = request.form if request.method == 'POST' else request.args
    dipilih = {int(x) for x in sumber.get('items', '').split(',') if x.isdigit()}
    items = [i for i in isi_keranjang(user['id_pengguna']) if i['id_item'] in dipilih]
    if not items:
        flash('Pilih minimal satu produk di keranjang.', 'error')
        return redirect(url_for('keranjang'))
    habis = [i['nama_produk'] for i in items if i['jumlah'] > i['stok']]
    if habis:
        flash('Stok tidak cukup untuk: ' + ', '.join(habis), 'error')
        return redirect(url_for('keranjang'))

    subtotal = sum(i['harga_usd'] * i['jumlah'] for i in items)
    kupon = sumber.get('kupon', '').strip().upper()
    if kupon not in KUPON:
        kupon = ''
    diskon = min(KUPON.get(kupon, 0), subtotal)

    if request.method == 'POST':
        data = {k: request.form.get(k, '').strip() for k in
                ('nama', 'no_hp', 'alamat', 'kota', 'kode_pos', 'provinsi', 'catatan')}
        kirim = request.form.get('pengiriman', 'reguler')
        metode = request.form.get('metode_bayar', 'Transfer Bank')
        if (len(data['nama']) < 2 or len(data['no_hp']) < 9
                or len(data['alamat']) < 10 or not data['kota']):
            flash('Lengkapi nama, nomor HP, alamat, dan kota.', 'error')
        elif (kirim not in ('reguler', 'express', 'same_day')
              or metode not in ('Transfer Bank', 'E-Wallet', 'COD', 'Kartu Debit')):
            flash('Pilihan pengiriman atau pembayaran tidak valid.', 'error')
        else:
            total = subtotal - diskon + ongkos_kirim(kirim, subtotal)
            db = get_db()
            with db:   # semua tersimpan, atau tidak sama sekali
                id_trx = db.execute(
                    """INSERT INTO transaksi (id_pengguna,metode_bayar,total_usd,
                           diskon_diterapkan,promosi,status) VALUES (?,?,?,?,?,'menunggu')""",
                    (user['id_pengguna'], metode, total, int(bool(kupon)),
                     kupon or 'Tidak Ada')).lastrowid
                for i in items:
                    db.execute(
                        "UPDATE item_transaksi SET id_transaksi=?, harga_satuan_usd=? WHERE id_item=?",
                        (id_trx, i['harga_usd'], i['id_item']))
                db.execute(
                    """INSERT INTO pesanan (id_transaksi,alamat_kirim,kota_kirim,kode_pos,
                           provinsi,catatan,metode_kirim) VALUES (?,?,?,?,?,?,?)""",
                    (id_trx, f"{data['alamat']} (Penerima: {data['nama']}, {data['no_hp']})",
                     data['kota'], data['kode_pos'], data['provinsi'], data['catatan'], kirim))
            update_cart_total(items[0]['id_transaksi'])
            return redirect(url_for('pembayaran', id_transaksi=id_trx))

    return render_template('checkout.html', items=items, total=subtotal,
                           diskon=diskon, kupon=kupon,
                           pilihan=','.join(str(i['id_item']) for i in items))

def ambil_pesanan(id_transaksi, user_id):
    """Pesanan milik pengguna beserta item dan rincian biayanya."""
    trx = row_as_dict(query("""
        SELECT t.*, p.alamat_kirim, p.kota_kirim, p.status_pesanan,
               p.metode_kirim, p.no_resi, p.diperbarui_pada
        FROM transaksi t JOIN pesanan p ON t.id_transaksi=p.id_transaksi
        WHERE t.id_transaksi=? AND t.id_pengguna=?
    """, (id_transaksi, user_id), one=True))
    if not trx:
        return None, [], {}
    items = rows_as_dicts(query("""
        SELECT it.id_item, it.id_produk, it.jumlah, it.harga_satuan_usd AS harga_usd,
               p.nama_produk, pg.nama_toko
        FROM item_transaksi it
        JOIN produk p ON it.id_produk=p.id_produk
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        WHERE it.id_transaksi=?
    """, (id_transaksi,)))
    subtotal = sum(i['harga_usd'] * i['jumlah'] for i in items)
    diskon = min(KUPON.get(trx['promosi'], 0), subtotal) if trx['diskon_diterapkan'] else 0
    ongkir = max(0, round(trx['total_usd'] - subtotal + diskon, 2))
    return trx, items, dict(subtotal=subtotal, diskon=diskon, ongkir=ongkir)

@app.route('/pembayaran/<int:id_transaksi>')
@login_required
def pembayaran(id_transaksi):
    trx, items, biaya = ambil_pesanan(id_transaksi, get_current_user()['id_pengguna'])
    if not trx:
        flash('Transaksi tidak ditemukan.', 'error')
        return redirect(url_for('pembeli_pesanan'))
    if trx['status'] != 'menunggu':
        return redirect(url_for('status_pesanan', id=id_transaksi))
    return render_template('pembayaran.html', transaksi=trx, items=items, biaya=biaya)

# ================================================================
#  API ENDPOINTS
# ================================================================

def angka(nilai, bawaan=None):
    try:
        return int(nilai)
    except (TypeError, ValueError):
        return bawaan

@app.route('/api/cart/add', methods=['POST'])
@login_required
def api_cart_add():
    data      = request.get_json() or {}
    id_produk = angka(data.get('id_produk'))
    jumlah    = max(1, angka(data.get('jumlah'), 1))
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
        execute("UPDATE item_transaksi SET jumlah=? WHERE id_item=?",
                (min(existing['jumlah'] + jumlah, produk['stok']), existing['id_item']))
    else:
        execute(
            "INSERT INTO item_transaksi (id_transaksi,id_produk,jumlah,harga_satuan_usd) VALUES (?,?,?,?)",
            (cart_id, id_produk, jumlah, produk['harga_usd'])
        )
    update_cart_total(cart_id)
    return jsonify(ok=True, msg='Produk ditambahkan ke keranjang')

@app.route('/api/cart/count')
@login_required
def api_cart_count():
    user = get_current_user()
    row  = query(f"""
        SELECT COALESCE(SUM(it.jumlah),0) AS n
        FROM item_transaksi it
        JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        WHERE t.id_pengguna=? AND {KERANJANG}
    """, (user['id_pengguna'],), one=True)
    return jsonify(count=row['n'] if row else 0)

def update_cart_total(id_transaksi):
    total = query(
        "SELECT COALESCE(SUM(jumlah * harga_satuan_usd),0) AS t FROM item_transaksi WHERE id_transaksi=?",
        (id_transaksi,), one=True
    )
    nilai = total['t'] if total else 0
    execute("UPDATE transaksi SET total_usd=? WHERE id_transaksi=?", (nilai, id_transaksi))
    return nilai

def item_keranjang(id_item, user_id):
    return query(f"""
        SELECT it.id_item, it.id_transaksi, it.id_produk, p.stok
        FROM item_transaksi it
        JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        JOIN produk p ON it.id_produk=p.id_produk
        WHERE it.id_item=? AND t.id_pengguna=? AND {KERANJANG}
    """, (id_item, user_id), one=True)

@app.route('/api/cart/update', methods=['POST', 'PATCH'])
@login_required
def api_cart_update():
    data = request.get_json() or {}
    jumlah = angka(data.get('jumlah', 1))
    if jumlah is None:
        return jsonify(ok=False, msg='Jumlah tidak valid'), 400
    item = item_keranjang(data.get('id_item'), get_current_user()['id_pengguna'])
    if not item:
        return jsonify(ok=False, msg='Item keranjang tidak ditemukan'), 404
    if item['stok'] < 1:
        return jsonify(ok=False, msg='Stok produk habis'), 400
    jumlah = min(max(1, jumlah), item['stok'])
    execute("UPDATE item_transaksi SET jumlah=? WHERE id_item=?", (jumlah, item['id_item']))
    total = update_cart_total(item['id_transaksi'])
    return jsonify(ok=True, jumlah=jumlah, total=total)

@app.route('/api/cart/remove', methods=['POST', 'DELETE'])
@login_required
def api_cart_remove():
    data = request.get_json() or {}
    item = item_keranjang(data.get('id_item'), get_current_user()['id_pengguna'])
    if not item:
        return jsonify(ok=False, msg='Item keranjang tidak ditemukan'), 404
    execute("DELETE FROM item_transaksi WHERE id_item=?", (item['id_item'],))
    total = update_cart_total(item['id_transaksi'])
    return jsonify(ok=True, total=total)

@app.route('/api/payment/simulate', methods=['POST'])
@login_required
def api_payment_simulate():
    data    = request.get_json() or {}
    user_id = get_current_user()['id_pengguna']
    trx, items, _ = ambil_pesanan(angka(data.get('id_transaksi')), user_id)
    metode = data.get('metode_bayar') or (trx or {}).get('metode_bayar')
    if not trx:
        return jsonify(ok=False, msg='Transaksi tidak ditemukan')
    if metode not in ('Transfer Bank', 'E-Wallet', 'COD', 'Kartu Debit'):
        return jsonify(ok=False, msg='Metode pembayaran tidak valid')

    # COD belum dibayar, jadi langsung masuk antrean penjual.
    status = 'diproses' if metode == 'COD' else 'dibayar'
    db = get_db()
    try:
        cur = db.execute(
            "UPDATE transaksi SET status=?, metode_bayar=? WHERE id_transaksi=? AND status='menunggu'",
            (status, metode, trx['id_transaksi']))
        if cur.rowcount != 1:
            raise ValueError('Transaksi sudah diproses')
        for item in items:
            cur = db.execute(
                "UPDATE produk SET stok=stok-? WHERE id_produk=? AND stok>=?",
                (item['jumlah'], item['id_produk'], item['jumlah']))
            if cur.rowcount != 1:
                raise ValueError(f"Stok {item['nama_produk']} tidak cukup")
        db.commit()
    except ValueError as gagal:
        db.rollback()
        return jsonify(ok=False, msg=str(gagal))
    return jsonify(ok=True, redirect=url_for('status_pesanan', id=trx['id_transaksi']))

@app.route('/pesanan/<int:id>/batal', methods=['POST'])
@login_required
def pesanan_batal(id):
    trx, items, _ = ambil_pesanan(id, get_current_user()['id_pengguna'])
    if not trx:
        flash('Pesanan tidak ditemukan.', 'error')
        return redirect(url_for('pembeli_pesanan'))
    db = get_db()
    with db:
        cur = db.execute(
            """UPDATE transaksi SET status='dibatalkan'
               WHERE id_transaksi=? AND status=? AND status IN ('menunggu','dibayar','diproses')""",
            (id, trx['status']))
        if cur.rowcount and trx['status'] != 'menunggu':   # stok sempat dikurangi
            for item in items:
                db.execute("UPDATE produk SET stok=stok+? WHERE id_produk=?",
                           (item['jumlah'], item['id_produk']))
    flash(*(('Pesanan dibatalkan.', 'success') if cur.rowcount
            else ('Pesanan ini sudah tidak bisa dibatalkan.', 'error')))
    return redirect(url_for('status_pesanan', id=id))

@app.route('/pesanan/<int:id>/terima', methods=['POST'])
@login_required
def pesanan_terima(id):
    db = get_db()
    with db:
        cur = db.execute(
            """UPDATE transaksi SET status='selesai'
               WHERE id_transaksi=? AND id_pengguna=? AND status='dikirim'""",
            (id, get_current_user()['id_pengguna']))
        if cur.rowcount:
            db.execute("""UPDATE pesanan SET status_pesanan='selesai',
                          diperbarui_pada=CURRENT_TIMESTAMP WHERE id_transaksi=?""", (id,))
    flash(*(('Pesanan selesai. Terima kasih!', 'success') if cur.rowcount
            else ('Pesanan belum bisa dikonfirmasi.', 'error')))
    return redirect(url_for('status_pesanan', id=id))

@app.route('/pedagang/pesanan/<int:id>/kirim', methods=['POST'])
@login_required
@role_required('pedagang')
def pesanan_kirim(id):
    db = get_db()
    with db:
        cur = db.execute("""
            UPDATE transaksi SET status='dikirim'
            WHERE id_transaksi=? AND status IN ('dibayar','diproses') AND EXISTS (
                SELECT 1 FROM item_transaksi it
                JOIN produk p ON it.id_produk=p.id_produk
                JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
                WHERE it.id_transaksi=transaksi.id_transaksi AND pg.id_pengguna=?)
        """, (id, get_current_user()['id_pengguna']))
        if cur.rowcount:
            db.execute("""UPDATE pesanan SET status_pesanan='dikirim',
                          diperbarui_pada=CURRENT_TIMESTAMP WHERE id_transaksi=?""", (id,))
    flash(*(('Pesanan ditandai dikirim.', 'success') if cur.rowcount
            else ('Pesanan tidak bisa dikirim.', 'error')))
    return redirect(url_for('pedagang_dashboard'))

@app.route('/api/wishlist/toggle', methods=['POST'])
@login_required
def api_wishlist_toggle():
    id_produk = angka((request.get_json() or {}).get('id_produk'))
    user_id = get_current_user()['id_pengguna']
    if not query("SELECT 1 FROM produk WHERE id_produk=?", (id_produk,), one=True):
        return jsonify(ok=False, msg='Produk tidak ditemukan'), 404
    ada = query("SELECT 1 FROM wishlist WHERE id_pengguna=? AND id_produk=?",
                (user_id, id_produk), one=True)
    if ada:
        execute("DELETE FROM wishlist WHERE id_pengguna=? AND id_produk=?", (user_id, id_produk))
    else:
        execute("INSERT INTO wishlist (id_pengguna,id_produk) VALUES (?,?)", (user_id, id_produk))
    return jsonify(ok=True, tersimpan=not ada)

@app.route('/api/produk/search')
def api_produk_search():
    q     = request.args.get('q','').strip()
    limit = min(angka(request.args.get('limit'), 8), 20)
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
    id_produk = angka(data.get('id_produk'))
    nilai     = angka(data.get('nilai'), 0)
    komentar  = str(data.get('komentar', '')).strip()[:1000]
    user_id   = get_current_user()['id_pengguna']

    if not (1 <= nilai <= 5):
        return jsonify(ok=False, msg='Nilai harus 1-5')
    pernah_beli = query("""
        SELECT 1 FROM transaksi t JOIN item_transaksi it ON t.id_transaksi=it.id_transaksi
        WHERE t.id_pengguna=? AND it.id_produk=? AND t.status='selesai'
    """, (user_id, id_produk), one=True)
    if not pernah_beli:
        return jsonify(ok=False, msg='Ulasan hanya untuk produk dari pesanan yang sudah selesai')
    execute("""INSERT INTO ulasan (id_pengguna,id_produk,nilai,komentar) VALUES (?,?,?,?)
               ON CONFLICT(id_pengguna,id_produk)
               DO UPDATE SET nilai=excluded.nilai, komentar=excluded.komentar""",
            (user_id, id_produk, nilai, komentar))
    return jsonify(ok=True, msg='Ulasan berhasil disimpan')

# ================================================================
#  MISC ROUTES
# ================================================================

@app.route('/pesanan/<int:id>')
@app.route('/pembeli/pesanan/<int:id>')
@login_required
def status_pesanan(id):
    trx, items, biaya = ambil_pesanan(id, get_current_user()['id_pengguna'])
    if not trx:
        flash('Pesanan tidak ditemukan.', 'error')
        return redirect(url_for('pembeli_pesanan'))
    return render_template('status_pesanan.html', transaksi=trx, items=items, biaya=biaya)

# ── Placeholder routes (untuk url_for di templates) ───────────
@app.route('/pedagang/daftar')
def pedagang_daftar_toko():
    return redirect(url_for('auth_daftar') + '?peran=pedagang')

@app.route('/pedagang/dashboard')
@login_required
@role_required('pedagang', 'admin')
def pedagang_dashboard():
    user = get_current_user()
    seller = query(
        "SELECT * FROM pedagang WHERE id_pengguna=?",
        (user['id_pengguna'],),
        one=True,
    )
    if not seller:
        if user['peran'] == 'admin':
            return redirect(url_for('admin_dashboard'))
        flash('Akun ini belum memiliki toko.', 'error')
        return redirect(url_for('index'))

    seller_id = seller['id_pedagang']
    seller_products = rows_with_emoji(query("""
        SELECT p.*, s.nama AS subkategori
        FROM produk p
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        WHERE p.id_pedagang=?
        ORDER BY p.dibuat_pada DESC
    """, (seller_id,)))
    seller_stats = {
        'pendapatan': query("""
            SELECT COALESCE(SUM(it.jumlah * it.harga_satuan_usd), 0) AS total
            FROM item_transaksi it
            JOIN transaksi t ON it.id_transaksi=t.id_transaksi
            JOIN produk p ON it.id_produk=p.id_produk
            WHERE p.id_pedagang=? AND t.status NOT IN ('menunggu','dibatalkan')
        """, (seller_id,), one=True)['total'],
        'pesanan': query("""
            SELECT COUNT(DISTINCT t.id_transaksi) AS total
            FROM transaksi t
            JOIN item_transaksi it ON t.id_transaksi=it.id_transaksi
            JOIN produk p ON it.id_produk=p.id_produk
            WHERE p.id_pedagang=? AND t.status != 'menunggu'
        """, (seller_id,), one=True)['total'],
        'produk': len(seller_products),
        'gem': sum(1 for product in seller_products if product['adalah_hidden_gem']),
    }
    pending_orders = query("""
        SELECT COUNT(DISTINCT t.id_transaksi) AS total
        FROM transaksi t
        JOIN item_transaksi it ON t.id_transaksi=it.id_transaksi
        JOIN produk p ON it.id_produk=p.id_produk
        WHERE p.id_pedagang=? AND t.status IN ('dibayar', 'diproses')
    """, (seller_id,), one=True)['total']
    seller_orders = rows_with_emoji(query("""
        SELECT t.id_transaksi, t.total_usd, t.status, t.tanggal,
               u.nama AS nama_pembeli, COALESCE(u.kota, '-') AS kota,
               p.nama_produk, SUM(it.jumlah) AS jumlah
        FROM transaksi t
        JOIN pengguna u ON t.id_pengguna=u.id_pengguna
        JOIN item_transaksi it ON t.id_transaksi=it.id_transaksi
        JOIN produk p ON it.id_produk=p.id_produk
        WHERE p.id_pedagang=? AND t.status != 'menunggu'
        GROUP BY t.id_transaksi, p.id_produk
        ORDER BY t.tanggal DESC
        LIMIT 20
    """, (seller_id,)))
    seller_top_products = rows_with_emoji(query("""
        SELECT p.nama_produk,
               COALESCE(SUM(
                   CASE WHEN t.status NOT IN ('menunggu','dibatalkan') THEN it.jumlah ELSE 0 END
               ), 0) AS terjual,
               COALESCE(SUM(
                   CASE WHEN t.status NOT IN ('menunggu','dibatalkan')
                        THEN it.jumlah * it.harga_satuan_usd ELSE 0 END
               ), 0) AS pendapatan,
               ROUND(AVG(u.nilai), 1) AS rata_ulasan
        FROM produk p
        LEFT JOIN item_transaksi it ON p.id_produk=it.id_produk
        LEFT JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        LEFT JOIN ulasan u ON p.id_produk=u.id_produk
        WHERE p.id_pedagang=?
        GROUP BY p.id_produk
        ORDER BY terjual DESC, p.skor_gem DESC
        LIMIT 5
    """, (seller_id,)))

    return render_template(
        'pedagang/dashboard.html',
        seller=row_as_dict(seller),
        seller_products=seller_products,
        seller_stats=seller_stats,
        pending_orders=pending_orders,
        seller_orders=seller_orders,
        seller_top_products=seller_top_products,
    )

@app.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    admin_stats = {
        'pengguna': query("SELECT COUNT(*) AS total FROM pengguna", one=True)['total'],
        'pedagang': query("SELECT COUNT(*) AS total FROM pedagang", one=True)['total'],
        'produk': query("SELECT COUNT(*) AS total FROM produk", one=True)['total'],
        'hidden_gem': query(
            "SELECT COUNT(*) AS total FROM produk WHERE adalah_hidden_gem=1",
            one=True
        )['total'],
        'transaksi': query("SELECT COUNT(*) AS total FROM transaksi", one=True)['total'],
        'pendapatan': query(
            "SELECT COALESCE(SUM(total_usd), 0) AS total "
            "FROM transaksi WHERE status NOT IN ('menunggu','dibatalkan')",
            one=True
        )['total'],
        'menunggu_verifikasi': query(
            "SELECT COUNT(*) AS total FROM pedagang WHERE status='menunggu'",
            one=True
        )['total'],
    }

    category_rows = rows_as_dicts(query("""
        SELECT k.nama, COUNT(p.id_produk) AS jumlah
        FROM kategori k
        LEFT JOIN subkategori s ON s.id_kategori=k.id_kategori
        LEFT JOIN produk p ON p.id_subkategori=s.id_subkategori
        GROUP BY k.id_kategori
        ORDER BY jumlah DESC, k.nama
    """))
    total_produk = admin_stats['produk'] or 1
    category_colors = ['var(--green)', 'var(--brown-light)', 'var(--gem)', '#3B82F6']
    for index, category in enumerate(category_rows):
        category['persen'] = round(category['jumlah'] / total_produk * 100)
        category['warna'] = category_colors[index % len(category_colors)]

    admin_users = rows_as_dicts(query("""
        SELECT nama, email, peran, COALESCE(kota, '-') AS kota, dibuat_pada
        FROM pengguna
        ORDER BY dibuat_pada DESC
    """))
    admin_sellers = rows_as_dicts(query("""
        SELECT pg.nama_toko, u.nama AS pemilik, COALESCE(pg.kota, '-') AS kota,
               pg.status, COUNT(DISTINCT p.id_produk) AS jumlah_produk,
               COALESCE(SUM(
                   CASE WHEN t.status NOT IN ('menunggu','dibatalkan')
                        THEN it.jumlah * it.harga_satuan_usd ELSE 0 END
               ), 0) AS pendapatan
        FROM pedagang pg
        JOIN pengguna u ON pg.id_pengguna=u.id_pengguna
        LEFT JOIN produk p ON pg.id_pedagang=p.id_pedagang
        LEFT JOIN item_transaksi it ON p.id_produk=it.id_produk
        LEFT JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        GROUP BY pg.id_pedagang
        ORDER BY pg.bergabung_pada DESC
    """))
    admin_products = rows_with_emoji(query("""
        SELECT p.*, pg.nama_toko, s.nama AS subkategori, k.nama AS kategori
        FROM produk p
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN kategori k ON s.id_kategori=k.id_kategori
        ORDER BY p.dibuat_pada DESC
    """))
    subcategory_count = query(
        "SELECT COUNT(*) AS total FROM subkategori",
        one=True,
    )['total']
    admin_orders = rows_as_dicts(query("""
        SELECT t.id_transaksi, t.total_usd, t.status, t.tanggal,
               u.nama AS nama_pembeli,
               COALESCE(ps.status_pesanan, t.status) AS status_pesanan
        FROM transaksi t
        JOIN pengguna u ON t.id_pengguna=u.id_pengguna
        LEFT JOIN pesanan ps ON t.id_transaksi=ps.id_transaksi
        WHERE t.status != 'menunggu'
        ORDER BY t.tanggal DESC
    """))
    top_products = rows_with_emoji(query("""
        SELECT p.nama_produk, pg.nama_toko,
               COALESCE(SUM(
                   CASE WHEN t.status NOT IN ('menunggu','dibatalkan') THEN it.jumlah ELSE 0 END
               ), 0) AS terjual,
               COALESCE(SUM(
                   CASE WHEN t.status NOT IN ('menunggu','dibatalkan')
                        THEN it.jumlah * it.harga_satuan_usd ELSE 0 END
               ), 0) AS pendapatan,
               ROUND(AVG(u.nilai), 1) AS rata_ulasan
        FROM produk p
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        LEFT JOIN item_transaksi it ON p.id_produk=it.id_produk
        LEFT JOIN transaksi t ON it.id_transaksi=t.id_transaksi
        LEFT JOIN ulasan u ON p.id_produk=u.id_produk
        GROUP BY p.id_produk
        ORDER BY terjual DESC, p.skor_gem DESC
        LIMIT 10
    """))

    return render_template(
        'admin/dashboard.html',
        admin_stats=admin_stats,
        category_distribution=category_rows,
        admin_users=admin_users,
        admin_sellers=admin_sellers,
        admin_products=admin_products,
        subcategory_count=subcategory_count,
        admin_orders=admin_orders,
        top_products=top_products,
    )

@app.route('/profil')
@login_required
def pembeli_profil():
    user = get_current_user()
    profile_stats = {
        'pesanan': query(
            "SELECT COUNT(*) AS total FROM transaksi "
            "WHERE id_pengguna=? AND status != 'menunggu'",
            (user['id_pengguna'],),
            one=True,
        )['total'],
        'belanja': query(
            "SELECT COALESCE(SUM(total_usd), 0) AS total FROM transaksi "
            "WHERE id_pengguna=? AND status NOT IN ('menunggu','dibatalkan')",
            (user['id_pengguna'],),
            one=True,
        )['total'],
        'produk_pilihan': query("""
            SELECT COALESCE(SUM(it.jumlah), 0) AS total
            FROM item_transaksi it
            JOIN transaksi t ON it.id_transaksi=t.id_transaksi
            JOIN produk p ON it.id_produk=p.id_produk
            WHERE t.id_pengguna=? AND t.status NOT IN ('menunggu','dibatalkan')
              AND p.adalah_hidden_gem=1
        """, (user['id_pengguna'],), one=True)['total'],
        'rating': query(
            "SELECT ROUND(AVG(nilai), 1) AS total FROM ulasan WHERE id_pengguna=?",
            (user['id_pengguna'],),
            one=True,
        )['total'],
    }
    recent_orders = rows_as_dicts(query("""
        SELECT id_transaksi, total_usd, status, tanggal
        FROM transaksi
        WHERE id_pengguna=? AND status != 'menunggu'
        ORDER BY tanggal DESC
        LIMIT 5
    """, (user['id_pengguna'],)))
    return render_template(
        'pembeli/profil.html',
        profile_stats=profile_stats,
        recent_orders=recent_orders,
    )

@app.route('/profil/update', methods=['POST'])
@login_required
def pembeli_profil_update():
    data = {k: request.form.get(k, '').strip() for k in
            ('nama', 'no_hp', 'kota', 'tgl_lahir', 'alamat')}
    try:
        if data['tgl_lahir']:
            date.fromisoformat(data['tgl_lahir'])
    except ValueError:
        flash('Tanggal lahir tidak valid.', 'error')
        return redirect(url_for('pembeli_profil'))
    if len(data['nama']) < 2:
        flash('Nama terlalu pendek.', 'error')
    else:
        execute("""UPDATE pengguna SET nama=?, no_hp=?, kota=?, tgl_lahir=?, alamat=?
                   WHERE id_pengguna=?""",
                (data['nama'], data['no_hp'] or None, data['kota'] or None,
                 data['tgl_lahir'] or None, data['alamat'] or None, session['user_id']))
        flash('Perubahan profil berhasil disimpan.', 'success')
    return redirect(url_for('pembeli_profil'))

@app.route('/profil/ganti-sandi', methods=['POST'])
@login_required
def pembeli_ganti_sandi():
    user = get_current_user()
    baru = request.form.get('sandi_baru', '')
    if not check_password_hash(user['kata_sandi'], request.form.get('sandi_lama', '')):
        flash('Kata sandi saat ini salah.', 'error')
    elif len(baru) < 8:
        flash('Kata sandi baru minimal 8 karakter.', 'error')
    elif baru != request.form.get('sandi_konfirm', ''):
        flash('Konfirmasi kata sandi tidak cocok.', 'error')
    else:
        execute("UPDATE pengguna SET kata_sandi=? WHERE id_pengguna=?",
                (generate_password_hash(baru), user['id_pengguna']))
        flash('Kata sandi berhasil diganti.', 'success')
    return redirect(url_for('pembeli_profil'))

@app.route('/pembeli/pesanan-saya')
@login_required
def pembeli_pesanan():
    user  = get_current_user()
    trxs  = query("""
        SELECT t.*, p.status_pesanan,
               (SELECT GROUP_CONCAT(pr.nama_produk || ' ×' || it.jumlah, ', ')
                  FROM item_transaksi it JOIN produk pr ON it.id_produk=pr.id_produk
                 WHERE it.id_transaksi=t.id_transaksi) AS ringkasan,
               (SELECT GROUP_CONCAT(it.id_produk) FROM item_transaksi it
                 WHERE it.id_transaksi=t.id_transaksi) AS id_produk_list
        FROM transaksi t LEFT JOIN pesanan p ON t.id_transaksi=p.id_transaksi
        WHERE t.id_pengguna=? AND (t.status != 'menunggu' OR p.id_pesanan IS NOT NULL)
        ORDER BY t.tanggal DESC, t.id_transaksi DESC
    """, (user['id_pengguna'],))
    order_counts = dict(all=len(trxs), bayar=0, diproses=0, dikirim=0, selesai=0, batal=0)
    kelompok = {'menunggu': 'bayar', 'dibayar': 'diproses', 'diproses': 'diproses',
                'dikirim': 'dikirim', 'selesai': 'selesai', 'dibatalkan': 'batal'}
    daftar = rows_as_dicts(trxs)
    for trx in daftar:
        trx['kelompok'] = kelompok[trx['status']]
        order_counts[trx['kelompok']] += 1
    return render_template('pembeli/pesanan.html',
                           transaksi_list=daftar, order_counts=order_counts)

@app.route('/pembeli/wishlist')
@login_required
def pembeli_wishlist():
    products = rows_with_emoji(query("""
        SELECT p.*, s.nama AS subkategori, pg.nama_toko,
               ROUND(AVG(u.nilai), 1) AS rata_ulasan,
               COUNT(u.id_ulasan) AS jumlah_ulasan
        FROM produk p
        JOIN subkategori s ON p.id_subkategori=s.id_subkategori
        JOIN pedagang pg ON p.id_pedagang=pg.id_pedagang
        JOIN wishlist w ON w.id_produk=p.id_produk AND w.id_pengguna=?
        LEFT JOIN ulasan u ON p.id_produk=u.id_produk
        GROUP BY p.id_produk
        ORDER BY w.dibuat_pada DESC
    """, (session['user_id'],)))
    return render_template('pembeli/wishlist.html', products=products)

@app.route('/pedagang/produk/tambah', methods=['GET', 'POST'])
@login_required
@role_required('pedagang', 'admin')
def pedagang_produk_tambah():
    if request.method == 'POST':
        flash('Produk berhasil dipublikasikan ke katalog.', 'success')
        return redirect(url_for('pedagang_dashboard'))
    return render_template('pedagang/tambah_produk.html')

# ── url_for aliases expected by base.html ─────────────────────
app.add_url_rule('/masuk',          endpoint='auth.login',         view_func=auth_login)
app.add_url_rule('/daftar',         endpoint='auth.daftar',        view_func=auth_daftar)
app.add_url_rule('/keluar',         endpoint='auth.logout',        view_func=auth_logout)
app.add_url_rule('/pedagang/daftar',endpoint='pedagang.daftar_toko',view_func=pedagang_daftar_toko)
app.add_url_rule('/pedagang/dashboard',endpoint='pedagang.dashboard',view_func=pedagang_dashboard)
app.add_url_rule('/admin/dashboard',endpoint='admin.dashboard',    view_func=admin_dashboard)
app.add_url_rule('/profil',         endpoint='pembeli.profil',     view_func=pembeli_profil)
app.add_url_rule('/pembeli/pesanan-saya',   endpoint='pembeli.pesanan',    view_func=pembeli_pesanan)
app.add_url_rule('/pembeli/wishlist',       endpoint='pembeli.wishlist',   view_func=pembeli_wishlist)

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
    # Mode debug hanya aktif bila diminta: FLASK_DEBUG=1
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1', host='127.0.0.1', port=5000)


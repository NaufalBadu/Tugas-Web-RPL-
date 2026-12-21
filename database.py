"""
database.py — rumahku.id
Koneksi dan helper database untuk Flask + SQLite
"""

import sqlite3
import os
from flask import g

DATABASE = os.path.join(os.path.dirname(__file__), 'rumahku.db')
SCHEMA   = os.path.join(os.path.dirname(__file__), 'schema_rumahku.sql')


# ── Koneksi ──────────────────────────────────────────────────
def get_db():
    """Ambil koneksi database dari konteks Flask (g)."""
    if 'db' not in g:
        g.db = sqlite3.connect(
            DATABASE,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row   # hasil query bisa diakses kayak dict
        g.db.execute("PRAGMA foreign_keys = ON")   # aktifkan foreign key SQLite
    return g.db


def close_db(e=None):
    """Tutup koneksi saat request selesai."""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    """Buat semua tabel dari schema SQL."""
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    with open(SCHEMA, 'r', encoding='utf-8') as f:
        db.executescript(f.read())
    db.commit()
    db.close()
    print("✅ Database berhasil diinisialisasi.")


def init_app(app):
    """Daftarkan database ke Flask app."""
    app.teardown_appcontext(close_db)


# ── Helper query ─────────────────────────────────────────────
def query_db(query, args=(), one=False):
    """
    Jalankan SELECT query.
    - one=True  → kembalikan satu baris (atau None)
    - one=False → kembalikan semua baris (list)
    """
    cur = get_db().execute(query, args)
    rv  = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def execute_db(query, args=()):
    """
    Jalankan INSERT / UPDATE / DELETE.
    Kembalikan id baris terakhir yang diinsert.
    """
    db  = get_db()
    cur = db.execute(query, args)
    db.commit()
    return cur.lastrowid


# ── Query siap pakai ─────────────────────────────────────────
def get_hidden_gems(limit=10):
    """Ambil produk hidden gem dengan skor tertinggi."""
    return query_db("""
        SELECT p.id_produk, p.nama_produk, p.harga_usd, p.skor_gem,
               k.nama  AS kategori,
               s.nama  AS subkategori,
               pg.nama_toko AS toko
        FROM   produk p
        JOIN   subkategori s  ON p.id_subkategori = s.id_subkategori
        JOIN   kategori k     ON s.id_kategori    = k.id_kategori
        JOIN   pedagang pg    ON p.id_pedagang    = pg.id_pedagang
        WHERE  p.adalah_hidden_gem = 1
        ORDER  BY p.skor_gem DESC
        LIMIT  ?
    """, (limit,))


def get_rekomendasi_user(id_pengguna, limit=10):
    """Ambil rekomendasi untuk user tertentu dari tabel rekomendasi."""
    return query_db("""
        SELECT r.label_alasan, r.skor, r.metode,
               p.id_produk, p.nama_produk, p.harga_usd,
               p.adalah_hidden_gem, p.skor_gem,
               s.nama AS subkategori
        FROM   rekomendasi r
        JOIN   produk p ON r.id_produk = p.id_produk
        JOIN   subkategori s ON p.id_subkategori = s.id_subkategori
        WHERE  r.id_pengguna = ?
        ORDER  BY r.skor DESC
        LIMIT  ?
    """, (id_pengguna, limit))


def get_produk_by_kategori(id_subkategori=None, keyword=None, limit=20, offset=0):
    """Cari produk berdasarkan subkategori dan/atau keyword."""
    kondisi = []
    args    = []

    if id_subkategori:
        kondisi.append("p.id_subkategori = ?")
        args.append(id_subkategori)

    if keyword:
        kondisi.append("p.nama_produk LIKE ?")
        args.append(f"%{keyword}%")

    where = ("WHERE " + " AND ".join(kondisi)) if kondisi else ""
    args += [limit, offset]

    return query_db(f"""
        SELECT p.id_produk, p.nama_produk, p.harga_usd, p.stok,
               p.adalah_hidden_gem, p.skor_gem,
               k.nama  AS kategori,
               s.nama  AS subkategori,
               pg.nama_toko AS toko,
               ROUND(AVG(u.nilai), 1) AS rata_ulasan,
               COUNT(u.id_ulasan)     AS jumlah_ulasan
        FROM   produk p
        JOIN   subkategori s  ON p.id_subkategori = s.id_subkategori
        JOIN   kategori k     ON s.id_kategori    = k.id_kategori
        JOIN   pedagang pg    ON p.id_pedagang    = pg.id_pedagang
        LEFT   JOIN ulasan u  ON p.id_produk      = u.id_produk
        {where}
        GROUP  BY p.id_produk
        ORDER  BY p.adalah_hidden_gem DESC, p.skor_gem DESC
        LIMIT  ? OFFSET ?
    """, args)


def simpan_rekomendasi(id_pengguna, hasil_model: list):
    """
    Simpan output model ML ke tabel rekomendasi.
    hasil_model: list of dict dengan key:
        id_produk, metode, skor, label_alasan
    """
    db = get_db()
    # hapus rekomendasi lama untuk user ini
    db.execute("DELETE FROM rekomendasi WHERE id_pengguna = ?", (id_pengguna,))
    for item in hasil_model:
        db.execute("""
            INSERT INTO rekomendasi
                (id_pengguna, id_produk, metode, skor, label_alasan)
            VALUES (?, ?, ?, ?, ?)
        """, (
            id_pengguna,
            item['id_produk'],
            item.get('metode', 'content_based'),
            item['skor'],
            item.get('label_alasan', 'Rekomendasi untukmu')
        ))
    db.commit()


def perbarui_hidden_gem(id_produk, skor_gem: float, threshold=0.6):
    """
    Update skor_gem dan is_hidden_gem setelah model ML dijalankan.
    threshold: batas skor untuk jadi hidden gem (default 0.6)
    """
    adalah_gem = 1 if skor_gem >= threshold else 0
    execute_db("""
        UPDATE produk
        SET    skor_gem = ?, adalah_hidden_gem = ?
        WHERE  id_produk = ?
    """, (skor_gem, adalah_gem, id_produk))

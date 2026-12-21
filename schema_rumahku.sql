-- ============================================================
--  SCHEMA DATABASE: rumahkita.id
--  Sistem Rekomendasi Produk UMKM Perabotan Rumah Tangga
--  Engine  : SQLite 3
--  Charset : UTF-8
-- ============================================================

PRAGMA foreign_keys = ON;

-- ── Drop urutan terbalik (child → parent) ──────────────────
DROP TABLE IF EXISTS wishlist;
DROP TABLE IF EXISTS rekomendasi;
DROP TABLE IF EXISTS ulasan;
DROP TABLE IF EXISTS pesanan;
DROP TABLE IF EXISTS item_transaksi;
DROP TABLE IF EXISTS transaksi;
DROP TABLE IF EXISTS produk;
DROP TABLE IF EXISTS subkategori;
DROP TABLE IF EXISTS kategori;
DROP TABLE IF EXISTS pedagang;
DROP TABLE IF EXISTS pengguna;

-- ============================================================
-- 1. PENGGUNA
--    Tiga peran: pembeli | pedagang | admin
-- ============================================================
CREATE TABLE pengguna (
    id_pengguna     INTEGER PRIMARY KEY AUTOINCREMENT,
    nama            TEXT    NOT NULL,
    email           TEXT    NOT NULL UNIQUE,
    kata_sandi      TEXT    NOT NULL,          -- Werkzeug pbkdf2 hash
    peran           TEXT    NOT NULL DEFAULT 'pembeli'
                    CHECK(peran IN ('pembeli','pedagang','admin')),
    kota            TEXT,
    no_hp           TEXT,
    alamat          TEXT,
    tgl_lahir       DATE,
    dibuat_pada     DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- 2. PEDAGANG  (profil toko UMKM)
-- ============================================================
CREATE TABLE pedagang (
    id_pedagang     INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pengguna     INTEGER NOT NULL UNIQUE,
    nama_toko       TEXT    NOT NULL,
    jenis_toko      TEXT    DEFAULT 'Online Store'
                    CHECK(jenis_toko IN (
                        'Supermarket','Specialty Store',
                        'Warehouse Club','Online Store'
                    )),
    kota            TEXT,
    deskripsi_toko  TEXT,
    status          TEXT    NOT NULL DEFAULT 'aktif'
                    CHECK(status IN ('aktif','nonaktif','terverifikasi')),
    bergabung_pada  DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (id_pengguna) REFERENCES pengguna(id_pengguna)
        ON DELETE CASCADE
);

-- ============================================================
-- 3. KATEGORI
--    Contoh: Cleaning Supplies, Household Items,
--            Garden & Outdoor, Condiments
-- ============================================================
CREATE TABLE kategori (
    id_kategori     INTEGER PRIMARY KEY AUTOINCREMENT,
    nama            TEXT    NOT NULL UNIQUE,
    deskripsi       TEXT
);

-- ============================================================
-- 4. SUBKATEGORI
-- ============================================================
CREATE TABLE subkategori (
    id_subkategori  INTEGER PRIMARY KEY AUTOINCREMENT,
    id_kategori     INTEGER NOT NULL,
    nama            TEXT    NOT NULL,

    FOREIGN KEY (id_kategori) REFERENCES kategori(id_kategori)
        ON DELETE CASCADE
);

-- ============================================================
-- 5. PRODUK
--    adalah_hidden_gem & skor_gem diisi model ML
-- ============================================================
CREATE TABLE produk (
    id_produk           INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pedagang         INTEGER NOT NULL,
    id_subkategori      INTEGER NOT NULL,
    nama_produk         TEXT    NOT NULL,
    deskripsi           TEXT,
    harga_usd           REAL    NOT NULL CHECK(harga_usd >= 0),
    stok                INTEGER NOT NULL DEFAULT 0 CHECK(stok >= 0),
    adalah_hidden_gem   INTEGER NOT NULL DEFAULT 0,  -- 0=false 1=true
    skor_gem            REAL    NOT NULL DEFAULT 0.0
                        CHECK(skor_gem BETWEEN 0 AND 1),
    dibuat_pada         DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (id_pedagang)    REFERENCES pedagang(id_pedagang)
        ON DELETE CASCADE,
    FOREIGN KEY (id_subkategori) REFERENCES subkategori(id_subkategori)
        ON DELETE RESTRICT
);

-- ============================================================
-- 6. TRANSAKSI  (header — satu per sesi checkout)
-- ============================================================
CREATE TABLE transaksi (
    id_transaksi        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pengguna         INTEGER NOT NULL,
    metode_bayar        TEXT    NOT NULL DEFAULT 'Transfer Bank'
                        CHECK(metode_bayar IN (
                            'Transfer Bank','E-Wallet','COD','Kartu Debit'
                        )),
    total_usd           REAL    NOT NULL DEFAULT 0 CHECK(total_usd >= 0),
    diskon_diterapkan   INTEGER NOT NULL DEFAULT 0,
    promosi             TEXT    DEFAULT 'Tidak Ada',
    status              TEXT    NOT NULL DEFAULT 'menunggu'
                        CHECK(status IN (
                            'menunggu','dibayar','diproses',
                            'dikirim','selesai','dibatalkan'
                        )),
    tanggal             DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (id_pengguna) REFERENCES pengguna(id_pengguna)
        ON DELETE CASCADE
);

-- ============================================================
-- 7. ITEM_TRANSAKSI  (detail produk per transaksi)
-- ============================================================
CREATE TABLE item_transaksi (
    id_item             INTEGER PRIMARY KEY AUTOINCREMENT,
    id_transaksi        INTEGER NOT NULL,
    id_produk           INTEGER NOT NULL,
    jumlah              INTEGER NOT NULL DEFAULT 1 CHECK(jumlah > 0),
    harga_satuan_usd    REAL    NOT NULL CHECK(harga_satuan_usd >= 0),

    FOREIGN KEY (id_transaksi) REFERENCES transaksi(id_transaksi)
        ON DELETE CASCADE,
    FOREIGN KEY (id_produk)    REFERENCES produk(id_produk)
        ON DELETE CASCADE
);

-- ============================================================
-- 8. PESANAN  (info pengiriman, 1-to-1 dengan transaksi)
-- ============================================================
CREATE TABLE pesanan (
    id_pesanan          INTEGER PRIMARY KEY AUTOINCREMENT,
    id_transaksi        INTEGER NOT NULL UNIQUE,
    alamat_kirim        TEXT    NOT NULL,
    kota_kirim          TEXT    NOT NULL,
    kode_pos            TEXT,
    provinsi            TEXT,
    catatan             TEXT,
    metode_kirim        TEXT    DEFAULT 'reguler'
                        CHECK(metode_kirim IN ('reguler','express','same_day')),
    no_resi             TEXT,
    status_pesanan      TEXT    NOT NULL DEFAULT 'diproses'
                        CHECK(status_pesanan IN (
                            'diproses','dikirim','tiba','selesai'
                        )),
    diperbarui_pada     DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (id_transaksi) REFERENCES transaksi(id_transaksi)
        ON DELETE CASCADE
);

-- ============================================================
-- 9. REKOMENDASI  (output model ML per pengguna)
-- ============================================================
CREATE TABLE rekomendasi (
    id_rekomendasi      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pengguna         INTEGER NOT NULL,
    id_produk           INTEGER NOT NULL,
    metode              TEXT    NOT NULL DEFAULT 'content_based'
                        CHECK(metode IN (
                            'content_based','collaborative','hybrid'
                        )),
    skor                REAL    NOT NULL DEFAULT 0
                        CHECK(skor BETWEEN 0 AND 1),
    label_alasan        TEXT,   -- "Cocok dengan favoritmu", "Hidden gem pilihan"
    dibuat_pada         DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (id_pengguna) REFERENCES pengguna(id_pengguna)
        ON DELETE CASCADE,
    FOREIGN KEY (id_produk)   REFERENCES produk(id_produk)
        ON DELETE CASCADE
);

-- ============================================================
-- 10. ULASAN  (rating pembeli → umpan balik model ML)
-- ============================================================
CREATE TABLE ulasan (
    id_ulasan           INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pengguna         INTEGER NOT NULL,
    id_produk           INTEGER NOT NULL,
    nilai               INTEGER NOT NULL CHECK(nilai BETWEEN 1 AND 5),
    komentar            TEXT,
    dibuat_pada         DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(id_pengguna, id_produk),   -- satu ulasan per produk per user
    FOREIGN KEY (id_pengguna) REFERENCES pengguna(id_pengguna)
        ON DELETE CASCADE,
    FOREIGN KEY (id_produk)   REFERENCES produk(id_produk)
        ON DELETE CASCADE
);

-- ============================================================
-- INDEX  (percepat query utama)
-- ============================================================
CREATE INDEX idx_produk_pedagang     ON produk(id_pedagang);
CREATE INDEX idx_produk_subkategori  ON produk(id_subkategori);
CREATE INDEX idx_produk_gem          ON produk(adalah_hidden_gem, skor_gem DESC);
CREATE INDEX idx_produk_nama         ON produk(nama_produk);
CREATE INDEX idx_transaksi_pengguna  ON transaksi(id_pengguna, status);
CREATE INDEX idx_transaksi_status    ON transaksi(status);
CREATE INDEX idx_item_transaksi      ON item_transaksi(id_transaksi);
CREATE INDEX idx_item_produk         ON item_transaksi(id_produk);
CREATE INDEX idx_rekomendasi_user    ON rekomendasi(id_pengguna, skor DESC);
CREATE INDEX idx_rekomendasi_produk  ON rekomendasi(id_produk);
CREATE INDEX idx_ulasan_produk       ON ulasan(id_produk);
CREATE INDEX idx_pesanan_status      ON pesanan(status_pesanan);

-- ============================================================
-- SEED DATA
-- ============================================================

-- ── Kategori (sesuai dataset) ───────────────────────────────
INSERT INTO kategori (nama, deskripsi) VALUES
    ('Cleaning Supplies', 'Produk kebersihan dan pembersih rumah tangga'),
    ('Household Items',   'Peralatan rumah tangga umum dan elektronik'),
    ('Garden & Outdoor',  'Peralatan berkebun dan kebutuhan outdoor'),
    ('Condiments',        'Bumbu dapur dan kebutuhan memasak');

-- ── Subkategori (sesuai dataset) ────────────────────────────
INSERT INTO subkategori (id_kategori, nama) VALUES
    -- Cleaning Supplies (1)
    (1, 'Cleaning Supplies'),
    (1, 'Waste Management'),
    (1, 'Cleaning Tools'),
    (1, 'Paper Products'),
    (1, 'Home Fragrance'),
    -- Household Items (2)
    (2, 'Electrical Supplies'),
    (2, 'Home Appliances'),
    (2, 'Household Items'),
    -- Garden & Outdoor (3)
    (3, 'Garden Equipment'),
    (3, 'Gardening Supplies'),
    (3, 'Garden Tools'),
    -- Condiments (4)
    (4, 'Cooking Essentials');

-- ── Admin default ───────────────────────────────────────────
-- Password: admin1234  (hash harus di-generate ulang via Werkzeug)
INSERT INTO pengguna (nama, email, kata_sandi, peran, kota) VALUES
    (
        'Admin Sistem',
        'admin@rumahkita.id',
        'pbkdf2:sha256:600000$GANTI_DENGAN_HASH_ASLI',
        'admin',
        'Jakarta'
    );

-- ── Demo: pengguna pembeli ──────────────────────────────────
-- Password semua: demo1234
INSERT INTO pengguna (nama, email, kata_sandi, peran, kota) VALUES
    ('Budi Santoso',  'pembeli@demo.id',  'pbkdf2:sha256:600000$GANTI_DENGAN_HASH_ASLI', 'pembeli',  'Jakarta'),
    ('Rina Wijaya',   'toko@demo.id',     'pbkdf2:sha256:600000$GANTI_DENGAN_HASH_ASLI', 'pedagang', 'Bandung');

-- ── Demo: toko pedagang ─────────────────────────────────────
INSERT INTO pedagang (id_pengguna, nama_toko, jenis_toko, kota, status) VALUES
    (3, 'Toko Bersih Jakarta', 'Specialty Store', 'Bandung', 'terverifikasi');

-- ── Demo: produk awal ───────────────────────────────────────
INSERT INTO produk
    (id_pedagang, id_subkategori, nama_produk, deskripsi,
     harga_usd, stok, adalah_hidden_gem, skor_gem)
VALUES
    -- Hidden Gem: Cleaning Supplies
    (1, 1, 'Cleaning Spray Anti-Bacterial Premium',
     'Formula anti-bacterial ampuh untuk berbagai permukaan, aroma lavender segar.',
     86.96, 23, 1, 0.82),
    (1, 1, 'Sponge Anti-Kuman 3pcs Set',
     'Spons dapur anti bakteri, tahan lama hingga 3 bulan pemakaian.',
     73.64, 44, 1, 0.76),
    -- Electrical
    (1, 6, 'Extension Cord 5m Safety',
     'Kabel ekstensi dengan proteksi overheat dan surge protection.',
     98.11, 12, 0, 0.38),
    (1, 6, 'Power Strip 5-Slot Surge Protector',
     'Stop kontak 5 lubang dengan proteksi lonjakan arus, kabel 2m.',
     65.55,  8, 1, 0.71),
    -- Garden
    (1, 9, 'Plant Fertilizer Organik 1kg',
     'Pupuk organik kompos premium untuk tanaman hias dan sayuran.',
     54.20, 15, 1, 0.79),
    (1, 11,'Garden Hose 15m Flexible',
     'Selang taman fleksibel anti-kink, sambungan brass tahan karat.',
     89.99, 19, 0, 0.42),
    -- Waste
    (1, 2, 'Trash Can Pedal 20L Stainless',
     'Tempat sampah injak stainless steel, mudah dibersihkan.',
     66.33, 31, 0, 0.45),
    -- Fragrance
    (1, 5, 'Air Freshener Diffuser Lavender',
     'Diffuser elektrik aroma lavender, otomatis semprot tiap 20 menit.',
     45.80, 55, 0, 0.51);

-- ============================================================
-- QUERY REFERENSI
-- ============================================================

-- 1. Produk hidden gem teratas
-- SELECT p.nama_produk, p.harga_usd, p.skor_gem,
--        k.nama AS kategori, s.nama AS subkategori,
--        pg.nama_toko,
--        ROUND(AVG(u.nilai), 1) AS rata_ulasan
-- FROM   produk p
-- JOIN   subkategori s ON p.id_subkategori = s.id_subkategori
-- JOIN   kategori k    ON s.id_kategori    = k.id_kategori
-- JOIN   pedagang pg   ON p.id_pedagang    = pg.id_pedagang
-- LEFT   JOIN ulasan u ON p.id_produk      = u.id_produk
-- WHERE  p.adalah_hidden_gem = 1
-- GROUP  BY p.id_produk
-- ORDER  BY p.skor_gem DESC
-- LIMIT  10;

-- 2. Rekomendasi untuk pengguna tertentu
-- SELECT r.label_alasan, r.skor, r.metode,
--        p.nama_produk, p.harga_usd, p.adalah_hidden_gem
-- FROM   rekomendasi r
-- JOIN   produk p ON r.id_produk = p.id_produk
-- WHERE  r.id_pengguna = :id
-- ORDER  BY r.skor DESC
-- LIMIT  10;

-- 3. Pencarian produk dengan filter lengkap
-- SELECT p.*, k.nama AS kategori, s.nama AS subkategori,
--        pg.nama_toko, pg.kota AS kota_toko,
--        ROUND(AVG(u.nilai), 1) AS rata_ulasan,
--        COUNT(u.id_ulasan)     AS jumlah_ulasan,
--        COUNT(it.id_item)      AS jumlah_terjual
-- FROM   produk p
-- JOIN   subkategori s  ON p.id_subkategori = s.id_subkategori
-- JOIN   kategori k     ON s.id_kategori    = k.id_kategori
-- JOIN   pedagang pg    ON p.id_pedagang    = pg.id_pedagang
-- LEFT   JOIN ulasan u  ON p.id_produk      = u.id_produk
-- LEFT   JOIN item_transaksi it ON p.id_produk = it.id_produk
-- WHERE  p.nama_produk LIKE :keyword        -- opsional
--   AND  k.nama        = :kategori          -- opsional
--   AND  s.nama        = :subkategori       -- opsional
--   AND  p.adalah_hidden_gem = :gem         -- opsional (0/1)
--   AND  p.harga_usd  BETWEEN :min AND :max -- opsional
-- GROUP  BY p.id_produk
-- ORDER  BY p.skor_gem DESC
-- LIMIT  :limit OFFSET :offset;

-- 4. Dashboard pedagang: total pendapatan & pesanan
-- SELECT pg.nama_toko,
--        COUNT(DISTINCT t.id_transaksi) AS total_pesanan,
--        SUM(it.jumlah * it.harga_satuan_usd) AS total_pendapatan_usd,
--        ROUND(AVG(u.nilai), 1) AS rata_ulasan_toko
-- FROM   pedagang pg
-- JOIN   produk p   ON pg.id_pedagang    = p.id_pedagang
-- LEFT   JOIN item_transaksi it ON p.id_produk = it.id_produk
-- LEFT   JOIN transaksi t  ON it.id_transaksi  = t.id_transaksi
--            AND t.status IN ('dibayar','diproses','dikirim','selesai')
-- LEFT   JOIN ulasan u ON p.id_produk = u.id_produk
-- WHERE  pg.id_pedagang = :id
-- GROUP  BY pg.id_pedagang;

-- 5. Perbarui skor gem dari model ML (dipanggil setelah model jalan)
-- UPDATE produk
-- SET    skor_gem = :skor,
--        adalah_hidden_gem = CASE WHEN :skor >= 0.60 THEN 1 ELSE 0 END
-- WHERE  id_produk = :id;

-- 6. Isi rekomendasi baru untuk satu pengguna
-- DELETE FROM rekomendasi WHERE id_pengguna = :id;
-- INSERT INTO rekomendasi (id_pengguna, id_produk, metode, skor, label_alasan)
-- VALUES (:id_pengguna, :id_produk, :metode, :skor, :label);

-- 7. Statistik admin: ringkasan platform
-- SELECT
--     (SELECT COUNT(*) FROM pengguna  WHERE peran = 'pembeli')  AS total_pembeli,
--     (SELECT COUNT(*) FROM pengguna  WHERE peran = 'pedagang') AS total_pedagang,
--     (SELECT COUNT(*) FROM produk)                             AS total_produk,
--     (SELECT COUNT(*) FROM produk WHERE adalah_hidden_gem = 1) AS total_gem,
--     (SELECT COUNT(*) FROM transaksi WHERE status != 'menunggu') AS total_transaksi,
--     (SELECT ROUND(SUM(total_usd), 2)
--      FROM   transaksi
--      WHERE  status IN ('dibayar','diproses','dikirim','selesai')
--     ) AS total_revenue_usd;

-- Produk yang disimpan pembeli
CREATE TABLE wishlist (
    id_pengguna INTEGER NOT NULL REFERENCES pengguna(id_pengguna) ON DELETE CASCADE,
    id_produk   INTEGER NOT NULL REFERENCES produk(id_produk) ON DELETE CASCADE,
    dibuat_pada DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id_pengguna, id_produk)
);

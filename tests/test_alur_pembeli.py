"""Alur pembeli dari keranjang sampai ulasan. Jalankan: python -m unittest discover tests"""
import unittest

from dasar import UjiDasar
from app import app, query

ALAMAT = {'nama': 'Penguji', 'no_hp': '081234567890', 'alamat': 'Jalan Melati nomor 10',
          'kota': 'Yogyakarta', 'pengiriman': 'express', 'metode_bayar': 'E-Wallet'}


class UjiAlurPembeli(UjiDasar):
    def sql(self, perintah, args=()):
        with app.app_context():
            return query(perintah, args, one=True)[0]

    def kirim(self, url, data=None):
        return self.c.post(url, data={'csrf_token': self.token_beranda(), **(data or {})})

    def api(self, url, data):
        return self.c.post(url, json=data, headers={'X-CSRF-Token': self.token_beranda()}).get_json()

    def buat_pesanan(self):
        self.api('/api/cart/add', {'id_produk': 1, 'jumlah': 2})
        self.api('/api/cart/add', {'id_produk': 2})
        uid = self.sql('SELECT MAX(id_pengguna) FROM pengguna')
        item = self.sql('SELECT id_item FROM item_transaksi it JOIN transaksi t USING(id_transaksi) '
                        'WHERE t.id_pengguna=? AND id_produk=1', (uid,))
        res = self.kirim('/checkout', {**ALAMAT, 'items': str(item), 'kupon': 'UMKM10'})
        return int(res.headers['Location'].rsplit('/', 1)[1])

    def test_alur_lengkap(self):
        self.daftar('pembeli', 'alur@uji.id')
        stok = self.sql('SELECT stok FROM produk WHERE id_produk=1')
        harga = self.sql('SELECT harga_usd FROM produk WHERE id_produk=1')
        trx = self.buat_pesanan()
        ongkir_kupon = 18 - 10
        self.assertAlmostEqual(self.sql('SELECT total_usd FROM transaksi WHERE id_transaksi=?', (trx,)),
                               harga * 2 + ongkir_kupon)
        # Item yang tidak dicentang tetap di keranjang.
        self.assertEqual(self.c.get('/api/cart/count').get_json()['count'], 1)
        bayar = self.c.get(f'/pembayaran/{trx}').get_data(as_text=True)
        self.assertIn(f'Konfirmasi Pembayaran — ${harga * 2 + ongkir_kupon:.2f}', bayar)
        self.assertFalse(self.api('/api/ulasan/tambah', {'id_produk': 1, 'nilai': 5})['ok'])

        self.assertTrue(self.api('/api/payment/simulate', {'id_transaksi': trx})['ok'])
        self.assertFalse(self.api('/api/payment/simulate', {'id_transaksi': trx})['ok'])
        self.assertEqual(self.sql('SELECT stok FROM produk WHERE id_produk=1'), stok - 2)
        self.assertEqual(self.c.get(f'/pesanan/{trx}').status_code, 200)

        pembeli = self.sql('SELECT MAX(id_pengguna) FROM pengguna')
        with self.c.session_transaction() as s:
            s['user_id'] = 3          # akun penjual demo
        self.assertEqual(self.c.get('/pedagang/dashboard').status_code, 200)
        self.kirim(f'/pedagang/pesanan/{trx}/kirim')
        with self.c.session_transaction() as s:
            s['user_id'] = pembeli
        self.kirim(f'/pesanan/{trx}/terima')
        self.assertEqual(self.sql('SELECT status FROM transaksi WHERE id_transaksi=?', (trx,)), 'selesai')
        self.assertTrue(self.api('/api/ulasan/tambah', {'id_produk': 1, 'nilai': 4, 'komentar': 'Bagus'})['ok'])
        self.assertIn('Bagus', self.c.get('/produk/1').get_data(as_text=True))
        for halaman in ('/pembeli/pesanan-saya', '/profil', '/keranjang', f'/pesanan/{trx}'):
            self.assertEqual(self.c.get(halaman).status_code, 200, halaman)

    def test_batal_mengembalikan_stok(self):
        self.daftar('pembeli', 'batal@uji.id')
        stok = self.sql('SELECT stok FROM produk WHERE id_produk=1')
        trx = self.buat_pesanan()
        self.api('/api/payment/simulate', {'id_transaksi': trx})
        self.kirim(f'/pesanan/{trx}/batal')
        self.kirim(f'/pesanan/{trx}/batal')
        self.assertEqual(self.sql('SELECT stok FROM produk WHERE id_produk=1'), stok)

    def test_tidak_bisa_melihat_pesanan_orang_lain(self):
        self.daftar('pembeli', 'satu@uji.id')
        trx = self.buat_pesanan()
        self.c.get('/keluar')
        self.daftar('pembeli', 'dua@uji.id')
        self.assertEqual(self.c.get(f'/pesanan/{trx}').status_code, 302)
        self.assertFalse(self.api('/api/payment/simulate', {'id_transaksi': trx})['ok'])

    def test_profil_sandi_dan_wishlist_tersimpan(self):
        self.daftar('pembeli', 'profil@uji.id')
        self.kirim('/profil/update', {'nama': 'Nama Baru', 'no_hp': '0812000111', 'kota': 'Solo',
                                      'tgl_lahir': '', 'alamat': 'Jalan Baru 1'})
        self.assertIn('Nama Baru', self.c.get('/profil').get_data(as_text=True))
        self.kirim('/profil/ganti-sandi', {'sandi_lama': 'rahasia123', 'sandi_baru': 'sandibaru99',
                                           'sandi_konfirm': 'sandibaru99'})
        self.c.get('/keluar')
        self.c.post('/masuk', data={'csrf_token': self.token(), 'email': 'profil@uji.id',
                                    'kata_sandi': 'sandibaru99'})
        self.assertEqual(self.c.get('/profil').status_code, 200)
        self.assertTrue(self.api('/api/wishlist/toggle', {'id_produk': 2})['tersimpan'])
        halaman = self.c.get('/pembeli/wishlist').get_data(as_text=True)
        self.assertEqual(halaman.count('class="wl-card"'), 1)


if __name__ == '__main__':
    unittest.main()

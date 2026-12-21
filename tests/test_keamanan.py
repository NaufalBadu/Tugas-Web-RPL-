"""Uji keamanan dasar. Jalankan: python -m unittest discover tests"""
import os
import re
import shutil
import sys
import tempfile
import unittest

AKAR = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, AKAR)
from app import app  # noqa: E402


class UjiKeamanan(unittest.TestCase):
    def setUp(self):
        # Pakai salinan database supaya data asli tidak berubah.
        self.folder = tempfile.TemporaryDirectory()
        salinan = os.path.join(self.folder.name, 'uji.db')
        shutil.copy(os.path.join(AKAR, 'rumahku.db'), salinan)
        app.config.update(TESTING=True, DATABASE=salinan)
        self.c = app.test_client()

    def tearDown(self):
        self.folder.cleanup()

    def token(self):
        html = self.c.get('/daftar', follow_redirects=True).get_data(as_text=True)
        return re.search(r'name="csrf-token" content="([^"]+)"', html)[1]

    def daftar(self, peran, email):
        return self.c.post('/daftar', data={
            'csrf_token': self.token(), 'nama': 'Penguji', 'email': email,
            'kata_sandi': 'rahasia123', 'konfirmasi': 'rahasia123', 'peran': peran,
        })

    def test_tidak_bisa_daftar_sebagai_admin(self):
        self.daftar('admin', 'a@uji.id')
        with self.c.session_transaction() as s:
            self.assertNotIn('user_id', s)

    def test_pembeli_tidak_bisa_buka_dashboard_toko(self):
        self.daftar('pembeli', 'b@uji.id')
        self.assertEqual(self.c.get('/pedagang/dashboard').status_code, 302)
        self.assertEqual(self.c.get('/admin/dashboard').status_code, 302)

    def test_pedagang_bisa_buka_dashboard_sendiri(self):
        self.daftar('pedagang', 'c@uji.id')
        self.assertEqual(self.c.get('/pedagang/dashboard').status_code, 200)

    def test_post_tanpa_token_ditolak(self):
        self.daftar('pembeli', 'd@uji.id')
        res = self.c.post('/api/cart/add', json={'id_produk': 1})
        self.assertEqual(res.status_code, 400)
        res = self.c.post('/api/cart/add', json={'id_produk': 1},
                          headers={'X-CSRF-Token': self.token_beranda()})
        self.assertTrue(res.get_json()['ok'])

    def token_beranda(self):
        html = self.c.get('/').get_data(as_text=True)
        return re.search(r'name="csrf-token" content="([^"]+)"', html)[1]

    def test_next_ke_situs_luar_diabaikan(self):
        self.daftar('pembeli', 'e@uji.id')
        for tujuan in ('https://contoh.com', '//contoh.com', '/\\contoh.com'):
            self.c.get('/keluar')
            res = self.c.post('/masuk', query_string={'next': tujuan}, data={
                'csrf_token': self.token(), 'email': 'e@uji.id',
                'kata_sandi': 'rahasia123'})
            self.assertEqual(res.headers['Location'], '/')


if __name__ == '__main__':
    unittest.main()

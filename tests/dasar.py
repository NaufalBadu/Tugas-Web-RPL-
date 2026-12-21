"""Persiapan bersama untuk semua uji."""
import os
import re
import shutil
import sys
import tempfile
import unittest

AKAR = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, AKAR)
from app import app  # noqa: E402


class UjiDasar(unittest.TestCase):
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

    def token_beranda(self):
        html = self.c.get('/').get_data(as_text=True)
        return re.search(r'name="csrf-token" content="([^"]+)"', html)[1]

"""Faz 4 testleri: kamera hareket algılama ve sunucuya bildirme."""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import kamera_izle  # noqa: E402
from kamera_izle import BOS, CALISIYOR, DurumGonderici, MakineIzleyici  # noqa: E402

FPS = 10


def kare(konum=None):
    goruntu = np.zeros((100, 200, 3), np.uint8)
    if konum is not None:
        x = 10 + (konum * 15) % 60
        goruntu[30:60, x:x + 20] = 255
    return goruntu


class SahteSunucu(BaseHTTPRequestHandler):
    def do_POST(self):
        govde = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.istekler.append(
            (self.path, self.headers.get("X-API-Key"), json.loads(govde))
        )
        self.send_response(self.server.kod)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


class HareketTestleri(unittest.TestCase):
    def oynat(self, izleyici, kareler, baslangic=0):
        for i, k in enumerate(kareler):
            izleyici.isle(k, (baslangic + i) / FPS)
        return izleyici.durum

    def test_hareketsiz_makine_bos_kalir(self):
        izleyici = MakineIzleyici(1, (0, 0, 100, 100))
        self.assertEqual(self.oynat(izleyici, [kare(0)] * 50), BOS)

    def test_surekli_hareket_calisiyor_yapar(self):
        izleyici = MakineIzleyici(1, (0, 0, 100, 100))
        self.assertEqual(self.oynat(izleyici, [kare(i) for i in range(30)]), CALISIYOR)

    def test_anlik_hareket_durumu_degistirmez(self):
        izleyici = MakineIzleyici(1, (0, 0, 100, 100))
        kareler = [kare(0)] * 10 + [kare(i) for i in range(4)] + [kare(3)] * 30
        self.assertEqual(self.oynat(izleyici, kareler), BOS)

    def test_kisa_duraklama_calisiyoru_bozmaz_uzunu_bosaltir(self):
        izleyici = MakineIzleyici(1, (0, 0, 100, 100), durma=5)
        self.oynat(izleyici, [kare(i) for i in range(30)])
        self.assertEqual(self.oynat(izleyici, [kare(29)] * 30, 30), CALISIYOR)
        self.assertEqual(self.oynat(izleyici, [kare(29)] * 30, 60), BOS)

    def test_baska_bolgedeki_hareket_etkilemez(self):
        izleyici = MakineIzleyici(2, (100, 0, 100, 100))
        self.assertEqual(self.oynat(izleyici, [kare(i) for i in range(30)]), BOS)


class SahteKamera:
    def __init__(self, goruntu):
        self.goruntu = goruntu

    def read(self):
        return self.goruntu is not None, self.goruntu


class KareOkumaTestleri(unittest.TestCase):
    def boyut(self, genislik, yukseklik):
        var, k = kamera_izle.kare_oku(SahteKamera(np.zeros((yukseklik, genislik, 3), np.uint8)))
        self.assertTrue(var)
        return k.shape[1], k.shape[0]

    def test_buyuk_goruntu_ekrana_sigar(self):
        self.assertEqual(self.boyut(1080, 1920), (360, 640))
        self.assertEqual(self.boyut(1920, 1080), (960, 540))

    def test_kucuk_goruntu_degismez(self):
        self.assertEqual(self.boyut(960, 360), (960, 360))

    def test_goruntu_bitince_bos_doner(self):
        self.assertEqual(kamera_izle.kare_oku(SahteKamera(None)), (False, None))


class BolgeTestleri(unittest.TestCase):
    def test_kaydet_ve_yukle(self):
        with tempfile.TemporaryDirectory() as klasor:
            dosya = os.path.join(klasor, "b.json")
            kamera_izle.bolgeleri_kaydet(dosya, {40: (1, 2, 30, 40)})
            self.assertEqual(kamera_izle.bolgeleri_yukle(dosya), {40: (1, 2, 30, 40)})

    def test_goruntu_disindaki_bolge_reddedilir(self):
        with self.assertRaises(ValueError):
            kamera_izle.bolgeleri_dogrula({1: (150, 0, 100, 50)}, kare())


class GonderimTestleri(unittest.TestCase):
    def setUp(self):
        self.sunucu = HTTPServer(("127.0.0.1", 0), SahteSunucu)
        self.sunucu.istekler = []
        self.sunucu.kod = 200
        threading.Thread(target=self.sunucu.serve_forever, daemon=True).start()
        self.adres = f"http://127.0.0.1:{self.sunucu.server_port}"

    def tearDown(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()

    def test_yalnizca_degisen_durum_gonderilir(self):
        gonderici = DurumGonderici(self.adres, "gizli")
        for durum in (BOS, BOS, CALISIYOR, CALISIYOR):
            gonderici.guncelle({40: durum})
        self.assertEqual(self.sunucu.istekler, [
            ("/api/kamera_guncelle", "gizli", {"machine_id": 40, "durum": BOS}),
            ("/api/kamera_guncelle", "gizli", {"machine_id": 40, "durum": CALISIYOR}),
        ])

    def test_basarisiz_gonderim_yeniden_denenir(self):
        gonderici = DurumGonderici(self.adres)
        self.sunucu.kod = 500
        gonderici.guncelle({1: CALISIYOR})
        self.sunucu.kod = 200
        gonderici._sonraki_deneme = 0
        gonderici.guncelle({1: CALISIYOR})
        self.assertEqual(len(self.sunucu.istekler), 2)


if __name__ == "__main__":
    unittest.main()

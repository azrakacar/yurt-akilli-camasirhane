"""Arayüz testleri: sayfanın giriş durumuna göre doğru ekranı göstermesi."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

HTML = {"Accept": "text/html"}


class ArayuzTestleri(unittest.TestCase):
    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.addCleanup(self.klasor.cleanup)
        uygulama = create_app({"TESTING": True, "DB_NAME": os.path.join(self.klasor.name, "test.db"),
                               "YONETICI_SIFRESI": "gizli"})
        self.istemci = uygulama.test_client()

    def kayit_ve_giris(self, ad="Test Öğrenci"):
        self.istemci.post("/kayit", json={"ad_soyad": ad, "oda_no": "304", "sifre": "1234"})
        self.istemci.post("/giris", json={"oda_no": "304", "sifre": "1234"})

    def test_oturumsuz_giris_ekrani(self):
        sayfa = self.istemci.get("/", headers=HTML).get_data(as_text=True)
        self.assertIn('id="form-giris"', sayfa)
        self.assertNotIn('id="sekme-ana"', sayfa)

    def test_oturumlu_uygulama_ekrani(self):
        self.kayit_ve_giris()
        sayfa = self.istemci.get("/", headers=HTML).get_data(as_text=True)
        self.assertIn('id="sekme-ana"', sayfa)
        self.assertNotIn('id="form-giris"', sayfa)

    def test_kullanici_adi_kacislanir(self):
        self.kayit_ve_giris("<script>alert(1)</script>")
        sayfa = self.istemci.get("/", headers=HTML).get_data(as_text=True)
        self.assertNotIn("<script>alert", sayfa)

    def test_kapi_qr_sonucu_ekranda_gosterilir(self):
        self.kayit_ve_giris()
        sayfa = self.istemci.get("/kapi_qr_okut", headers=HTML, follow_redirects=True)
        self.assertIn("Onaylanacak bekleyen randevu bulunamadı", sayfa.get_data(as_text=True))

    def test_statik_dosyalar_sunulur(self):
        for dosya in ("arayuz.css", "arayuz.js"):
            with self.istemci.get(f"/static/{dosya}") as yanit:
                self.assertEqual(yanit.status_code, 200)

    def test_ilk_ekranda_iki_rol_var(self):
        sayfa = self.istemci.get("/", headers=HTML).get_data(as_text=True)
        self.assertIn("Öğrenci girişi", sayfa)
        self.assertIn("Yönetici girişi", sayfa)

    def test_yonetici_verileri_korunur(self):
        yol = "/api/yonetici/randevular?tarih=2030-01-01"
        self.assertEqual(self.istemci.get(yol).status_code, 401)
        self.kayit_ve_giris()
        self.assertEqual(self.istemci.get(yol).status_code, 401)
        self.assertEqual(self.istemci.get("/yonetici", headers=HTML).status_code, 302)
        self.istemci.post("/yonetici/giris", data={"sifre": "yanlis"})
        self.assertEqual(self.istemci.get(yol).status_code, 401)

    def test_yonetici_randevulari_gorur(self):
        self.kayit_ve_giris()
        self.istemci.post("/randevu_al", json={"machine_id": 7, "tarih": "2030-01-01", "saat": "11:00"})
        self.istemci.post("/yonetici/giris", data={"sifre": "gizli"})
        veri = self.istemci.get("/api/yonetici/randevular?tarih=2030-01-01").get_json()
        self.assertEqual([(r["oda_no"], r["makine_adi"]) for r in veri["randevular"]], [("304", "Makine #7")])
        self.assertEqual(self.istemci.get("/yonetici", headers=HTML).status_code, 200)


if __name__ == "__main__":
    unittest.main()

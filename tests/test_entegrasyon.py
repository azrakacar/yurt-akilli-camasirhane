"""Entegrasyon testleri: QR okutma, giriş sonrası dönüş, tamamlanma ve yayın ayarları."""

from datetime import datetime, timedelta
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

import config  # noqa: E402
import services  # noqa: E402
from app import create_app  # noqa: E402
from db import get_db  # noqa: E402

HTML = {"Accept": "text/html"}
SIMDI = datetime(2030, 1, 10, 11, 5)


class QrAkisiTestleri(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        self.db = os.path.join(klasor.name, "test.db")
        self.app = create_app({"TESTING": True, "DB_NAME": self.db, "YONETICI_SIFRESI": "gizli"})
        self.saat_ayarla(SIMDI)
        self.ogrenci = self.app.test_client()
        self.ogrenci.post("/kayit", json={"ad_soyad": "Ayşe Yılmaz", "oda_no": "304", "sifre": "1234"})
        self.ogrenci.post("/giris", json={"oda_no": "304", "sifre": "1234"})

    def saat_ayarla(self, zaman):
        for hedef in ("services.turkiye_saati", "config.simdi"):
            yama = mock.patch(hedef, return_value=zaman)
            yama.start()
            self.addCleanup(yama.stop)

    def randevu_ekle(self, saat="11:00", tarih="2030-01-10", makine=7):
        conn = get_db(self.db)
        try:
            return conn.execute(
                "INSERT INTO appointments (user_id, machine_id, tarih, saat, olusturma_zamani) VALUES (1,?,?,?,'')",
                (makine, tarih, saat),
            ).lastrowid
        finally:
            conn.close()

    def durum(self, randevu_id):
        conn = get_db(self.db)
        try:
            return conn.execute("SELECT durum FROM appointments WHERE id = ?", (randevu_id,)).fetchone()[0]
        finally:
            conn.close()

    def kapi(self, istemci=None):
        yanit = (istemci or self.ogrenci).get("/kapi_qr_okut", headers=HTML)
        return yanit.status_code, yanit.get_data(as_text=True)

    def test_onay_ekrani_ve_tekrar_okutma(self):
        rid = self.randevu_ekle()
        for _ in range(2):   # Aynı QR ikinci kez okutulunca da onay görünür
            kod, sayfa = self.kapi()
            self.assertEqual(kod, 200)
            self.assertIn("<h1>Randevu onaylandı</h1>", sayfa)
            self.assertIn("Makine #7", sayfa)
        self.assertEqual(self.durum(rid), "AKTİF (QR ONAYLI)")

    def test_erken_okutma_uyarisi(self):
        rid = self.randevu_ekle(saat="15:00")
        kod, sayfa = self.kapi()
        self.assertEqual(kod, 409)
        self.assertIn("<h1>Onaylanamadı</h1>", sayfa)
        self.assertIn("14:45", sayfa)
        self.assertEqual(self.durum(rid), "BEKLİYOR")

    def test_gec_okutma_uyarisi(self):
        rid = self.randevu_ekle(saat="09:00")
        kod, sayfa = self.kapi()
        self.assertEqual(kod, 404)
        self.assertIn("randevun iptal oldu", sayfa)
        self.assertEqual(self.durum(rid), "İPTAL (SÜRE DOLDU)")

    def test_onaylidan_sonra_acik_olan_sonraki_randevu_onaylanir(self):
        ilk, ikinci = self.randevu_ekle(makine=7), self.randevu_ekle(makine=8)
        self.kapi()
        self.kapi()
        self.assertEqual({self.durum(ilk), self.durum(ikinci)}, {"AKTİF (QR ONAYLI)"})

    def test_giris_yapinca_onaya_donulur(self):
        rid = self.randevu_ekle()
        telefon = self.app.test_client()
        self.assertEqual(self.kapi(telefon)[0], 302)
        self.assertIn('data-ekran-ac="ogrenci"', telefon.get("/", headers=HTML).get_data(as_text=True))
        yanit = telefon.post("/giris", data={"oda_no": "304", "sifre": "1234"}, headers=HTML, follow_redirects=True)
        self.assertIn("Randevu onaylandı", yanit.get_data(as_text=True))
        self.assertEqual(self.durum(rid), "AKTİF (QR ONAYLI)")

    def qr_yolu(self, randevu_id):
        with mock.patch("app.qrcode.make", side_effect=ValueError) as yapici, self.assertRaises(ValueError):
            self.ogrenci.get(f"/qr/{randevu_id}.png")
        return re.sub(r"^https?://[^/]+", "", yapici.call_args[0][0])

    def test_gorevli_ogrencinin_qr_kodunu_okutur(self):
        rid = self.randevu_ekle()
        yol = self.qr_yolu(rid)
        gorevli = self.app.test_client()
        self.assertEqual(gorevli.get(yol, headers=HTML).status_code, 302)
        self.assertEqual(self.durum(rid), "BEKLİYOR")
        yanit = gorevli.post("/yonetici/giris", data={"sifre": "gizli"}, headers=HTML, follow_redirects=True)
        sayfa = yanit.get_data(as_text=True)
        self.assertIn("Randevu onaylandı", sayfa)
        self.assertIn("Ayşe Yılmaz", sayfa)
        self.assertEqual(self.durum(rid), "AKTİF (QR ONAYLI)")

    def test_ogrenci_kendi_qr_kodunu_onaylayamaz_ve_sahte_kod_reddedilir(self):
        rid = self.randevu_ekle()
        self.assertEqual(self.ogrenci.get(self.qr_yolu(rid), headers=HTML).status_code, 302)
        self.assertEqual(self.durum(rid), "BEKLİYOR")
        gorevli = self.app.test_client()
        gorevli.post("/yonetici/giris", data={"sifre": "gizli"})
        yanit = gorevli.get("/yonetici/qr/sahte", headers=HTML)
        self.assertEqual(yanit.status_code, 400)
        self.assertIn("geçerli değil", yanit.get_data(as_text=True))

    def test_baskasinin_randevu_bilgisi_gosterilmez(self):
        rid = self.randevu_ekle()
        baska = self.app.test_client()
        baska.post("/kayit", json={"ad_soyad": "Zeynep Ak", "oda_no": "305", "sifre": "1234"})
        baska.post("/giris", json={"oda_no": "305", "sifre": "1234"})
        yanit = baska.get(f"/kapi_qr_okut?randevu_id={rid}", headers=HTML)
        self.assertEqual(yanit.status_code, 403)
        self.assertNotIn("Ayşe", yanit.get_data(as_text=True))

    def test_suresi_biten_onayli_randevu_tamamlanir(self):
        rid = self.randevu_ekle()
        self.kapi()
        conn = get_db(self.db)
        self.addCleanup(conn.close)
        services.suresi_dolan_randevulari_iptal_et(conn, now=SIMDI + timedelta(minutes=114))
        self.assertEqual(self.durum(rid), "AKTİF (QR ONAYLI)")
        services.suresi_dolan_randevulari_iptal_et(conn, now=SIMDI + timedelta(minutes=115))
        self.assertEqual(self.durum(rid), "TAMAMLANDI")


class YayinAyarlariTestleri(unittest.TestCase):
    def test_saat_turkiye_saatidir(self):
        fark = config.simdi() - datetime.now(tz=__import__("datetime").timezone.utc).replace(tzinfo=None)
        self.assertAlmostEqual(fark.total_seconds(), 3 * 3600, delta=5)

    def calistir(self, **ek):
        with tempfile.TemporaryDirectory() as klasor:
            ortam = {**os.environ, "DB_PATH": os.path.join(klasor, "y.db"), "YAYIN_ORTAMI": "1", **ek}
            return subprocess.run([sys.executable, "-c", "import app"], cwd=KOK, env=ortam, capture_output=True)

    def test_yayinda_gizli_anahtarlar_zorunlu(self):
        self.assertNotEqual(self.calistir().returncode, 0)
        tam = self.calistir(FLASK_SECRET_KEY="a", CAMERA_API_KEY="b", YONETICI_SIFRESI="c")
        self.assertEqual(tam.returncode, 0, tam.stderr)


if __name__ == "__main__":
    unittest.main()

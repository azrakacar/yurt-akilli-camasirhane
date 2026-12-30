"""Kameranın başlattığı yıkama geri sayımının testleri."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta

from app import create_app
from db import get_db
from services import kamera_durumu_guncelle, randevu_qr_onayla, yikama_bilgisi, yikama_suresi_ayarla

SAAT = datetime(2030, 1, 10, 15, 0)
BOS, CALISIYOR = "BOŞ", "ÇALIŞIYOR"


def dk(dakika):
    return SAAT + timedelta(minutes=dakika)


class YikamaTestleri(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.remove, self.db_path)
        self.app = create_app({"TESTING": True, "DB_NAME": self.db_path, "SECRET_KEY": "test", "CAMERA_API_KEY": None})
        self.sql("INSERT INTO users VALUES (1, 'Ayşe', '304', 'h', 't'), (2, 'Elif', '304', 'h', 't')")

    def sql(self, sorgu, *degerler):
        conn = get_db(self.db_path)
        try:
            return conn.execute(sorgu, degerler).fetchall()
        finally:
            conn.close()

    def randevu(self, rid, user_id=1, saat="15:00", durum="AKTİF (QR ONAYLI)", makine=7):
        self.sql("INSERT INTO appointments (id, user_id, machine_id, tarih, saat, durum, olusturma_zamani) "
                 "VALUES (?, ?, ?, '2030-01-10', ?, ?, 't')", rid, user_id, makine, saat, durum)

    def kamera(self, durum, dakika):
        self.assertTrue(kamera_durumu_guncelle(self.db_path, 7, durum, now=dk(dakika))[0])

    def yikama(self, rid, dakika):
        return yikama_bilgisi(self.sql("SELECT * FROM appointments WHERE id = ?", rid)[0], now=dk(dakika))

    def bitis(self, rid, dakika):
        return datetime.fromisoformat(self.yikama(rid, dakika)["bitis"])

    def test_makine_donunce_sayim_baslar(self):
        self.randevu(1)
        self.assertIsNone(self.yikama(1, 5))
        self.kamera(CALISIYOR, 5)
        self.assertEqual(self.bitis(1, 6), dk(65))

    def test_onaysiz_randevuda_sayim_baslamaz(self):
        self.randevu(1, durum="BEKLİYOR")
        self.kamera(CALISIYOR, 5)
        self.assertIsNone(self.yikama(1, 6))

    def test_kisa_duraklama_sayimi_bozmaz(self):
        self.randevu(1)
        self.kamera(CALISIYOR, 0)
        self.kamera(BOS, 20)
        self.assertTrue(self.yikama(1, 21)["durdu"])
        self.kamera(CALISIYOR, 22)
        self.assertFalse(self.yikama(1, 23)["durdu"])
        self.assertEqual(self.bitis(1, 23), dk(60))

    def test_makine_erken_durursa_bes_dakika_sonra_biter(self):
        self.randevu(1)
        self.kamera(CALISIYOR, 0)
        self.kamera(BOS, 40)
        self.assertEqual(self.bitis(1, 41), dk(45))
        self.assertIsNone(self.yikama(1, 75))

    def test_sure_asilinca_duraklama_yeni_sayim_baslatmaz(self):
        self.randevu(1)
        self.kamera(CALISIYOR, 0)
        self.kamera(BOS, 62)
        self.kamera(CALISIYOR, 63)
        self.assertEqual(self.bitis(1, 63), dk(60))

    def test_ikinci_yikama_yeniden_sayar(self):
        self.randevu(1)
        self.kamera(CALISIYOR, 0)
        self.kamera(BOS, 30)
        self.kamera(CALISIYOR, 40)
        self.assertEqual(self.bitis(1, 41), dk(100))

    def test_sonraki_ogrencinin_sayimi_ayridir(self):
        self.randevu(1)
        self.randevu(2, user_id=2, saat="17:00")
        self.kamera(CALISIYOR, 0)
        self.assertIsNone(self.yikama(2, 1))
        self.sql("UPDATE appointments SET durum = 'TAMAMLANDI' WHERE id = 1")
        self.kamera(CALISIYOR, 125)  # Kamera arada kapanmış, durma bildirimi gelmemiş
        self.assertEqual(self.bitis(2, 126), dk(185))
        self.assertIsNone(self.yikama(1, 126))

    def test_onaydan_once_calisan_makinede_onayla_baslar(self):
        self.randevu(1, durum="BEKLİYOR")
        self.kamera(CALISIYOR, 2)
        self.assertTrue(randevu_qr_onayla(self.db_path, 1, 1, now=dk(4))[0])
        self.assertEqual(self.bitis(1, 5), dk(64))

    def test_ogrenci_sureyi_duzeltir(self):
        self.randevu(1)
        def ayarla(user_id, sure, dakika=10):
            return yikama_suresi_ayarla(self.db_path, 1, user_id, sure, now=dk(dakika))[2]
        self.assertEqual(ayarla(1, 30), 409)  # Makine henüz çalışmıyor
        self.kamera(CALISIYOR, 0)
        self.assertEqual(ayarla(2, 30), 403)
        for gecersiz in (0, 181, "30", None, True, 2.5):
            self.assertEqual(ayarla(1, gecersiz), 400)
        self.assertEqual(ayarla(1, 47), 200)
        self.assertEqual(self.bitis(1, 11), dk(57))
        self.assertEqual(ayarla(1, 30, dakika=58), 409)

    def test_api_yalnizca_kendi_yikamasini_gosterir(self):
        with self.app.test_client() as istemci:
            self.assertEqual(istemci.post("/yikama_suresi", json={}).status_code, 401)
            istemci.post("/kayit", json={"ad_soyad": "Zeynep", "oda_no": "1", "sifre": "1234"})
            istemci.post("/giris", json={"ad_soyad": "Zeynep", "oda_no": "1", "sifre": "1234"})
            self.randevu(1)
            self.randevu(2, user_id=3, makine=8)
            istemci.post("/api/kamera_guncelle", json={"machine_id": 8, "durum": CALISIYOR})
            veri = istemci.get("/api/randevularim").get_json()
            self.assertEqual([r["id"] for r in veri["randevular"]], [2])
            self.assertIn("simdi", veri)
            self.assertEqual(istemci.get("/bildirim.js").mimetype.split("/")[1], "javascript")


if __name__ == "__main__":
    unittest.main()

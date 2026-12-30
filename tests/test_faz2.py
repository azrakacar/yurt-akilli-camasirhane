from datetime import datetime, timedelta
import os
import tempfile
import threading
import unittest

from app import create_app
from db import get_db
from services import (
    randevu_olustur,
    randevu_qr_onayla,
    suresi_dolan_randevulari_iptal_et,
)


class Faz2TestCase(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app(
            {
                "TESTING": True,
                "DB_NAME": self.db_path,
                "SECRET_KEY": "test-secret-key",
                "ALLOW_PAST_BOOKING": False,
            }
        )
        self.client = self.app.test_client()
        self.base_date = datetime.now().date() + timedelta(days=5)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def _register_and_login(self, oda_no, ad_soyad="Test Öğrenci", sifre="1234", client=None):
        c = client or self.client
        reg = c.post(
            "/kayit",
            json={"ad_soyad": ad_soyad, "oda_no": oda_no, "sifre": sifre},
        )
        self.assertIn(reg.status_code, (201, 409))
        user_id = reg.get_json()["kullanici"]["id"] if reg.status_code == 201 else None
        login = c.post("/giris", json={"oda_no": oda_no, "sifre": sifre})
        self.assertEqual(login.status_code, 200)
        return user_id or login.get_json()["kullanici"]["id"]

    def _date_str(self, offset_days=0):
        return (self.base_date + timedelta(days=offset_days)).strftime("%Y-%m-%d")

    def test_40_machine_availability_changes_by_date_and_hour(self):
        tarih_1 = self._date_str(0)
        tarih_2 = self._date_str(2)

        self._register_and_login("101")
        r1 = self.client.post(
            "/randevu_al",
            json={"machine_id": 1, "tarih": tarih_1, "saat": "11:00"},
        )
        r2 = self.client.post(
            "/randevu_al",
            json={"machine_id": 40, "tarih": tarih_1, "saat": "11:00"},
        )
        r3 = self.client.post(
            "/randevu_al",
            json={"machine_id": 15, "tarih": tarih_2, "saat": "19:00"},
        )
        self.assertEqual((r1.status_code, r2.status_code, r3.status_code), (201, 201, 201))

        # tarih_1 & 11:00 -> 2 dolu (1 ve 40), 38 uygun
        resp_t1_11 = self.client.get(f"/api/dolu_saatler?tarih={tarih_1}&saat=11:00")
        self.assertEqual(resp_t1_11.status_code, 200)
        d1 = resp_t1_11.get_json()
        self.assertEqual(d1["makine_sayisi"], 40)
        self.assertEqual(len(d1["makineler"]), 40)
        self.assertEqual(d1["dolu_makineler"], [1, 40])
        self.assertEqual(d1["dolu_sayisi"], 2)
        self.assertEqual(d1["uygun_sayisi"], 38)
        self.assertIn("/40 makine", d1["yogunluk_ozeti"])
        by_id_t1 = {m["id"]: m for m in d1["makineler"]}
        self.assertEqual(by_id_t1[1]["secili_saat_durumu"], "DOLU")
        self.assertEqual(by_id_t1[40]["secili_saat_durumu"], "DOLU")
        self.assertEqual(by_id_t1[2]["secili_saat_durumu"], "UYGUN")

        # tarih_1 & 13:00 -> 0 dolu, 40 uygun
        d1_13 = self.client.get(f"/api/dolu_saatler?tarih={tarih_1}&saat=13:00").get_json()
        self.assertEqual(d1_13["dolu_sayisi"], 0)
        self.assertEqual(d1_13["uygun_sayisi"], 40)

        # tarih_2 & 19:00 -> 1 dolu (15), 39 uygun
        d2_19 = self.client.get(f"/api/dolu_saatler?tarih={tarih_2}&saat=19:00").get_json()
        self.assertEqual(d2_19["dolu_makineler"], [15])
        self.assertEqual(d2_19["uygun_sayisi"], 39)

        # İptal edilen slot tekrar UYGUN olmalı
        r1_id = r1.get_json()["randevu"]["id"]
        cancel_resp = self.client.post(
            f"/randevu_iptal/{r1_id}",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(cancel_resp.status_code, 200)
        d1_after = self.client.get(f"/api/dolu_saatler?tarih={tarih_1}&saat=11:00").get_json()
        self.assertEqual(d1_after["dolu_makineler"], [40])
        self.assertEqual(d1_after["uygun_sayisi"], 39)

        # Geçersiz tarih veya saat -> 400
        self.assertEqual(self.client.get("/api/dolu_saatler?tarih=2026-99-99").status_code, 400)
        self.assertEqual(
            self.client.get(f"/api/dolu_saatler?tarih={tarih_1}&saat=08:00").status_code,
            400,
        )

    def test_past_date_and_same_day_past_hour_blocked_with_config_toggle(self):
        uid = self._register_and_login("102")
        fixed_now = datetime(2026, 12, 21, 16, 30, 0)

        # Geçmiş tarih -> red
        ok, msg, code, _ = randevu_olustur(
            self.db_path, uid, 1, "2026-12-20", "19:00", now=fixed_now, allow_past=False
        )
        self.assertFalse(ok)
        self.assertEqual(code, 400)
        self.assertIn("Geçmiş", msg)

        # Aynı gün geçmiş saat (15:00 <= 16:30) -> red
        ok, msg, code, _ = randevu_olustur(
            self.db_path, uid, 1, "2026-12-21", "15:00", now=fixed_now, allow_past=False
        )
        self.assertFalse(ok)
        self.assertEqual(code, 400)
        self.assertIn("geçmiş bir saat", msg.lower())

        # Aynı gün gelecek saat (17:00 > 16:30) -> izin
        ok, _, code, _ = randevu_olustur(
            self.db_path, uid, 1, "2026-12-21", "17:00", now=fixed_now, allow_past=False
        )
        self.assertTrue(ok)
        self.assertEqual(code, 201)

        # ALLOW_PAST_BOOKING=True ile demo/test amaçlı geçmiş tarih/saate izin verilmeli
        ok, _, code, _ = randevu_olustur(
            self.db_path, uid, 2, "2026-12-21", "09:00", now=fixed_now, allow_past=True
        )
        self.assertTrue(ok)
        self.assertEqual(code, 201)

    def test_user_quota_daily_monthly_and_two_day_gap(self):
        # Ay sınırına takılmamak için sabit ay içi tarihler (2026-12-01, 02, 03, 05, 07)
        uid_1 = self._register_and_login("201")
        uid_2 = self._register_and_login("202")
        fixed_now = datetime(2026, 12, 1, 8, 0, 0)

        # Günlük 2 hak: 1. ve 2. başarılı, 3. red
        ok1, _, c1, _ = randevu_olustur(self.db_path, uid_1, 1, "2026-12-01", "09:00", now=fixed_now)
        ok2, _, c2, _ = randevu_olustur(self.db_path, uid_1, 2, "2026-12-01", "11:00", now=fixed_now)
        ok3, msg3, c3, _ = randevu_olustur(self.db_path, uid_1, 3, "2026-12-01", "13:00", now=fixed_now)
        self.assertTrue(ok1 and ok2)
        self.assertEqual((c1, c2), (201, 201))
        self.assertFalse(ok3)
        self.assertEqual(c3, 400)
        self.assertIn("maksimum 2", msg3)

        # 2 gün ara kuralı: 2026-12-02 red (1 gün ara), 2026-12-03 serbest (2 gün ara)
        ok_gap, msg_gap, c_gap, _ = randevu_olustur(
            self.db_path, uid_1, 4, "2026-12-02", "09:00", now=fixed_now
        )
        self.assertFalse(ok_gap)
        self.assertEqual(c_gap, 400)
        self.assertIn("2 gün ara", msg_gap)

        ok4, _, c4, r4 = randevu_olustur(
            self.db_path, uid_1, 4, "2026-12-03", "09:00", now=fixed_now
        )
        ok5, _, c5, _ = randevu_olustur(
            self.db_path, uid_1, 5, "2026-12-03", "11:00", now=fixed_now
        )
        self.assertTrue(ok4 and ok5)
        self.assertEqual((c4, c5), (201, 201))

        # Aylık 4 hak doldu -> 5. randevu red
        ok_month, msg_month, c_month, _ = randevu_olustur(
            self.db_path, uid_1, 6, "2026-12-06", "09:00", now=fixed_now
        )
        self.assertFalse(ok_month)
        self.assertEqual(c_month, 400)
        self.assertIn("Aylık maksimum 4", msg_month)

        # Farklı user_id'nin kotası bağımsız olmalı
        ok_u2, _, c_u2, _ = randevu_olustur(
            self.db_path, uid_2, 6, "2026-12-02", "09:00", now=fixed_now
        )
        self.assertTrue(ok_u2)
        self.assertEqual(c_u2, 201)

        # İptal edilen randevu kotadan düşmez
        conn = get_db(self.db_path)
        try:
            conn.execute("UPDATE appointments SET durum = 'İPTAL EDİLDİ' WHERE id = ?", (r4["id"],))
        finally:
            conn.close()
        ok_after_cancel, _, c_after, _ = randevu_olustur(
            self.db_path, uid_1, 7, "2026-12-06", "09:00", now=fixed_now
        )
        self.assertTrue(ok_after_cancel)
        self.assertEqual(c_after, 201)

        # Geçersiz makine (41) ve saat reddedilmeli
        ok_m, _, c_m, _ = randevu_olustur(self.db_path, uid_2, 41, "2026-12-10", "09:00", now=fixed_now)
        self.assertFalse(ok_m)
        self.assertEqual(c_m, 400)

    def test_15_minute_timeout_transitions_to_expired_and_frees_slot(self):
        uid_1 = self._register_and_login("301")
        uid_2 = self._register_and_login("302")
        t0 = datetime(2026, 12, 25, 10, 0, 0)

        ok, _, code, randevu = randevu_olustur(
            self.db_path, uid_1, 10, "2026-12-26", "11:00", now=t0
        )
        self.assertTrue(ok)
        self.assertEqual(code, 201)
        rid = randevu["id"]

        # Süre randevu saatinde başlar: 11:14'te hala BEKLİYOR olmalı
        randevu_saati = datetime(2026, 12, 26, 11, 0, 0)
        t14 = randevu_saati + timedelta(minutes=14)
        conn = get_db(self.db_path)
        try:
            expired_14 = suresi_dolan_randevulari_iptal_et(conn, now=t14)
            durum_14 = conn.execute("SELECT durum FROM appointments WHERE id = ?", (rid,)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(expired_14, 0)
        self.assertEqual(durum_14, "BEKLİYOR")

        # 11:15'te İPTAL (SÜRE DOLDU) olmalı
        t15 = randevu_saati + timedelta(minutes=15)
        conn = get_db(self.db_path)
        try:
            expired_15 = suresi_dolan_randevulari_iptal_et(conn, now=t15)
            durum_15 = conn.execute("SELECT durum FROM appointments WHERE id = ?", (rid,)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(expired_15, 1)
        self.assertEqual(durum_15, "İPTAL (SÜRE DOLDU)")

        # Süresi dolan randevuda QR onay reddedilmeli (409)
        qr_ok, _, qr_code, _ = randevu_qr_onayla(self.db_path, rid, user_id=uid_1, now=t15)
        self.assertFalse(qr_ok)
        self.assertEqual(qr_code, 409)

        # Süresi dolan randevu slotu artık meşgul etmemeli
        ok_u2, _, c_u2, _ = randevu_olustur(
            self.db_path, uid_2, 10, "2026-12-26", "11:00", now=t15, allow_past=True
        )
        self.assertTrue(ok_u2)
        self.assertEqual(c_u2, 201)

    def test_qr_opens_15_minutes_before_appointment(self):
        uid = self._register_and_login("303")
        _, _, _, randevu = randevu_olustur(
            self.db_path, uid, 11, "2026-12-26", "11:00", now=datetime(2026, 12, 25, 10, 0)
        )
        for saat, dakika, beklenen in ((10, 44, 409), (10, 45, 200)):
            _, _, kod, _ = randevu_qr_onayla(
                self.db_path, randevu["id"], uid, now=datetime(2026, 12, 26, saat, dakika), erken_dakika=15
            )
            self.assertEqual(kod, beklenen)

    def test_concurrent_booking_same_slot_begin_immediate(self):
        uid_1 = self._register_and_login("401")
        uid_2 = self._register_and_login("402")
        tarih = self._date_str(3)
        barrier = threading.Barrier(2)
        results = []
        lock = threading.Lock()

        def worker(uid):
            barrier.wait()
            ok, msg, code, _ = randevu_olustur(self.db_path, uid, 12, tarih, "15:00")
            with lock:
                results.append((ok, code, msg))

        t1 = threading.Thread(target=worker, args=(uid_1,))
        t2 = threading.Thread(target=worker, args=(uid_2,))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        codes = sorted(item[1] for item in results)
        self.assertEqual(codes, [201, 409])
        self.assertEqual(sum(1 for ok, _, _ in results if ok), 1)

        conn = get_db(self.db_path)
        try:
            active_count = conn.execute(
                """
                SELECT COUNT(*) FROM appointments
                WHERE machine_id = 12 AND tarih = ? AND saat = '15:00'
                  AND durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')
                """,
                (tarih,),
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(active_count, 1)

    def test_concurrent_daily_quota_same_user(self):
        uid = self._register_and_login("403")
        tarih = self._date_str(4)
        barrier = threading.Barrier(3)
        results = []
        lock = threading.Lock()

        def worker(machine_id, saat):
            barrier.wait()
            ok, _, code, _ = randevu_olustur(self.db_path, uid, machine_id, tarih, saat)
            with lock:
                results.append((ok, code))

        threads = [
            threading.Thread(target=worker, args=(21, "09:00")),
            threading.Thread(target=worker, args=(22, "11:00")),
            threading.Thread(target=worker, args=(23, "13:00")),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sum(1 for ok, _ in results if ok), 2)
        self.assertEqual(sum(1 for ok, _ in results if not ok), 1)

    def test_qr_endpoints_auth_ownership_and_camera_contract(self):
        # Oturumsuz korumalı randevu ve QR uç noktaları -> 401
        self.assertEqual(self.client.get("/api/randevularim").status_code, 401)
        self.assertEqual(
            self.client.post("/randevu_al", json={"machine_id": 1, "tarih": self._date_str(0), "saat": "11:00"}).status_code,
            401,
        )
        self.assertEqual(self.client.get("/qr/1.png").status_code, 401)
        self.assertEqual(self.client.post("/qr_onayla", json={"randevu_id": 1}).status_code, 401)
        self.assertEqual(self.client.post("/kapi_qr_okut", json={"randevu_id": 1}).status_code, 401)

        c1 = self.app.test_client()
        c2 = self.app.test_client()
        self._register_and_login("501", client=c1)
        self._register_and_login("502", client=c2)

        tarih = self._date_str(1)
        create_resp = c1.post("/randevu_al", json={"machine_id": 30, "tarih": tarih, "saat": "13:00"})
        self.assertEqual(create_resp.status_code, 201)
        randevu = create_resp.get_json()["randevu"]
        rid = randevu["id"]

        # Yabancı kullanıcı QR PNG, iptal ve check-in yapamamalı (403)
        self.assertEqual(c2.get(f"/qr/{rid}.png").status_code, 403)
        self.assertEqual(
            c2.post(f"/randevu_iptal/{rid}", headers={"Accept": "application/json"}).status_code,
            403,
        )
        self.assertEqual(c2.post("/qr_onayla", json={"randevu_id": rid}).status_code, 403)
        self.assertEqual(c2.post("/kapi_qr_okut", json={"qr": randevu["qr_icerik"]}).status_code, 403)

        # Sahibi PNG QR alabilmeli ve /kapi_qr_okut ile onaylayabilmeli
        qr_img = c1.get(f"/qr/{rid}.png")
        self.assertEqual(qr_img.status_code, 200)
        self.assertEqual(qr_img.mimetype, "image/png")

        # Randevu günler sonra olduğu için QR onayı henüz kapalı olmalı
        self.app.config["QR_ERKEN_DAKIKA"] = 15
        self.assertEqual(c1.post("/kapi_qr_okut", json={"qr": randevu["qr_icerik"]}).status_code, 409)
        self.app.config["QR_ERKEN_DAKIKA"] = 60 * 24 * 30
        checkin = c1.post("/kapi_qr_okut", json={"qr": randevu["qr_icerik"]})
        self.assertEqual(checkin.status_code, 200)
        self.assertEqual(checkin.get_json()["randevu"]["durum"], "AKTİF (QR ONAYLI)")

        # Tekrar onay idempotent olmalı
        self.assertEqual(c1.post("/qr_onayla", json={"randevu_id": rid}).status_code, 200)

        # /api/randevularim kota özetini de dönmeli
        mine = c1.get(f"/api/randevularim?tarih={tarih}").get_json()
        self.assertEqual(len(mine["randevular"]), 1)
        self.assertEqual(mine["kota"]["gunluk_kullanilan"], 1)
        self.assertEqual(mine["kota"]["aylik_kullanilan"], 1)

        # /api/kamera_guncelle (API anahtarı yokken açık, 1..40 geçerli)
        cam_ok = self.client.post("/api/kamera_guncelle", json={"machine_id": 40, "durum": "ÇALIŞIYOR"})
        self.assertEqual(cam_ok.status_code, 200)
        self.assertEqual(cam_ok.get_json()["yeni_durum"], "ÇALIŞIYOR")
        self.assertEqual(
            self.client.get("/api/makineler/40").get_json()["makine"]["kamera_durumu"],
            "ÇALIŞIYOR",
        )
        self.assertEqual(
            self.client.post("/api/kamera_guncelle", json={"machine_id": 41, "durum": "ÇALIŞIYOR"}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/kamera_guncelle", json={"machine_id": 1, "durum": "ARIZALI"}).status_code,
            400,
        )

    def test_camera_api_key_when_configured(self):
        app_with_key = create_app(
            {
                "TESTING": True,
                "DB_NAME": self.db_path,
                "CAMERA_API_KEY": "gizli-anahtar",
            }
        )
        client = app_with_key.test_client()
        self.assertEqual(
            client.post("/api/kamera_guncelle", json={"machine_id": 1, "durum": "ÇALIŞIYOR"}).status_code,
            401,
        )
        self.assertEqual(
            client.post(
                "/api/kamera_guncelle",
                headers={"X-API-Key": "yanlis"},
                json={"machine_id": 1, "durum": "ÇALIŞIYOR"},
            ).status_code,
            401,
        )
        ok = client.post(
            "/api/kamera_guncelle",
            headers={"X-API-Key": "gizli-anahtar"},
            json={"machine_id": 1, "durum": "ÇALIŞIYOR"},
        )
        self.assertEqual(ok.status_code, 200)


if __name__ == "__main__":
    unittest.main()

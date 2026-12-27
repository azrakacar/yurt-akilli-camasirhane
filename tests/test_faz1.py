import os
import sqlite3
import tempfile
import unittest

from werkzeug.security import check_password_hash

from app import create_app
from db import get_db, init_db


class Faz1TestCase(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app(
            {
                "TESTING": True,
                "DB_NAME": self.db_path,
                "SECRET_KEY": "test-secret-key",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_schema_foreign_keys_and_cascade(self):
        conn = get_db(self.db_path)
        try:
            fk_status = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            self.assertEqual(fk_status, 1)

            # Geçersiz user_id ve machine_id ile randevu eklenememeli
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO appointments (user_id, machine_id, tarih, saat, olusturma_zamani)
                    VALUES (999, 1, '2026-12-25', '11:00', '2026-12-21 21:00:00')
                    """
                )

            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO users (ad_soyad, oda_no, sifre_hash, kayit_tarihi)
                    VALUES ('Test User', '101', 'hash', '2026-12-21 21:00:00')
                    """
                )
                uid = conn.execute("SELECT id FROM users WHERE oda_no = '101'").fetchone()[0]
                conn.execute(
                    """
                    INSERT INTO appointments (user_id, machine_id, tarih, saat, olusturma_zamani)
                    VALUES (?, 999, '2026-12-25', '11:00', '2026-12-21 21:00:00')
                    """,
                    (uid,),
                )

            # Geçersiz kamera durumu CHECK kısıtı ile reddedilmeli
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE machines SET kamera_durumu = 'ARIZALI' WHERE id = 1"
                )

            # ON DELETE CASCADE doğrulaması
            uid = conn.execute("SELECT id FROM users WHERE oda_no = '101'").fetchone()[0]
            conn.execute(
                """
                INSERT INTO appointments (user_id, machine_id, tarih, saat, olusturma_zamani)
                VALUES (?, 1, '2026-12-25', '11:00', '2026-12-21 21:00:00')
                """,
                (uid,),
            )
            conn.execute("DELETE FROM users WHERE id = ?", (uid,))
            remaining = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
            self.assertEqual(remaining, 0)
        finally:
            conn.close()

    def test_40_machines_idempotent_seed(self):
        init_db(self.db_path)
        init_db(self.db_path)

        resp = self.client.get("/api/makineler")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["makine_sayisi"], 40)
        self.assertEqual(len(data["makineler"]), 40)
        self.assertEqual(data["makineler"][0]["id"], 1)
        self.assertEqual(data["makineler"][0]["ad"], "Makine #1")
        self.assertEqual(data["makineler"][-1]["id"], 40)
        self.assertEqual(data["makineler"][-1]["ad"], "Makine #40")
        self.assertTrue(all(m["kamera_durumu"] == "BOŞ" for m in data["makineler"]))

        # Mevcut makine durumu tekrar seed çağrısında ezilmemeli
        conn = get_db(self.db_path)
        try:
            conn.execute("UPDATE machines SET kamera_durumu = 'ÇALIŞIYOR' WHERE id = 5")
        finally:
            conn.close()
        init_db(self.db_path)
        detay = self.client.get("/api/makineler/5").get_json()
        self.assertEqual(detay["makine"]["kamera_durumu"], "ÇALIŞIYOR")
        self.assertEqual(self.client.get("/api/makineler/41").status_code, 404)

    def test_register_validation_and_password_hashing(self):
        # Eksik alan ve kısa şifre reddedilmeli
        bad_resp = self.client.post(
            "/kayit",
            json={"ad_soyad": "Azra", "oda_no": "304", "sifre": "123"},
        )
        self.assertEqual(bad_resp.status_code, 400)

        # Geçerli kayıt
        ok_resp = self.client.post(
            "/kayit",
            json={"ad_soyad": "Azra Kaçar", "oda_no": "304", "sifre": "guclu123"},
        )
        self.assertEqual(ok_resp.status_code, 201)
        payload = ok_resp.get_json()
        self.assertTrue(payload["ok"])
        self.assertNotIn("sifre_hash", payload["kullanici"])

        # Mükerrer oda no -> 409
        dup_resp = self.client.post(
            "/kayit",
            json={"ad_soyad": "Başka Öğrenci", "oda_no": "304", "sifre": "5678"},
        )
        self.assertEqual(dup_resp.status_code, 409)

        # Veritabanında düz metin şifre tutulmamalı
        conn = get_db(self.db_path)
        try:
            row = conn.execute(
                "SELECT sifre_hash FROM users WHERE oda_no = '304'"
            ).fetchone()
            self.assertNotEqual(row["sifre_hash"], "guclu123")
            self.assertTrue(check_password_hash(row["sifre_hash"], "guclu123"))
        finally:
            conn.close()

    def test_login_logout_protected_endpoints_and_session_fixation(self):
        # Oturumsuz korumalı API -> 401
        self.assertEqual(self.client.get("/api/ben").status_code, 401)
        # Oturumsuz korumalı HTML sayfa -> redirect
        panel_unauth = self.client.get("/panel", headers={"Accept": "text/html"})
        self.assertEqual(panel_unauth.status_code, 302)

        self.client.post(
            "/kayit",
            json={"ad_soyad": "Azra Kaçar", "oda_no": "304", "sifre": "1234"},
        )

        # Yanlış şifre -> 401
        wrong = self.client.post(
            "/giris",
            json={"oda_no": "304", "sifre": "yanlis"},
        )
        self.assertEqual(wrong.status_code, 401)

        # Session fixation testi: girişten önce var olan anahtar temizlenmeli
        with self.client.session_transaction() as sess:
            sess["eski_anahtar"] = "tehlikeli_deger"

        login_resp = self.client.post(
            "/giris",
            json={"oda_no": "304", "sifre": "1234"},
        )
        self.assertEqual(login_resp.status_code, 200)

        with self.client.session_transaction() as sess:
            self.assertNotIn("eski_anahtar", sess)
            self.assertIn("user_id", sess)

        # Oturumlu korumalı API ve sayfa -> 200
        me = self.client.get("/api/ben")
        self.assertEqual(me.status_code, 200)
        me_data = me.get_json()
        self.assertEqual(me_data["kullanici"]["oda_no"], "304")
        self.assertNotIn("sifre_hash", me_data["kullanici"])

        panel_auth = self.client.get("/panel", headers={"Accept": "application/json"})
        self.assertEqual(panel_auth.status_code, 200)
        self.assertEqual(panel_auth.get_json()["makine_sayisi"], 40)

        # Çıkış sonrası korumalı API tekrar 401
        logout_resp = self.client.post("/cikis", headers={"Accept": "application/json"})
        self.assertEqual(logout_resp.status_code, 200)
        self.assertEqual(self.client.get("/api/ben").status_code, 401)

    def test_health_endpoint_and_index(self):
        health = self.client.get("/api/health").get_json()
        self.assertTrue(health["ok"])
        self.assertEqual(health["makine_sayisi"], 40)

        idx = self.client.get("/", headers={"Accept": "application/json"}).get_json()
        self.assertEqual(idx["makine_sayisi"], 40)
        self.assertFalse(idx["giris_yapildi"])

    def test_deleted_user_session_is_invalidated(self):
        self.client.post(
            "/kayit",
            json={"ad_soyad": "Silinecek Kullanıcı", "oda_no": "999", "sifre": "1234"},
        )
        self.client.post("/giris", json={"oda_no": "999", "sifre": "1234"})

        conn = get_db(self.db_path)
        try:
            conn.execute("DELETE FROM users WHERE oda_no = '999'")
        finally:
            conn.close()

        self.assertEqual(self.client.get("/api/ben").status_code, 401)


if __name__ == "__main__":
    unittest.main()

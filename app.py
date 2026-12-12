import os
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "bartin_ryp335_camasirhane_2026")
DB_NAME = "camasirhane.db"

ZAMAN_DILIMLERI = ["09:00", "11:00", "13:00", "15:00", "17:00", "19:00", "21:00"]


def get_db():
    conn = sqlite3.connect(DB_NAME, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """1. Hafta Hedefi: Veritabanı tabloları, FK ilişkileri ve indekslerin oluşturulması."""
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ad_soyad TEXT NOT NULL,
            oda_no TEXT UNIQUE NOT NULL,
            sifre_hash TEXT NOT NULL,
            kayit_tarihi TEXT NOT NULL
        );
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS machines (
            id INTEGER PRIMARY KEY,
            ad TEXT NOT NULL,
            kamera_durumu TEXT DEFAULT 'BOŞ'
        );
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            machine_id INTEGER NOT NULL,
            tarih TEXT NOT NULL,
            saat TEXT NOT NULL,
            durum TEXT DEFAULT 'BEKLİYOR',
            olusturma_zamani TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (machine_id) REFERENCES machines(id) ON DELETE CASCADE
        );
    """)

    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_active_slot
        ON appointments (machine_id, tarih, saat)
        WHERE durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)');
    """)

    for m_id in range(1, 4):
        cur.execute(
            "INSERT OR IGNORE INTO machines (id, ad, kamera_durumu) VALUES (?, ?, 'BOŞ')",
            (m_id, f"{m_id}. Çamaşır Makinesi")
        )

    conn.commit()
    conn.close()


@app.route("/")
def index():
    conn = get_db()
    makineler = conn.execute("SELECT * FROM machines ORDER BY id ASC").fetchall()
    kullanici = None
    if "user_id" in session:
        kullanici = conn.execute(
            "SELECT id, ad_soyad, oda_no FROM users WHERE id = ?",
            (session["user_id"],)
        ).fetchone()
    conn.close()

    # 2. üye templates/index.html dosyasını hazırlayana kadar hızlı test için geçici yanıt
    if not os.path.exists(os.path.join("templates", "index.html")):
        durum_ozeti = " | ".join([f"{m['ad']}: {m['kamera_durumu']}" for m in makineler])
        return f"<h3>Yurt Akıllı Çamaşırhane - 1. Hafta Backend Testi</h3><p>{durum_ozeti}</p>"

    return render_template("index.html", makineler=makineler, kullanici=kullanici, zaman_dilimleri=ZAMAN_DILIMLERI)


@app.route("/kayit", methods=["POST"])
def kayit():
    ad_soyad = request.form.get("ad_soyad", "").strip()
    oda_no = request.form.get("oda_no", "").strip()
    sifre = request.form.get("sifre", "").strip()

    if not ad_soyad or not oda_no or len(sifre) < 4:
        flash("Tüm alanları eksiksiz doldurun (Şifre en az 4 karakter).", "danger")
        return redirect(url_for("index"))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (ad_soyad, oda_no, sifre_hash, kayit_tarihi) VALUES (?, ?, ?, ?)",
            (ad_soyad, oda_no, generate_password_hash(sifre), datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        conn.commit()
        flash("Kayıt başarılı, giriş yapabilirsiniz.", "success")
    except sqlite3.IntegrityError:
        flash("Bu oda numarası zaten kayıtlı.", "danger")
    finally:
        conn.close()
    return redirect(url_for("index"))


@app.route("/giris", methods=["POST"])
def giris():
    oda_no = request.form.get("oda_no", "").strip()
    sifre = request.form.get("sifre", "").strip()

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE oda_no = ?", (oda_no,)).fetchone()
    conn.close()

    if user and check_password_hash(user["sifre_hash"], sifre):
        session["user_id"] = user["id"]
        flash(f"Hoş geldiniz, {user['ad_soyad']}.", "success")
    else:
        flash("Oda numarası veya şifre hatalı.", "danger")
    return redirect(url_for("index"))


@app.route("/cikis")
def cikis():
    session.clear()
    return redirect(url_for("index"))


@app.route("/api/kamera_guncelle", methods=["POST"])
def kamera_guncelle():
    """3. üyenin OpenCV testleri için 1. haftadan hazır API uç noktası."""
    veri = request.get_json(silent=True) or {}
    machine_id = veri.get("machine_id")
    durum = veri.get("durum")

    if machine_id not in [1, 2, 3] or durum not in ["BOŞ", "ÇALIŞIYOR"]:
        return jsonify({"ok": False, "hata": "Geçersiz veri"}), 400

    conn = get_db()
    conn.execute("UPDATE machines SET kamera_durumu = ? WHERE id = ?", (durum, machine_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "machine_id": machine_id, "yeni_durum": durum})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
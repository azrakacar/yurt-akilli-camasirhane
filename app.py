import io
import os
import sqlite3
from datetime import datetime, timedelta
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_file,
)
from werkzeug.security import generate_password_hash, check_password_hash

try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "bartin_ryp335_camasirhane_2026")
DB_NAME = "camasirhane.db"

ZAMAN_DILIMLERI = ["09:00", "11:00", "13:00", "15:00", "17:00", "19:00", "21:00"]
GECERLI_KOTA_DURUMLARI = ("BEKLİYOR", "AKTİF (QR ONAYLI)", "TAMAMLANDI")
AKTIF_DURUMLAR = ("BEKLİYOR", "AKTİF (QR ONAYLI)")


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


def suresi_dolan_randevulari_iptal_et(conn):
    """Oluşturulmasından 15 dakika geçen BEKLİYOR randevuları iptal eder."""
    sinir_zaman = (datetime.now() - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        UPDATE appointments
        SET durum = 'İPTAL (SÜRE DOLDU)'
        WHERE durum = 'BEKLİYOR' AND olusturma_zamani <= ?
        """,
        (sinir_zaman,)
    )


def kota_ve_cakisma_kontrol(conn, user_id, machine_id, tarih_str, saat_str):
    """Geçmiş tarih, slot çakışması ve aylık/günlük/2-gün-ara kotalarını denetler."""
    bugun = datetime.now().date()
    try:
        secili_tarih = datetime.strptime(tarih_str, "%Y-%m-%d").date()
    except ValueError:
        return False, "Geçersiz tarih formatı (YYYY-AA-GG olmalı)."

    if secili_tarih < bugun:
        return False, "Geçmiş bir tarihe randevu alamazsınız."

    if saat_str not in ZAMAN_DILIMLERI:
        return False, "Geçersiz saat dilimi seçildi."

    # 1. Makine ve saat çakışma kontrolü
    cakisma = conn.execute(
        """
        SELECT id FROM appointments
        WHERE machine_id = ? AND tarih = ? AND saat = ?
          AND durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')
        """,
        (machine_id, tarih_str, saat_str)
    ).fetchone()
    if cakisma:
        return False, "Seçilen makine ve saat dilimi dolu."

    # Kullanıcının geçerli randevularını çek
    placeholders = ",".join("?" for _ in GECERLI_KOTA_DURUMLARI)
    mevcut_randevular = conn.execute(
        f"""
        SELECT id, tarih, saat, durum FROM appointments
        WHERE user_id = ? AND durum IN ({placeholders})
        """,
        (user_id, *GECERLI_KOTA_DURUMLARI)
    ).fetchall()

    # 2. Aylık kota kontrolü (en fazla 4)
    aylik_sayi = sum(
        1 for r in mevcut_randevular
        if r["tarih"][:7] == tarih_str[:7]
    )
    if aylik_sayi >= 4:
        return False, "Aylık maksimum 4 randevu kotanız doldu."

    # 3. Günlük kota kontrolü (en fazla 2)
    gunluk_sayi = sum(
        1 for r in mevcut_randevular
        if r["tarih"] == tarih_str
    )
    if gunluk_sayi >= 2:
        return False, "Aynı gün için maksimum 2 randevu alabilirsiniz."

    # 4. Farklı günler arasında en az 2 gün ara kuralı
    for r in mevcut_randevular:
        if r["tarih"] != tarih_str:
            kayit_tarihi = datetime.strptime(r["tarih"], "%Y-%m-%d").date()
            gun_farki = abs((secili_tarih - kayit_tarihi).days)
            if gun_farki < 2:
                return False, "Farklı günlerdeki randevular arasında en az 2 gün ara olmalıdır."

    return True, "Uygun"


def gunluk_yogunluk_ve_dolu_saatler(conn, tarih_str):
    """Seçili tarihe göre dolu slotları ve saatlik yoğunluk özetini hesaplar."""
    kayitlar = conn.execute(
        """
        SELECT machine_id, saat
        FROM appointments
        WHERE tarih = ? AND durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')
        """,
        (tarih_str,)
    ).fetchall()

    dolu_slotlar = [{"machine_id": k["machine_id"], "saat": k["saat"]} for k in kayitlar]

    saat_sayilari = {saat: 0 for saat in ZAMAN_DILIMLERI}
    for k in kayitlar:
        if k["saat"] in saat_sayilari:
            saat_sayilari[k["saat"]] += 1

    if not kayitlar:
        ozet = f"{tarih_str} tarihi için tüm saat dilimleri müsait."
    else:
        en_yogun_saat = max(ZAMAN_DILIMLERI, key=lambda s: saat_sayilari[s])
        en_musait_saat = min(ZAMAN_DILIMLERI, key=lambda s: saat_sayilari[s])
        ozet = (
            f"{tarih_str} tarihinde en yoğun saat {en_yogun_saat} "
            f"({saat_sayilari[en_yogun_saat]}/3 makine), "
            f"en sakin saat {en_musait_saat} ({saat_sayilari[en_musait_saat]}/3 makine)."
        )

    return {
        "tarih": tarih_str,
        "dolu_slotlar": dolu_slotlar,
        "saat_sayilari": saat_sayilari,
        "yogunluk_ozeti": ozet,
    }


def randevu_qr_onayla_islemi(conn, randevu_id, user_id=None):
    """BEKLİYOR durumundaki randevuyu AKTİF (QR ONAYLI) yapar."""
    conn.execute("BEGIN IMMEDIATE;")
    suresi_dolan_randevulari_iptal_et(conn)

    if user_id is not None:
        randevu = conn.execute(
            "SELECT id, user_id, durum FROM appointments WHERE id = ? AND user_id = ?",
            (randevu_id, user_id)
        ).fetchone()
    else:
        randevu = conn.execute(
            "SELECT id, user_id, durum FROM appointments WHERE id = ?",
            (randevu_id,)
        ).fetchone()

    if not randevu:
        conn.rollback()
        return False, "Randevu bulunamadı."

    if randevu["durum"] == "AKTİF (QR ONAYLI)":
        conn.commit()
        return True, "Randevu zaten QR onaylı durumda."

    if randevu["durum"] != "BEKLİYOR":
        conn.rollback()
        return False, f"Randevu durumu '{randevu['durum']}' olduğu için QR check-in yapılamaz."

    conn.execute(
        "UPDATE appointments SET durum = 'AKTİF (QR ONAYLI)' WHERE id = ?",
        (randevu_id,)
    )
    conn.commit()
    return True, "QR check-in onaylandı. Randevunuz artık AKTİF (QR ONAYLI)."


@app.route("/")
def index():
    secili_tarih = request.args.get("tarih", datetime.now().strftime("%Y-%m-%d")).strip()
    try:
        datetime.strptime(secili_tarih, "%Y-%m-%d")
    except ValueError:
        secili_tarih = datetime.now().strftime("%Y-%m-%d")

    conn = get_db()
    suresi_dolan_randevulari_iptal_et(conn)
    conn.commit()

    makineler = conn.execute("SELECT * FROM machines ORDER BY id ASC").fetchall()
    yogunluk_verisi = gunluk_yogunluk_ve_dolu_saatler(conn, secili_tarih)

    kullanici = None
    randevularim = []
    if "user_id" in session:
        kullanici = conn.execute(
            "SELECT id, ad_soyad, oda_no FROM users WHERE id = ?",
            (session["user_id"],)
        ).fetchone()
        randevularim = conn.execute(
            """
            SELECT a.*, m.ad AS makine_adi
            FROM appointments a
            JOIN machines m ON a.machine_id = m.id
            WHERE a.user_id = ?
            ORDER BY a.id DESC
            """,
            (session["user_id"],)
        ).fetchall()

    conn.close()

    if not os.path.exists(os.path.join("templates", "index.html")):
        durum_ozeti = " | ".join([f"{m['ad']}: {m['kamera_durumu']}" for m in makineler])
        return (
            f"<h3>Yurt Akıllı Çamaşırhane - 2. Hafta Backend Testi</h3>"
            f"<p>{durum_ozeti}</p>"
            f"<p>{yogunluk_verisi['yogunluk_ozeti']}</p>"
        )

    return render_template(
        "index.html",
        makineler=makineler,
        kullanici=kullanici,
        zaman_dilimleri=ZAMAN_DILIMLERI,
        randevularim=randevularim,
        secili_tarih=secili_tarih,
        dolu_slotlar=yogunluk_verisi["dolu_slotlar"],
        saat_sayilari=yogunluk_verisi["saat_sayilari"],
        yogunluk_ozeti=yogunluk_verisi["yogunluk_ozeti"],
    )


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


@app.route("/randevu_al", methods=["POST"])
def randevu_al():
    if "user_id" not in session:
        flash("Randevu almak için önce giriş yapmalısınız.", "warning")
        return redirect(url_for("index"))

    user_id = session["user_id"]
    tarih_str = request.form.get("tarih", "").strip()
    saat_str = request.form.get("saat", "").strip()

    try:
        machine_id = int(request.form.get("machine_id", "0"))
    except ValueError:
        flash("Geçersiz makine seçimi.", "danger")
        return redirect(url_for("index"))

    if machine_id not in [1, 2, 3] or not tarih_str or not saat_str:
        flash("Lütfen makine, tarih ve saat dilimi seçin.", "danger")
        return redirect(url_for("index"))

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        suresi_dolan_randevulari_iptal_et(conn)

        uygun, mesaj = kota_ve_cakisma_kontrol(conn, user_id, machine_id, tarih_str, saat_str)
        if not uygun:
            conn.rollback()
            flash(mesaj, "danger")
            return redirect(url_for("index", tarih=tarih_str))

        olusturma_zamani = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO appointments (user_id, machine_id, tarih, saat, durum, olusturma_zamani)
            VALUES (?, ?, ?, ?, 'BEKLİYOR', ?)
            """,
            (user_id, machine_id, tarih_str, saat_str, olusturma_zamani)
        )
        conn.commit()
        flash("Randevunuz oluşturuldu. 15 dakika içinde QR check-in yapmalısınız.", "success")
    except sqlite3.IntegrityError:
        conn.rollback()
        flash("Bu makine ve saat dilimi az önce başka bir kullanıcı tarafından alındı.", "danger")
    except Exception as exc:
        conn.rollback()
        flash(f"Randevu oluşturulurken hata oluştu: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("index", tarih=tarih_str))


@app.route("/randevu_iptal/<int:randevu_id>", methods=["POST"])
@app.route("/randevu_iptal", methods=["POST"])
def randevu_iptal(randevu_id=None):
    if "user_id" not in session:
        flash("İşlem yapmak için giriş yapmalısınız.", "warning")
        return redirect(url_for("index"))

    if randevu_id is None:
        try:
            randevu_id = int(request.form.get("randevu_id", "0"))
        except ValueError:
            randevu_id = 0

    user_id = session["user_id"]
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        suresi_dolan_randevulari_iptal_et(conn)

        randevu = conn.execute(
            "SELECT id, user_id, durum FROM appointments WHERE id = ?",
            (randevu_id,)
        ).fetchone()

        if not randevu or randevu["user_id"] != user_id:
            conn.rollback()
            flash("İptal edilecek geçerli bir randevunuz bulunamadı.", "danger")
            return redirect(url_for("index"))

        if randevu["durum"] != "BEKLİYOR":
            conn.rollback()
            flash(f"'{randevu['durum']}' durumundaki randevu bu adımdan iptal edilemez.", "warning")
            return redirect(url_for("index"))

        conn.execute(
            "UPDATE appointments SET durum = 'İPTAL EDİLDİ' WHERE id = ? AND user_id = ?",
            (randevu_id, user_id)
        )
        conn.commit()
        flash("Randevunuz iptal edildi.", "info")
    except Exception as exc:
        conn.rollback()
        flash(f"İptal sırasında hata oluştu: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.route("/qr/<int:randevu_id>.png")
def randevu_qr_gorsel(randevu_id):
    if not QR_AVAILABLE:
        return jsonify({"ok": False, "hata": "qrcode/Pillow paketi kurulu değil"}), 500

    conn = get_db()
    suresi_dolan_randevulari_iptal_et(conn)
    conn.commit()
    randevu = conn.execute(
        "SELECT id, user_id, machine_id, tarih, saat, durum FROM appointments WHERE id = ?",
        (randevu_id,)
    ).fetchone()
    conn.close()

    if not randevu:
        return jsonify({"ok": False, "hata": "Randevu bulunamadı"}), 404

    if "user_id" in session and randevu["user_id"] != session["user_id"]:
        return jsonify({"ok": False, "hata": "Yetkisiz erişim"}), 403

    qr_icerik = (
        f"RANDEVU_ID:{randevu['id']}|USER:{randevu['user_id']}|"
        f"MAKINE:{randevu['machine_id']}|{randevu['tarih']} {randevu['saat']}"
    )
    img = qrcode.make(qr_icerik)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/qr_onayla", methods=["POST"])
def qr_onayla():
    if "user_id" not in session:
        flash("QR onayı için giriş yapmalısınız.", "warning")
        return redirect(url_for("index"))

    try:
        randevu_id = int(request.form.get("randevu_id", "0"))
    except ValueError:
        randevu_id = 0

    conn = get_db()
    try:
        ok, mesaj = randevu_qr_onayla_islemi(conn, randevu_id, user_id=session["user_id"])
        flash(mesaj, "success" if ok else "danger")
    except Exception as exc:
        conn.rollback()
        flash(f"QR onay sırasında hata oluştu: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.route("/kapi_qr_okut", methods=["GET", "POST"])
def kapi_qr_okut():
    """Kapı QR kodundan veya API'den gelen randevu check-in isteğini işler."""
    veri = request.get_json(silent=True) or {}
    randevu_raw = (
        request.args.get("randevu_id")
        or request.form.get("randevu_id")
        or veri.get("randevu_id")
    )
    user_id = session.get("user_id")

    # Bekleyen ilk randevuyu bulma desteği (parametre verilmezse ve kullanıcı girişliyse)
    conn = get_db()
    try:
        if randevu_raw:
            randevu_id = int(str(randevu_raw).replace("RANDEVU_ID:", "").split("|")[0].strip())
        elif user_id:
            aktif_bekleyen = conn.execute(
                """
                SELECT id FROM appointments
                WHERE user_id = ? AND durum = 'BEKLİYOR'
                ORDER BY id DESC LIMIT 1
                """,
                (user_id,)
            ).fetchone()
            randevu_id = aktif_bekleyen["id"] if aktif_bekleyen else 0
        else:
            randevu_id = 0

        if randevu_id <= 0:
            conn.close()
            if request.is_json:
                return jsonify({"ok": False, "mesaj": "Onaylanacak bekleyen randevu bulunamadı."}), 400
            flash("Onaylanacak bekleyen randevu bulunamadı.", "warning")
            return redirect(url_for("index"))

        ok, mesaj = randevu_qr_onayla_islemi(conn, randevu_id, user_id=user_id)
    except Exception as exc:
        conn.rollback()
        ok, mesaj = False, f"QR check-in hatası: {exc}"
    finally:
        conn.close()

    if request.is_json:
        return jsonify({"ok": ok, "mesaj": mesaj}), (200 if ok else 400)

    flash(mesaj, "success" if ok else "danger")
    return redirect(url_for("index"))


@app.route("/api/dolu_saatler")
def api_dolu_saatler():
    tarih_str = request.args.get("tarih", datetime.now().strftime("%Y-%m-%d")).strip()
    try:
        datetime.strptime(tarih_str, "%Y-%m-%d")
    except ValueError:
        return jsonify({"ok": False, "hata": "Geçersiz tarih formatı (YYYY-AA-GG)"}), 400

    conn = get_db()
    suresi_dolan_randevulari_iptal_et(conn)
    conn.commit()
    veri = gunluk_yogunluk_ve_dolu_saatler(conn, tarih_str)
    conn.close()

    return jsonify({"ok": True, **veri})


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
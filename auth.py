from functools import wraps
import time
import unicodedata

from flask import Blueprint, current_app, flash, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import MIN_PASSWORD_LENGTH, ODA_KISI_SINIRI, simdi
from db import get_db

auth_bp = Blueprint("auth", __name__)

DONUS_SURESI_SN = 600  # QR okuttuktan sonra bu süre içinde giriş yapan yönetici onaya döner


def donus_kaydet():
    """QR bağlantısını saklar; yönetici giriş yapınca aynı adrese dönülür."""
    session["donus"] = {"yol": request.path, "zaman": time.time()}


def donus_oku():
    """Süresi geçmemiş QR bağlantısını döndürür, yoksa None."""
    donus = session.get("donus")
    if donus and time.time() - donus["zaman"] < DONUS_SURESI_SN:
        return donus
    return None


def ad_anahtari(ad_soyad):
    """Adları büyük/küçük harf, Türkçe karakter ve boşluk farkı olmadan karşılaştırmak için sadeleştirir."""
    duz = unicodedata.normalize("NFKD", ad_soyad.replace("ı", "i"))
    duz = "".join(harf for harf in duz if not unicodedata.combining(harf))
    return " ".join(duz.casefold().split())


def odadaki_kullanicilar(conn, oda_no):
    return conn.execute(
        "SELECT id, ad_soyad, oda_no, sifre_hash, kayit_tarihi FROM users WHERE oda_no = ?",
        (oda_no,),
    ).fetchall()


def wants_json():
    """İsteğin JSON yanıt bekleyip beklemediğini belirler."""
    if request.is_json or request.path.startswith("/api/") or request.path.startswith("/qr/"):
        return True
    accept = request.accept_mimetypes
    return accept.accept_json and not accept.accept_html


def _extract_payload():
    """Form veya JSON gövdesinden veri okur."""
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form


def get_current_user(conn):
    """Session'daki kullanıcıyı veritabanından güvenli alanlarla döndürür."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = conn.execute(
        "SELECT id, ad_soyad, oda_no, kayit_tarihi FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        return None
    return dict(user)


def login_required(view):
    """Korumalı endpoint ve sayfalar için oturum doğrulama dekoratörü."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        conn = get_db(current_app.config["DB_NAME"])
        try:
            user = get_current_user(conn)
        finally:
            conn.close()

        if user is None:
            if wants_json():
                return jsonify({"ok": False, "hata": "Bu işlem için giriş yapmalısınız."}), 401
            flash("Bu sayfayı görüntülemek için önce giriş yapmalısınız.", "warning")
            return redirect(url_for("index"))

        return view(*args, **kwargs)

    return wrapped


@auth_bp.route("/kayit", methods=["POST"])
def kayit():
    veri = _extract_payload()
    ad_soyad = str(veri.get("ad_soyad", "")).strip()
    oda_no = str(veri.get("oda_no", "")).strip()
    sifre = str(veri.get("sifre", "")).strip()

    if not ad_soyad or not oda_no or len(sifre) < MIN_PASSWORD_LENGTH:
        mesaj = f"Tüm alanları eksiksiz doldurun (Şifre en az {MIN_PASSWORD_LENGTH} karakter)."
        if wants_json():
            return jsonify({"ok": False, "hata": mesaj}), 400
        flash(mesaj, "danger")
        return redirect(url_for("index"))

    kayit_tarihi = simdi().strftime("%Y-%m-%d %H:%M:%S")
    sifre_hash = generate_password_hash(sifre)

    conn = get_db(current_app.config["DB_NAME"])
    try:
        conn.execute("BEGIN IMMEDIATE;")
        odadakiler = odadaki_kullanicilar(conn, oda_no)
        mesaj = None
        if any(ad_anahtari(k["ad_soyad"]) == ad_anahtari(ad_soyad) for k in odadakiler):
            mesaj = "Bu odada bu adla bir hesap zaten var. Giriş yapmayı deneyin."
        elif len(odadakiler) >= ODA_KISI_SINIRI:
            mesaj = f"Bu odada {ODA_KISI_SINIRI} hesap var, yeni hesap açılamaz."
        if mesaj:
            conn.execute("ROLLBACK;")
            if wants_json():
                return jsonify({"ok": False, "hata": mesaj}), 409
            flash(mesaj, "danger")
            return redirect(url_for("index"))
        cur = conn.execute(
            """
            INSERT INTO users (ad_soyad, oda_no, sifre_hash, kayit_tarihi)
            VALUES (?, ?, ?, ?)
            """,
            (ad_soyad, oda_no, sifre_hash, kayit_tarihi),
        )
        yeni_id = cur.lastrowid
        conn.execute("COMMIT;")
    except Exception as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        mesaj = f"Kayıt sırasında hata oluştu: {exc}"
        if wants_json():
            return jsonify({"ok": False, "hata": mesaj}), 500
        flash(mesaj, "danger")
        return redirect(url_for("index"))
    finally:
        conn.close()

    if wants_json():
        return (
            jsonify(
                {
                    "ok": True,
                    "mesaj": "Kayıt başarılı, giriş yapabilirsiniz.",
                    "kullanici": {
                        "id": yeni_id,
                        "ad_soyad": ad_soyad,
                        "oda_no": oda_no,
                        "kayit_tarihi": kayit_tarihi,
                    },
                }
            ),
            201,
        )

    flash("Kayıt başarılı, giriş yapabilirsiniz.", "success")
    return redirect(url_for("index"))


@auth_bp.route("/giris", methods=["POST"])
def giris():
    veri = _extract_payload()
    ad_soyad = str(veri.get("ad_soyad", "")).strip()
    oda_no = str(veri.get("oda_no", "")).strip()
    sifre = str(veri.get("sifre", "")).strip()

    if not ad_soyad or not oda_no or not sifre:
        mesaj = "Ad soyad, oda numarası ve şifre zorunludur."
        if wants_json():
            return jsonify({"ok": False, "hata": mesaj}), 400
        flash(mesaj, "danger")
        return redirect(url_for("index"))

    conn = get_db(current_app.config["DB_NAME"])
    try:
        user = next(
            (k for k in odadaki_kullanicilar(conn, oda_no) if ad_anahtari(k["ad_soyad"]) == ad_anahtari(ad_soyad)),
            None,
        )
    finally:
        conn.close()

    if not user or not check_password_hash(user["sifre_hash"], sifre):
        mesaj = "Ad soyad, oda numarası veya şifre hatalı."
        if wants_json():
            return jsonify({"ok": False, "hata": mesaj}), 401
        flash(mesaj, "danger")
        return redirect(url_for("index"))

    # Session fixation riskini önlemek için önceki oturumu temizle
    session.clear()
    session["user_id"] = user["id"]

    kullanici_ozeti = {
        "id": user["id"],
        "ad_soyad": user["ad_soyad"],
        "oda_no": user["oda_no"],
        "kayit_tarihi": user["kayit_tarihi"],
    }

    if wants_json():
        return jsonify({"ok": True, "mesaj": f"Hoş geldiniz, {user['ad_soyad']}.", "kullanici": kullanici_ozeti})

    flash(f"Hoş geldiniz, {user['ad_soyad']}.", "success")
    return redirect(url_for("index"))


@auth_bp.route("/cikis", methods=["GET", "POST"])
def cikis():
    session.clear()
    if wants_json():
        return jsonify({"ok": True, "mesaj": "Çıkış yapıldı."})
    flash("Oturumunuz kapatıldı.", "info")
    return redirect(url_for("index"))


@auth_bp.route("/api/ben", methods=["GET"])
@login_required
def api_ben():
    conn = get_db(current_app.config["DB_NAME"])
    try:
        user = get_current_user(conn)
    finally:
        conn.close()
    return jsonify({"ok": True, "kullanici": user})


@auth_bp.route("/panel", methods=["GET"])
@login_required
def panel():
    conn = get_db(current_app.config["DB_NAME"])
    try:
        user = get_current_user(conn)
        makine_sayisi = conn.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
    finally:
        conn.close()

    if wants_json():
        return jsonify({"ok": True, "kullanici": user, "makine_sayisi": makine_sayisi})

    return (
        f"<h3>Öğrenci Paneli (Korumalı Sayfa - Faz 1)</h3>"
        f"<p>Kullanıcı: {user['ad_soyad']} (Oda: {user['oda_no']})</p>"
        f"<p>Sistemdeki makine sayısı: {makine_sayisi}</p>"
    )

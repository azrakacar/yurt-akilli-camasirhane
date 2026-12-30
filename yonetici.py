"""Yönetici girişi ve paneli: günün randevuları ve makine durumları."""

from functools import wraps
import hmac
import os

from flask import (
    Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for,
)

from itsdangerous import BadSignature, URLSafeSerializer

from auth import donus_kaydet, donus_oku, wants_json
from db import get_db
from services import parse_tarih, randevu_qr_onayla, suresi_dolan_randevulari_iptal_et

yonetici_bp = Blueprint("yonetici", __name__)


def yonetici_gerekli(view):
    """Yalnızca yönetici oturumuna izin verir."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("yonetici"):
            if wants_json():
                return jsonify({"ok": False, "hata": "Yönetici girişi gerekli."}), 401
            if request.endpoint == "yonetici.qr_oku":
                donus_kaydet("yonetici")
            flash("Bu sayfa için yönetici girişi yapmalısınız.", "warning")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped


@yonetici_bp.route("/yonetici/giris", methods=["POST"])
def giris():
    # Şifre koda yazılmaz. Ortam değişkeni tanımlı değilse yönetici girişi kapalıdır.
    beklenen = current_app.config.get("YONETICI_SIFRESI") or os.environ.get("YONETICI_SIFRESI")
    girilen = request.form.get("sifre", "")
    if not beklenen:
        flash("Yönetici girişi kapalı: YONETICI_SIFRESI tanımlanmamış.", "danger")
        return redirect(url_for("index"))
    if not hmac.compare_digest(girilen.encode(), beklenen.encode()):
        flash("Yönetici şifresi hatalı.", "danger")
        return redirect(url_for("index"))
    donus = donus_oku()
    session.clear()
    session["yonetici"] = True
    if donus and donus["ekran"] == "yonetici":
        return redirect(donus["yol"])
    return redirect(url_for("yonetici.panel"))


def _qr_imzalayici():
    return URLSafeSerializer(current_app.config["SECRET_KEY"], salt="randevu-qr")


def qr_baglantisi(randevu_id):
    """Öğrencinin QR kodunda yazan, imzalı ve tahmin edilemeyen bağlantı."""
    return url_for("yonetici.qr_oku", kod=_qr_imzalayici().dumps(randevu_id), _external=True)


def qr_sonucu(ok, mesaj, status_code, randevu_id=None):
    """QR okutulduktan sonra çıkan tam ekran onay veya uyarı sayfası."""
    randevu = None
    if randevu_id:
        conn = get_db(current_app.config["DB_NAME"])
        try:
            randevu = conn.execute(
                """
                SELECT a.user_id, a.tarih, a.saat, a.durum, m.ad AS makine_adi, u.ad_soyad, u.oda_no
                FROM appointments a
                JOIN machines m ON a.machine_id = m.id
                JOIN users u ON a.user_id = u.id
                WHERE a.id = ?
                """,
                (randevu_id,),
            ).fetchone()
        finally:
            conn.close()
        # Başkasının randevu bilgisi öğrenciye gösterilmez
        if randevu and not session.get("yonetici") and randevu["user_id"] != session.get("user_id"):
            randevu = None
    return render_template("qr_sonuc.html", ok=ok, mesaj=mesaj, randevu=randevu), status_code


@yonetici_bp.route("/yonetici/qr/<kod>", methods=["GET"])
@yonetici_gerekli
def qr_oku(kod):
    """Görevli, öğrencinin telefonundaki QR kodu okutunca randevuyu onaylar."""
    try:
        randevu_id = _qr_imzalayici().loads(kod)
    except BadSignature:
        return qr_sonucu(False, "Bu QR kod geçerli değil.", 400)

    db_path = current_app.config["DB_NAME"]
    conn = get_db(db_path)
    try:
        satir = conn.execute("SELECT user_id FROM appointments WHERE id = ?", (randevu_id,)).fetchone()
    finally:
        conn.close()
    if satir is None:
        return qr_sonucu(False, "Randevu bulunamadı.", 404)

    ok, mesaj, status_code, _ = randevu_qr_onayla(
        db_path, randevu_id, satir["user_id"], erken_dakika=current_app.config["QR_ERKEN_DAKIKA"]
    )
    return qr_sonucu(ok, mesaj, status_code, randevu_id)


@yonetici_bp.route("/yonetici", methods=["GET"])
@yonetici_gerekli
def panel():
    return render_template("yonetici.html")


@yonetici_bp.route("/api/yonetici/randevular", methods=["GET"])
@yonetici_gerekli
def randevular():
    tarih = request.args.get("tarih", "")
    try:
        parse_tarih(tarih)
    except ValueError:
        return jsonify({"ok": False, "hata": "Geçersiz tarih formatı (YYYY-AA-GG)."}), 400

    conn = get_db(current_app.config["DB_NAME"])
    try:
        suresi_dolan_randevulari_iptal_et(conn)
        kayitlar = conn.execute(
            """
            SELECT a.id, a.saat, a.durum, m.ad AS makine_adi, u.ad_soyad, u.oda_no
            FROM appointments a
            JOIN machines m ON a.machine_id = m.id
            JOIN users u ON a.user_id = u.id
            WHERE a.tarih = ?
            ORDER BY a.saat, a.machine_id
            """,
            (tarih,),
        ).fetchall()
    finally:
        conn.close()
    return jsonify({"ok": True, "tarih": tarih, "randevular": [dict(k) for k in kayitlar]})

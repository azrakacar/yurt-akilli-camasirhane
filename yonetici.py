"""Yönetici girişi ve paneli: günün randevuları ve makine durumları."""

from functools import wraps
import hmac
import os

from flask import (
    Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for,
)

from auth import wants_json
from db import get_db
from services import parse_tarih, suresi_dolan_randevulari_iptal_et

yonetici_bp = Blueprint("yonetici", __name__)


def yonetici_gerekli(view):
    """Yalnızca yönetici oturumuna izin verir."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("yonetici"):
            if wants_json():
                return jsonify({"ok": False, "hata": "Yönetici girişi gerekli."}), 401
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
    session.clear()
    session["yonetici"] = True
    return redirect(url_for("yonetici.panel"))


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

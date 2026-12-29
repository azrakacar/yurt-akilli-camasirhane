from datetime import datetime
import hmac
import io
import os

from flask import (
    Flask,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from auth import auth_bp, get_current_user, login_required, wants_json
import config
from db import get_db, init_db
from services import (
    gunluk_uygunluk_ve_yogunluk,
    kamera_durumu_guncelle,
    kullanici_kota_ozeti,
    parse_randevu_id,
    parse_tarih,
    qr_icerigi_olustur,
    randevu_iptal_et,
    randevu_olustur,
    randevu_qr_onayla,
    suresi_dolan_randevulari_iptal_et,
)
from yonetici import yonetici_bp

try:
    import qrcode

    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False


def _extract_payload():
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form


def _response_or_redirect(ok, mesaj, status_code, extra=None, redirect_kwargs=None, category=None):
    if wants_json():
        body = {"ok": ok}
        if ok:
            body["mesaj"] = mesaj
        else:
            body["hata"] = mesaj
        if extra:
            body.update(extra)
        return jsonify(body), status_code

    flash(mesaj, category or ("success" if ok else "danger"))
    return redirect(url_for("index", **(redirect_kwargs or {})))


def _expire_and_commit(conn):
    conn.execute("BEGIN IMMEDIATE;")
    try:
        suresi_dolan_randevulari_iptal_et(conn)
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise


def create_app(test_config=None):
    """Flask uygulama fabrikası (Faz 1 + Faz 2 Backend)."""
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        DB_NAME=config.DEFAULT_DB_PATH,
        MACHINE_COUNT=config.MACHINE_COUNT,
        SESSION_COOKIE_HTTPONLY=config.SESSION_COOKIE_HTTPONLY,
        SESSION_COOKIE_SAMESITE=config.SESSION_COOKIE_SAMESITE,
        ALLOW_PAST_BOOKING=config.ALLOW_PAST_BOOKING,
        CAMERA_API_KEY=config.CAMERA_API_KEY,
        QR_ERKEN_DAKIKA=config.QR_ERKEN_DAKIKA,
    )

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DB_NAME"], machine_count=app.config["MACHINE_COUNT"])
    app.register_blueprint(auth_bp)
    app.register_blueprint(yonetici_bp)

    @app.route("/")
    def index():
        secili_tarih = request.args.get("tarih", datetime.now().strftime("%Y-%m-%d")).strip()
        try:
            parse_tarih(secili_tarih)
        except ValueError:
            secili_tarih = datetime.now().strftime("%Y-%m-%d")

        conn = get_db(current_app.config["DB_NAME"])
        try:
            _expire_and_commit(conn)
            uygunluk = gunluk_uygunluk_ve_yogunluk(conn, secili_tarih)
            kullanici = get_current_user(conn)
            randevularim = []
            kota_ozeti = None
            if kullanici:
                randevularim = [
                    dict(row)
                    for row in conn.execute(
                        """
                        SELECT a.*, m.ad AS makine_adi
                        FROM appointments a
                        JOIN machines m ON a.machine_id = m.id
                        WHERE a.user_id = ?
                        ORDER BY a.id DESC
                        """,
                        (kullanici["id"],),
                    ).fetchall()
                ]
                kota_ozeti = kullanici_kota_ozeti(conn, kullanici["id"], secili_tarih)
        finally:
            conn.close()

        if wants_json():
            return jsonify(
                {
                    "ok": True,
                    "faz": 2,
                    "makine_sayisi": uygunluk["makine_sayisi"],
                    "giris_yapildi": kullanici is not None,
                    "kullanici": kullanici,
                    "kota": kota_ozeti,
                    "yogunluk_ozeti": uygunluk["yogunluk_ozeti"],
                }
            )

        template_path = os.path.join(app.root_path, "templates", "index.html")
        if os.path.exists(template_path):
            return render_template(
                "index.html",
                makineler=uygunluk["makineler"],
                kullanici=kullanici,
                zaman_dilimleri=uygunluk["zaman_dilimleri"],
                randevularim=randevularim,
                secili_tarih=secili_tarih,
                dolu_slotlar=uygunluk["dolu_slotlar"],
                saat_sayilari=uygunluk["saat_sayilari"],
                yogunluk_ozeti=uygunluk["yogunluk_ozeti"],
                kota_ozeti=kota_ozeti,
            )

        bos_sayisi = sum(1 for m in uygunluk["makineler"] if m["kamera_durumu"] == "BOŞ")
        return (
            "<h3>Yurt Akıllı Çamaşırhane - Faz 2 Backend</h3>"
            f"<p>Toplam Makine: {uygunluk['makine_sayisi']} | BOŞ: {bos_sayisi}</p>"
            f"<p>{uygunluk['yogunluk_ozeti']}</p>"
            f"<p>Oturum: {kullanici['ad_soyad'] if kullanici else 'Misafir'}</p>"
        )

    @app.route("/api/health", methods=["GET"])
    def api_health():
        conn = get_db(current_app.config["DB_NAME"])
        try:
            makine_sayisi = conn.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
        finally:
            conn.close()
        return jsonify(
            {
                "ok": True,
                "faz": 2,
                "makine_sayisi": makine_sayisi,
                "allow_past_booking": bool(current_app.config["ALLOW_PAST_BOOKING"]),
            }
        )

    @app.route("/api/makineler", methods=["GET"])
    def api_makineler():
        conn = get_db(current_app.config["DB_NAME"])
        try:
            makineler = [
                dict(row)
                for row in conn.execute(
                    "SELECT id, ad, kamera_durumu FROM machines ORDER BY id ASC"
                ).fetchall()
            ]
        finally:
            conn.close()
        return jsonify({"ok": True, "makine_sayisi": len(makineler), "makineler": makineler})

    @app.route("/api/makineler/<int:machine_id>", methods=["GET"])
    def api_makine_detay(machine_id):
        conn = get_db(current_app.config["DB_NAME"])
        try:
            makine = conn.execute(
                "SELECT id, ad, kamera_durumu FROM machines WHERE id = ?",
                (machine_id,),
            ).fetchone()
        finally:
            conn.close()

        if makine is None:
            return jsonify({"ok": False, "hata": "Makine bulunamadı."}), 404
        return jsonify({"ok": True, "makine": dict(makine)})

    @app.route("/api/dolu_saatler", methods=["GET"])
    def api_dolu_saatler():
        tarih_str = request.args.get("tarih", datetime.now().strftime("%Y-%m-%d")).strip()
        saat_str = request.args.get("saat", "").strip() or None

        try:
            parse_tarih(tarih_str)
        except ValueError:
            return jsonify({"ok": False, "hata": "Geçersiz tarih formatı (YYYY-AA-GG)."}), 400

        conn = get_db(current_app.config["DB_NAME"])
        try:
            _expire_and_commit(conn)
            veri = gunluk_uygunluk_ve_yogunluk(conn, tarih_str, saat_str=saat_str)
        except ValueError as exc:
            return jsonify({"ok": False, "hata": str(exc)}), 400
        finally:
            conn.close()

        return jsonify({"ok": True, **veri})

    @app.route("/api/randevularim", methods=["GET"])
    @login_required
    def api_randevularim():
        user_id = session["user_id"]
        tarih_str = request.args.get("tarih", "").strip() or None
        if tarih_str:
            try:
                parse_tarih(tarih_str)
            except ValueError:
                return jsonify({"ok": False, "hata": "Geçersiz tarih formatı (YYYY-AA-GG)."}), 400

        conn = get_db(current_app.config["DB_NAME"])
        try:
            _expire_and_commit(conn)
            randevular = [
                {
                    **dict(row),
                    "qr_icerik": qr_icerigi_olustur(row),
                }
                for row in conn.execute(
                    """
                    SELECT a.id, a.user_id, a.machine_id, m.ad AS makine_adi,
                           a.tarih, a.saat, a.durum, a.olusturma_zamani
                    FROM appointments a
                    JOIN machines m ON a.machine_id = m.id
                    WHERE a.user_id = ?
                    ORDER BY a.id DESC
                    """,
                    (user_id,),
                ).fetchall()
            ]
            kota = kullanici_kota_ozeti(conn, user_id, tarih_str=tarih_str)
        finally:
            conn.close()

        return jsonify({"ok": True, "randevular": randevular, "kota": kota})

    @app.route("/randevu_al", methods=["POST"])
    @login_required
    def randevu_al():
        veri = _extract_payload()
        tarih_str = str(veri.get("tarih", "")).strip()
        saat_str = str(veri.get("saat", "")).strip()

        raw_machine = veri.get("machine_id", "")
        try:
            machine_id = int(raw_machine)
        except (TypeError, ValueError):
            return _response_or_redirect(False, "Geçersiz makine seçimi.", 400)

        if not tarih_str or not saat_str:
            return _response_or_redirect(False, "Lütfen makine, tarih ve saat dilimi seçin.", 400)

        ok, mesaj, status_code, randevu = randevu_olustur(
            db_path=current_app.config["DB_NAME"],
            user_id=session["user_id"],
            machine_id=machine_id,
            tarih_str=tarih_str,
            saat_str=saat_str,
            allow_past=current_app.config["ALLOW_PAST_BOOKING"],
        )
        extra = {"randevu": randevu} if randevu else None
        return _response_or_redirect(
            ok,
            mesaj,
            status_code,
            extra=extra,
            redirect_kwargs={"tarih": tarih_str},
        )

    @app.route("/randevu_iptal/<int:randevu_id>", methods=["POST"])
    @app.route("/randevu_iptal", methods=["POST"])
    @login_required
    def randevu_iptal(randevu_id=None):
        if randevu_id is None:
            veri = _extract_payload()
            randevu_id = parse_randevu_id(veri.get("randevu_id"))

        if randevu_id <= 0:
            return _response_or_redirect(False, "Geçersiz randevu kimliği.", 400)

        ok, mesaj, status_code = randevu_iptal_et(
            db_path=current_app.config["DB_NAME"],
            randevu_id=randevu_id,
            user_id=session["user_id"],
        )
        return _response_or_redirect(ok, mesaj, status_code, category="info" if ok else "danger")

    @app.route("/qr/<int:randevu_id>.png", methods=["GET"])
    @login_required
    def randevu_qr_gorsel(randevu_id):
        if not QR_AVAILABLE:
            return jsonify({"ok": False, "hata": "qrcode/Pillow paketi kurulu değil."}), 500

        conn = get_db(current_app.config["DB_NAME"])
        try:
            _expire_and_commit(conn)
            randevu = conn.execute(
                "SELECT id, user_id, machine_id, tarih, saat, durum FROM appointments WHERE id = ?",
                (randevu_id,),
            ).fetchone()
        finally:
            conn.close()

        if not randevu:
            return jsonify({"ok": False, "hata": "Randevu bulunamadı."}), 404

        if randevu["user_id"] != session["user_id"]:
            return jsonify({"ok": False, "hata": "Yetkisiz erişim."}), 403

        img = qrcode.make(qr_icerigi_olustur(randevu))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return send_file(buf, mimetype="image/png")

    @app.route("/qr_onayla", methods=["POST"])
    @login_required
    def qr_onayla():
        veri = _extract_payload()
        randevu_id = parse_randevu_id(veri.get("randevu_id"))
        if randevu_id <= 0:
            return _response_or_redirect(False, "Geçersiz randevu kimliği.", 400)

        ok, mesaj, status_code, randevu = randevu_qr_onayla(
            db_path=current_app.config["DB_NAME"],
            randevu_id=randevu_id,
            user_id=session["user_id"],
            erken_dakika=current_app.config["QR_ERKEN_DAKIKA"],
        )
        extra = {"randevu": randevu} if randevu else None
        return _response_or_redirect(ok, mesaj, status_code, extra=extra)

    @app.route("/kapi_qr_okut", methods=["GET", "POST"])
    @login_required
    def kapi_qr_okut():
        veri = _extract_payload() if request.method == "POST" else {}
        randevu_raw = (
            request.args.get("randevu_id")
            or request.args.get("qr")
            or veri.get("randevu_id")
            or veri.get("qr")
        )
        user_id = session["user_id"]

        if randevu_raw:
            randevu_id = parse_randevu_id(randevu_raw)
        else:
            conn = get_db(current_app.config["DB_NAME"])
            try:
                _expire_and_commit(conn)
                aktif_bekleyen = conn.execute(
                    """
                    SELECT id FROM appointments
                    WHERE user_id = ? AND durum = 'BEKLİYOR'
                    ORDER BY tarih, saat, id LIMIT 1
                    """,
                    (user_id,),
                ).fetchone()
            finally:
                conn.close()
            randevu_id = aktif_bekleyen["id"] if aktif_bekleyen else 0

        if randevu_id <= 0:
            return _response_or_redirect(
                False,
                "Onaylanacak bekleyen randevu bulunamadı.",
                404,
                category="warning",
            )

        ok, mesaj, status_code, randevu = randevu_qr_onayla(
            db_path=current_app.config["DB_NAME"],
            randevu_id=randevu_id,
            user_id=user_id,
            erken_dakika=current_app.config["QR_ERKEN_DAKIKA"],
        )
        extra = {"randevu": randevu} if randevu else None
        return _response_or_redirect(ok, mesaj, status_code, extra=extra)

    @app.route("/api/kamera_guncelle", methods=["POST"])
    def kamera_guncelle():
        beklenen_anahtar = current_app.config.get("CAMERA_API_KEY")
        if beklenen_anahtar:
            gelen_anahtar = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(gelen_anahtar, beklenen_anahtar):
                return jsonify({"ok": False, "hata": "Geçersiz veya eksik X-API-Key."}), 401

        veri = request.get_json(silent=True) or {}
        machine_id = veri.get("machine_id")
        durum = veri.get("durum")

        ok, mesaj, status_code, sonuc = kamera_durumu_guncelle(
            db_path=current_app.config["DB_NAME"],
            machine_id=machine_id,
            durum=durum,
        )
        if not ok:
            return jsonify({"ok": False, "hata": mesaj}), status_code
        return jsonify({"ok": True, **sonuc}), status_code

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

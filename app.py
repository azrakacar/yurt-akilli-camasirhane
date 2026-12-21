import os

from flask import Flask, current_app, jsonify, render_template

from auth import auth_bp, get_current_user, wants_json
import config
from db import get_db, init_db


def create_app(test_config=None):
    """Flask uygulama fabrikası (Faz 1: hesap, session ve 40 makine temeli)."""
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        DB_NAME=config.DEFAULT_DB_PATH,
        MACHINE_COUNT=config.MACHINE_COUNT,
        SESSION_COOKIE_HTTPONLY=config.SESSION_COOKIE_HTTPONLY,
        SESSION_COOKIE_SAMESITE=config.SESSION_COOKIE_SAMESITE,
        ALLOW_PAST_BOOKING=config.ALLOW_PAST_BOOKING,
    )

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DB_NAME"], machine_count=app.config["MACHINE_COUNT"])
    app.register_blueprint(auth_bp)

    @app.route("/")
    def index():
        conn = get_db(current_app.config["DB_NAME"])
        try:
            makineler = [
                dict(row)
                for row in conn.execute(
                    "SELECT id, ad, kamera_durumu FROM machines ORDER BY id ASC"
                ).fetchall()
            ]
            kullanici = get_current_user(conn)
        finally:
            conn.close()

        if wants_json():
            return jsonify(
                {
                    "ok": True,
                    "faz": 1,
                    "makine_sayisi": len(makineler),
                    "giris_yapildi": kullanici is not None,
                    "kullanici": kullanici,
                }
            )

        template_path = os.path.join(app.root_path, "templates", "index.html")
        if os.path.exists(template_path):
            return render_template("index.html", makineler=makineler, kullanici=kullanici)

        bos_sayisi = sum(1 for m in makineler if m["kamera_durumu"] == "BOŞ")
        return (
            "<h3>Yurt Akıllı Çamaşırhane - Faz 1 Backend</h3>"
            f"<p>Toplam Makine: {len(makineler)} | BOŞ: {bos_sayisi}</p>"
            f"<p>Oturum: {kullanici['ad_soyad'] if kullanici else 'Misafir'}</p>"
        )

    @app.route("/api/health", methods=["GET"])
    def api_health():
        conn = get_db(current_app.config["DB_NAME"])
        try:
            makine_sayisi = conn.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
        finally:
            conn.close()
        return jsonify({"ok": True, "faz": 1, "makine_sayisi": makine_sayisi})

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

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

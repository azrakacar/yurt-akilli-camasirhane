import sqlite3

from config import (
    DEFAULT_DB_PATH,
    DEFAULT_MACHINE_STATUS,
    MACHINE_COUNT,
    MACHINE_NAME_PREFIX,
)


USERS_TABLOSU = """
    CREATE TABLE IF NOT EXISTS {ad} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ad_soyad TEXT NOT NULL,
        oda_no TEXT NOT NULL,
        sifre_hash TEXT NOT NULL,
        kayit_tarihi TEXT NOT NULL
    );
"""


def get_db(db_path=None):
    """PRAGMA foreign_keys = ON ve açık transaction kontrollü SQLite bağlantısı döndürür."""
    target_path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(target_path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


def seed_machines(conn, machine_count=MACHINE_COUNT):
    """1..machine_count makinelerini BOŞ durumunda idempotent olarak oluşturur."""
    rows = [
        (machine_id, f"{MACHINE_NAME_PREFIX}{machine_id}", DEFAULT_MACHINE_STATUS)
        for machine_id in range(1, machine_count + 1)
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO machines (id, ad, kamera_durumu)
        VALUES (?, ?, ?);
        """,
        rows,
    )


def _oda_kisitini_kaldir(conn):
    """Eski veritabanındaki "her odadan bir hesap" kısıtını kayıtları koruyarak kaldırır.

    SQLite sütun kısıtını silemediği için tablo yeniden oluşturulur. Randevuların
    silinmemesi için foreign_keys kapalıyken çağrılmalıdır.
    """
    tablo = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone()
    if tablo is None or "UNIQUE" not in tablo["sql"].upper():
        return
    conn.execute(USERS_TABLOSU.format(ad="users_yeni"))
    conn.execute(
        """
        INSERT INTO users_yeni (id, ad_soyad, oda_no, sifre_hash, kayit_tarihi)
        SELECT id, ad_soyad, oda_no, sifre_hash, kayit_tarihi FROM users;
        """
    )
    conn.execute("DROP TABLE users;")
    conn.execute("ALTER TABLE users_yeni RENAME TO users;")
    if conn.execute("PRAGMA foreign_key_check;").fetchone():
        raise RuntimeError("Kullanıcı tablosu dönüştürülemedi: randevu bağlantıları bozuldu.")


def init_db(db_path=None, machine_count=MACHINE_COUNT):
    """Tabloları, FK kısıtlarını, kısmi benzersiz indeksi ve 40 makineyi idempotent kurar."""
    conn = get_db(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = OFF;")  # Yalnızca bu kurulum bağlantısı için
        conn.execute("BEGIN IMMEDIATE;")
        _oda_kisitini_kaldir(conn)
        conn.execute(USERS_TABLOSU.format(ad="users"))
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_oda ON users (oda_no);")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS machines (
                id INTEGER PRIMARY KEY,
                ad TEXT NOT NULL,
                kamera_durumu TEXT NOT NULL DEFAULT 'BOŞ'
                    CHECK (kamera_durumu IN ('BOŞ', 'ÇALIŞIYOR'))
            );
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                machine_id INTEGER NOT NULL,
                tarih TEXT NOT NULL,
                saat TEXT NOT NULL,
                durum TEXT NOT NULL DEFAULT 'BEKLİYOR'
                    CHECK (durum IN (
                        'BEKLİYOR',
                        'AKTİF (QR ONAYLI)',
                        'TAMAMLANDI',
                        'İPTAL EDİLDİ',
                        'İPTAL (SÜRE DOLDU)'
                    )),
                olusturma_zamani TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (machine_id) REFERENCES machines(id) ON DELETE CASCADE
            );
            """
        )

        # Kameranın başlattığı geri sayım (eski veritabanlarına sonradan eklenir)
        sutunlar = {s["name"] for s in conn.execute("PRAGMA table_info(appointments);")}
        for sutun in ("yikama_baslangic", "yikama_bitis", "yikama_durma"):
            if sutun not in sutunlar:
                conn.execute(f"ALTER TABLE appointments ADD COLUMN {sutun} TEXT;")

        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_slot
            ON appointments (machine_id, tarih, saat)
            WHERE durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)');
            """
        )

        seed_machines(conn, machine_count=machine_count)
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    conn = get_db()
    try:
        count = conn.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
    finally:
        conn.close()
    print(f"Veritabanı hazır: {DEFAULT_DB_PATH} | Makine sayısı: {count}")

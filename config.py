import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Uygulama ve veritabanı ayarları
DEFAULT_DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "camasirhane.db"))
SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "dev-ryp335-change-me-in-production")

# Session güvenlik ayarları
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# 40 makine yapılandırması (id: 1..40, isim: Makine #1 .. Makine #40)
MACHINE_COUNT = 40
MACHINE_NAME_PREFIX = "Makine #"
DEFAULT_MACHINE_STATUS = "BOŞ"
VALID_MACHINE_STATUSES = ("BOŞ", "ÇALIŞIYOR")

# Randevu zaman dilimleri ve kota/zaman kuralları (Faz 2'de doğrudan kullanılacak)
ZAMAN_DILIMLERI = ("09:00", "11:00", "13:00", "15:00", "17:00", "19:00", "21:00")
MIN_PASSWORD_LENGTH = 4

# Geçmiş tarih ve aynı gün geçmiş saat engeli (tek noktadan yönetim)
ALLOW_PAST_BOOKING = os.environ.get("ALLOW_PAST_BOOKING", "false").strip().lower() in (
    "1",
    "true",
    "yes",
)

DAILY_LIMIT = 2
MONTHLY_LIMIT = 4
MIN_DAYS_BETWEEN_DATES = 2
CHECKIN_TIMEOUT_MINUTES = 15
# QR onayı randevu saatinden kaç dakika önce açılır (sunumda ortam değişkeniyle artırılabilir)
QR_ERKEN_DAKIKA = int(os.environ.get("QR_ERKEN_DAKIKA", "15"))

VALID_APPOINTMENT_STATUSES = (
    "BEKLİYOR",
    "AKTİF (QR ONAYLI)",
    "TAMAMLANDI",
    "İPTAL EDİLDİ",
    "İPTAL (SÜRE DOLDU)",
)
ACTIVE_APPOINTMENT_STATUSES = ("BEKLİYOR", "AKTİF (QR ONAYLI)")
QUOTA_COUNTED_STATUSES = ("BEKLİYOR", "AKTİF (QR ONAYLI)", "TAMAMLANDI")

# Opsiyonel kamera API anahtarı (Faz 2'de tanımlıysa X-API-Key doğrulanır)
CAMERA_API_KEY = os.environ.get("CAMERA_API_KEY")

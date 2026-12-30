# Proje Faz Takibi (`FAZLAR.md`)

**Aktif Backend Dalı:** `feature/backend-db` (1. Üye: Azra Kaçar)  
**Not:** Rapor/mockup/ER görselleri (`RYP335_Gonulluluk_Calismalari_Proje_Raporu-v10.docx`, Şekil 2–4) 4. haftada topluca güncellenecektir.

---

## Ortak Kararlar (Şimdilik Geçerli Varsayımlar)

- **Makine sayısı:** Kodda `config.MACHINE_COUNT = 40` (`Makine #1` – `Makine #40`) sabit kalacak; ekip kararıyla değişene kadar değiştirilmeyecek.
- **15 dakika kuralı:** Mevcut `BEGIN IMMEDIATE` / `15 dk` timeout mantığı korunuyor. Yapılandırılabilir tek yer: `config.py` (`CHECKIN_TIMEOUT_MINUTES = 15`) ve uygulama fonksiyonu `services.py` (`suresi_dolan_randevulari_iptal_et`).
- **Oda başına 5 hesap:** Aynı oda numarasıyla en fazla 5 kişi kayıt olabilir (`config.ODA_KISI_SINIRI`), altıncı kayıtta `409` döner. Girişte ad soyad, oda numarası ve şifre istenir. `users.oda_no` üzerindeki `UNIQUE` kısıtı ekip kararıyla kaldırıldı (30.12.2026); `init_db` eski veritabanını kayıtları koruyarak dönüştürür.
- **QR onayı:** Randevuyu yalnızca yönetici, öğrencinin ekranındaki kişisel QR kodu okutarak onaylar. İlk tasarımdaki kapı QR'ı (`/kapi_qr_okut`) ve `/qr_onayla` ekip kararıyla kaldırıldı (30.12.2026). Yönetici giriş yapmamışsa giriş ekranı açılır, 10 dakika içinde girerse onay kendiliğinden tamamlanır.

---

## Faz 1 — Hesap, Oturum ve 40 Makine Temeli (Azra — `feature/backend-db`)

- [x] `PRAGMA foreign_keys = ON`, `busy_timeout = 10000`, `isolation_level = None` ile `db.py` kurulumu.
- [x] `users`, `machines`, `appointments` tabloları, `CHECK` kısıtları ve `idx_active_slot` kısmi benzersiz indeksi.
- [x] 40 makinenin (`Makine #1` – `Makine #40`, `BOŞ`) idempotent seed edilmesi.
- [x] Gerçek kullanıcı hesapları (`/kayit`, `/giris`, `/cikis`), `werkzeug.security` parola hashleme ve `session.clear()` session fixation koruması.
- [x] `@login_required` ile korumalı endpoint ve sayfa kontrolü (`/api/ben`, `/panel`).
- [x] `docs/faz-1-hesap-ve-40-makine-temeli.md` ve `tests/test_faz1.py` (6/6 test geçti).

## Faz 2 — Randevu, Uygunluk, Kota, 15 Dk Kuralı ve API Kontratları (Azra — `feature/backend-db`)

- [x] `Faz 2.1` — Dal ve çalışma alanı doğrulaması (`feature/backend-db`).
- [x] `Faz 2.2` — Birim test keşfi (`unittest discover -s tests -v`: 14/14 OK).
- [x] `Faz 2.3` — Auth sözleşmesi (`/kayit`, `/giris`: `ad_soyad`, `oda_no`, `sifre`).
- [x] `Faz 2.4` — Randevu, iptal, QR ve kamera sözleşmesi (`machine_id`, `randevu_id`).
- [x] `Faz 2.5` — `/api/kamera_guncelle` opsiyonel `X-API-Key` kontrolü (`hmac.compare_digest`).
- [x] `Faz 2.6` — Kural/sınır teyidi (`BEGIN IMMEDIATE`, aylık 4 / günlük 2 / 2 gün ara, 15 dk iptal, `ALLOW_PAST_BOOKING=False`).
- [x] `Faz 2.7` — `docs/faz-2-randevu-kota-ve-15dk-kural.md` kodla senkronize edildi.
- [x] `Faz 2.8` — `FAZLAR.md` güncellendi (Faz 1–2 `[x]`, ortak karar notları eklendi).
- [x] `Faz 2.9` — Commit & push (`feature/backend-db`, `b0918d6`).
- [x] `Faz 2.10` — Rabia (Frontend) ve Edanur (OpenCV/QR) için devir özeti teslimi.

## Faz 3, 4 ve 5

Güncel durum: [Faz 3](docs/faz-3-frontend-arayuz.md) · [Faz 4](docs/faz-4-opencv-ve-kapi-qr.md) · [Faz 5](docs/faz-5-entegrasyon-ve-final-rapor.md). Tüm fazların özeti [README](README.md#to-do-list) içindedir.

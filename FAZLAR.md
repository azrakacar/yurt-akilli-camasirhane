# Proje Faz Takibi (`FAZLAR.md`)

**Aktif Backend Dalı:** `feature/backend-db` (1. Üye: Azra Kaçar)  
**Not:** Rapor/mockup/ER görselleri (`RYP335_Gonulluluk_Calismalari_Proje_Raporu-v10.docx`, Şekil 2–4) 4. haftada topluca güncellenecektir.

---

## Ortak Kararlar (Şimdilik Geçerli Varsayımlar)

- **Makine sayısı:** Kodda `config.MACHINE_COUNT = 40` (`Makine #1` – `Makine #40`) sabit kalacak; ekip kararıyla değişene kadar değiştirilmeyecek.
- **15 dakika kuralı:** Mevcut `BEGIN IMMEDIATE` / `15 dk` timeout mantığı korunuyor. Yapılandırılabilir tek yer: `config.py` (`CHECKIN_TIMEOUT_MINUTES = 15`) ve uygulama fonksiyonu `services.py` (`suresi_dolan_randevulari_iptal_et`).
- **Oda numarası (`UNIQUE`):** `users.oda_no` üzerindeki `UNIQUE NOT NULL` kısıtı korunuyor (mükerrer kayıtta `409`). Aynı odadan birden fazla öğrencinin kayıt olabilmesi gerekirse ekip kararıyla oda arkadaşı politikası (ek ayırt edici alan veya bileşik anahtar) ayrıca tanımlanacaktır.
- **Kapı QR'ı (`/kapi_qr_okut`):** `@login_required` davranışı korunuyor. Oturumsuz JSON/API isteği `401`, tarayıcı/HTML isteği `flash` + `/` (giriş ekranı) `302` yönlendirme döndürür. QR taraması sonrası öğrencinin önce giriş yapıp ardından check-in akışına dönmesi beklenir.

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

## Faz 3 — Frontend ve Arayüz (Rabia — `feature/frontend-ui`)

- [ ] HTML5 + Bootstrap 5 ekranları ve backend endpoint entegrasyonu (bu dal kapsamı dışında).

## Faz 4 — OpenCV, Kapı QR ve Final Dokümantasyon (Edanur / Ekip)

- [ ] OpenCV kamera algılama betiği ve `/api/kamera_guncelle` entegrasyonu (bu dal kapsamı dışında).
- [ ] Kapı QR üretim betiği (`kapi_qr_uret.py`) ve rapor/mockup/ER görsellerinin güncellenmesi (4. hafta).

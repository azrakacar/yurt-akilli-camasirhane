# Faz 2 — Randevu, Gün/Saat Uygunluğu, Kota ve 15 Dakika Kuralı

**Dal:** `feature/backend-db`  
**Sorumlu:** 1. Üye — Azra Kaçar (Backend & Veritabanı)  
**Kapsam:** 2. Hafta (40 makine için tarih/saat bazlı uygunluk, `user_id` bazlı kota ve 2 gün ara kuralı, `ALLOW_PAST_BOOKING`, 15 dk otomatik iptal, `BEGIN IMMEDIATE` atomik işlem kilidi, korumalı QR check-in ve `/api/kamera_guncelle` kontratları)

---

## Faz 2 To-Do Listesi

> **Takip Kuralı:** Bir görev tamamlandığında bu dosyadaki ilgili satır `[x]` yapılır ve kısa kanıt notuyla commit'lenir.

- [x] `config.py` merkezi sabitleri: `MACHINE_COUNT = 40`, `ZAMAN_DILIMLERI`, `ALLOW_PAST_BOOKING = False`, `DAILY_LIMIT = 2`, `MONTHLY_LIMIT = 4`, `MIN_DAYS_BETWEEN_DATES = 2`, `CHECKIN_TIMEOUT_MINUTES = 15`, opsiyonel `CAMERA_API_KEY`.
- [x] `services.py` iş kuralları: `zaman_uygun_mu`, `suresi_dolan_randevulari_iptal_et`, `kota_ve_cakisma_kontrol`, `kullanici_kota_ozeti`, `gunluk_uygunluk_ve_yogunluk`.
- [x] `BEGIN IMMEDIATE` + `idx_active_slot` atomik eşzamanlılık kilidi (`test_concurrent_booking_same_slot_begin_immediate` ve `test_concurrent_daily_quota_same_user` ok).
- [x] Seçili tarih/saat bazlı 40 makine uygunluk ve yoğunluk özeti (`GET /api/dolu_saatler`, `test_40_machine_availability_changes_by_date_and_hour` ok).
- [x] `user_id` bazlı aylık 4 / günlük 2 / 2 gün ara kuralları ve geçmiş tarih/aynı gün geçmiş saat engeli (`test_user_quota_daily_monthly_and_two_day_gap`, `test_past_date_and_same_day_past_hour_blocked_with_config_toggle` ok).
- [x] 15 dk zaman aşımı (`BEKLİYOR` → `İPTAL (SÜRE DOLDU)`) ve slotun yeniden açılması (`test_15_minute_timeout_transitions_to_expired_and_frees_slot` ok).
- [x] Korumalı randevu, iptal ve QR uç noktaları (`/api/randevularim`, `/randevu_al`, `/randevu_iptal`, `/qr/<id>.png`, `/qr_onayla`, `/kapi_qr_okut`).
- [x] `/api/kamera_guncelle` (`machine_id` int `1..40`, `BOŞ`/`ÇALIŞIYOR`) ve opsiyonel `X-API-Key` doğrulaması (`hmac.compare_digest`, `test_camera_api_key_when_configured` ok).
- [x] Tüm birim ve eşzamanlılık testleri (`.\venv\Scripts\python.exe -m unittest discover -s tests -v` → `14/14 OK`).
- [x] Doküman/README senkronu (`b0918d6`, `5f1e6d3`, `5c1f71b`) ve PR #1 ile `main` merge (`c5b367a`).
- [ ] Oda arkadaşı politikası kararı (`users.oda_no` şu an `UNIQUE NOT NULL`; aynı odadan birden fazla öğrenci gerekirse ekip kararıyla güncellenecek).
- [ ] Kapı QR'ı (`/kapi_qr_okut`) oturumsuz tarama sonrası otomatik check-in dönüş akışı (şu an JSON `401` / HTML `/` sayfasına `302`; frontend entegrasyonunda ekipçe tamamlanacak).

---

## 1. Dosya Yapısı (Faz 1 + Faz 2)

| Dosya | Görev |
| --- | --- |
| `config.py` | `MACHINE_COUNT=40`, `MACHINE_NAME_PREFIX="Makine #"`, `DEFAULT_MACHINE_STATUS="BOŞ"`, `VALID_MACHINE_STATUSES`, `ZAMAN_DILIMLERI`, `MIN_PASSWORD_LENGTH=4`, `ALLOW_PAST_BOOKING=False`, `DAILY_LIMIT=2`, `MONTHLY_LIMIT=4`, `MIN_DAYS_BETWEEN_DATES=2`, `CHECKIN_TIMEOUT_MINUTES=15`, `VALID_APPOINTMENT_STATUSES`, `ACTIVE_APPOINTMENT_STATUSES`, `QUOTA_COUNTED_STATUSES`, `CAMERA_API_KEY`. |
| `db.py` | `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 10000`, `isolation_level = None`, `users` / `machines` / `appointments` şeması, `idx_active_slot` kısmi benzersiz indeksi ve idempotent 40 makine seed. |
| `auth.py` | `/kayit`, `/giris`, `/cikis`, `/api/ben`, `/panel`, `session.clear()` fixation önlemi, `werkzeug.security` hashleme ve `@login_required` dekoratörü. |
| `services.py` | Tüm iş kuralları: `parse_tarih`, `parse_randevu_id`, `qr_icerigi_olustur`, `zaman_uygun_mu`, `suresi_dolan_randevulari_iptal_et`, `kota_ve_cakisma_kontrol`, `kullanici_kota_ozeti`, `randevu_olustur`, `randevu_iptal_et`, `randevu_qr_onayla`, `gunluk_uygunluk_ve_yogunluk`, `kamera_durumu_guncelle`. |
| `app.py` | `create_app()` uygulama fabrikası ve JSON/form destekli route sözleşmeleri. |
| `tests/test_faz1.py` | Faz 1 birim testleri (6 test). |
| `tests/test_faz2.py` | Faz 2 birim ve eşzamanlılık testleri (8 test). |

---

## 2. Sabit Durum Etiketleri ve Kurallar

### Makine Durumları (`machines.kamera_durumu`)
- `'BOŞ'` (varsayılan)
- `'ÇALIŞIYOR'`

### Randevu Durumları (`appointments.durum`)
- `'BEKLİYOR'` (varsayılan — 15 dk onay penceresi aktif)
- `'AKTİF (QR ONAYLI)'` (check-in yapılmış)
- `'TAMAMLANDI'` (tamamlanan randevu — kotaya dahil)
- `'İPTAL EDİLDİ'` (kullanıcı iptali — kotadan düşmez, slotu açar)
- `'İPTAL (SÜRE DOLDU)'` (15 dk içinde onaylanmadığı için otomatik iptal — kotadan düşmez, slotu açar)

> **Aktif slot durumu (`ACTIVE_APPOINTMENT_STATUSES` / `idx_active_slot`):** `('BEKLİYOR', 'AKTİF (QR ONAYLI)')`  
> **Kota sayılan durumlar (`QUOTA_COUNTED_STATUSES`):** `('BEKLİYOR', 'AKTİF (QR ONAYLI)', 'TAMAMLANDI')`  
> **Zaman dilimleri (`ZAMAN_DILIMLERI`):** `09:00`, `11:00`, `13:00`, `15:00`, `17:00`, `19:00`, `21:00`

### Geçmiş Tarih ve Aynı Gün Geçmiş Saat (`ALLOW_PAST_BOOKING`)
- Tek yönetim noktası: `config.ALLOW_PAST_BOOKING` (varsayılan `False`, `ALLOW_PAST_BOOKING` ortam değişkeninden okunur).
- `False` iken geçmiş tarihler **ve** bugün içinde geçmiş/başlamış saat dilimleri (`slot_zamani <= now`) reddedilir (`400`).
- Demo/test senaryolarında `ALLOW_PAST_BOOKING=true` veya `create_app({"ALLOW_PAST_BOOKING": True})` ile açılabilir.

### `user_id` Bazlı Kota ve 2 Gün Ara Kuralları
- **Aylık limit (`MONTHLY_LIMIT`):** Aynı `YYYY-MM` içinde en fazla `4` randevu.
- **Günlük limit (`DAILY_LIMIT`):** Aynı gün içinde en fazla `2` randevu.
- **2 gün ara (`MIN_DAYS_BETWEEN_DATES`):** Farklı günlerdeki randevular arasında en az `2` gün fark olmalıdır (`abs((secili_tarih - kayit_tarihi).days) < 2` ise `400`).
- **Slot çakışma engeli:** `BEGIN IMMEDIATE` transaction kilidi + `idx_active_slot` kısmi benzersiz indeksi (`machine_id, tarih, saat`).

### 15 Dakika Otomatik İptal Kuralı (Yapılandırılabilir Noktalar)
- Süre sabiti: `config.py` → `CHECKIN_TIMEOUT_MINUTES = 15`
- Uygulama fonksiyonu: `services.py` → `suresi_dolan_randevulari_iptal_et(conn, now=None, timeout_minutes=CHECKIN_TIMEOUT_MINUTES)`
- Mantık: `WHERE durum = 'BEKLİYOR' AND olusturma_zamani <= (now - timeout_minutes)` kayıtlarını `'İPTAL (SÜRE DOLDU)'` yapar.
- Tetiklendiği yerler: `/`, `/api/dolu_saatler`, `/api/randevularim`, `/qr/<id>.png`, `/kapi_qr_okut` (`_expire_and_commit` ile) ve `randevu_olustur`, `randevu_iptal_et`, `randevu_qr_onayla` (`BEGIN IMMEDIATE` içinde).
- Test edilebilirlik: `now` ve `timeout_minutes` parametreleri doğrudan enjekte edilebilir.

### Atomik Eşzamanlılık (`BEGIN IMMEDIATE`)
- `db.py` → `get_db()` bağlantıyı `isolation_level=None` ve `PRAGMA busy_timeout = 10000;` ile açar.
- Yazma işlemleri (`kayit`, `randevu_olustur`, `randevu_iptal_et`, `randevu_qr_onayla`, `kamera_durumu_guncelle`) açık `BEGIN IMMEDIATE;` ... `COMMIT;` / `ROLLBACK;` bloğu içinde yürütülür.
- Aynı makine/saat için eşzamanlı iki istekten biri `201`, diğeri `409` döner.

---

## 3. Ortak Kararlar ve Entegrasyon Notları

1. **Makine sayısı:** Kodda `config.MACHINE_COUNT = 40` (`Makine #1` – `Makine #40`) sabit kalacaktır; ekip kararıyla değişene kadar bozulmaz.
2. **Oda numarası (`UNIQUE`) ve oda arkadaşı politikası:** `users.oda_no` sütununda `UNIQUE NOT NULL` kısıtı korunmaktadır (mükerrer kayıtta `409`). Aynı odada kalan birden fazla öğrenci için ileride hesap açılması gerekirse, `oda_no` kısıtını bozmadan ekip kararıyla ek bir ayırt edici alan (ör. `ogrenci_no` veya `yatak_no`) planlanmalıdır.
3. **Kapı QR'ı oturumsuz davranış (`/kapi_qr_okut`):** Endpoint `@login_required` ile korunur.
   - JSON / `/api/` isteğinde (veya `Accept: application/json` gönderildiğinde): `401 {"ok": false, "hata": "Bu işlem için giriş yapmalısınız."}`.
   - Tarayıcı / HTML isteğinde: `flash` uyarısıyla `/` (giriş) sayfasına `302` yönlendirme.
   - Entegrasyon notu: Öğrenci kapı QR'ını okutmadan önce oturum açmış olmalı; aksi halde arayüz giriş sonrası tekrar `/kapi_qr_okut` akışına dönmelidir.
4. **Kamera API anahtarı (`X-API-Key`):** `/api/kamera_guncelle` içinde `CAMERA_API_KEY` ortam değişkeni (veya `app.config["CAMERA_API_KEY"]`) tanımlıysa `X-API-Key` başlığı `hmac.compare_digest` ile doğrulanır; eksik/hatalı anahtarda `401` döner. Tanımlı değilse yerel geliştirme/OpenCV testleri doğrudan çalışır.

---

## 4. Tam Endpoint ve JSON Sözleşmeleri

Genel yanıt kuralı: Başarılı JSON yanıtları `{"ok": true, "mesaj": ..., ...}`, hatalı JSON yanıtları `{"ok": false, "hata": ...}` biçimindedir (`/api/health`, `/api/makineler`, `/api/dolu_saatler`, `/api/randevularim`, `/api/ben`, `/api/kamera_guncelle` ilgili veri anahtarlarını ekler).

| Yöntem | Uç Nokta | Yetki | Girdi Alanları | Önemli Yanıt Alanları / Kodlar |
| --- | --- | --- | --- | --- |
| `POST` | `/kayit` | Açık | `ad_soyad`, `oda_no`, `sifre` (min 4) | `201`: `ok`, `mesaj`, `kullanici` (`id`, `ad_soyad`, `oda_no`, `kayit_tarihi`); `400` eksik/kısa; `409` mükerrer `oda_no` |
| `POST` | `/giris` | Açık | `oda_no`, `sifre` | `200`: `ok`, `mesaj`, `kullanici`; `400` eksik alan; `401` hatalı bilgi (başarıda `session.clear()` + `user_id`) |
| `GET/POST` | `/cikis` | Açık | — | `200`: `ok`, `mesaj` (HTML'de `302` → `/`) |
| `GET` | `/api/ben` | Korumalı | — | `200`: `ok`, `kullanici` (`sifre_hash` dönmez); `401` oturumsuz |
| `GET` | `/panel` | Korumalı | — | `200`: `ok`, `kullanici`, `makine_sayisi` (HTML'de özet; oturumsuz `302` / JSON `401`) |
| `GET` | `/api/health` | Açık | — | `200`: `ok`, `faz` (`2`), `makine_sayisi` (`40`), `allow_past_booking` |
| `GET` | `/api/makineler` | Açık | — | `200`: `ok`, `makine_sayisi` (`40`), `makineler[]` (`id`, `ad`, `kamera_durumu`) |
| `GET` | `/api/makineler/<id>` | Açık | path `machine_id` | `200`: `ok`, `makine`; `404` bulunamadı |
| `GET` | `/api/dolu_saatler` | Açık | query `tarih=YYYY-AA-GG`, opsiyonel `saat=HH:MM` | `200`: `ok`, `tarih`, `saat`, `makine_sayisi`, `zaman_dilimleri`, `dolu_slotlar`, `saat_sayilari`, `en_yogun_saat`, `en_musait_saat`, `yogunluk_ozeti`, `makineler[]` (`dolu_saatler`, `uygun_saatler`, `saat` varsa `secili_saat_durumu`), `saat` varsa ayrıca `uygun_makineler`, `dolu_makineler`, `uygun_sayisi`, `dolu_sayisi`; `400` geçersiz tarih/saat |
| `GET` | `/api/randevularim` | Korumalı | opsiyonel query `tarih=YYYY-AA-GG` | `200`: `ok`, `randevular[]` (`id`, `user_id`, `machine_id`, `makine_adi`, `tarih`, `saat`, `durum`, `olusturma_zamani`, `qr_icerik`), `kota` (`tarih`, `ay`, `aylik_limit`, `aylik_kullanilan`, `aylik_kalan`, `gunluk_limit`, `gunluk_kullanilan`, `gunluk_kalan`, `min_gun_ara`); `400` / `401` |
| `POST` | `/randevu_al` | Korumalı | `machine_id` (1–40), `tarih`, `saat` | `201`: `ok`, `mesaj`, `randevu` (`...`, `qr_icerik`); `400` geçersiz/kota/geçmiş; `401` oturumsuz; `409` dolu slot |
| `POST` | `/randevu_iptal` veya `/randevu_iptal/<id>` | Korumalı | `randevu_id` (body veya URL) | `200`: `ok`, `mesaj`; `400` geçersiz id; `401` oturumsuz; `403` yabancı; `404` yok; `409` `BEKLİYOR` değil |
| `GET` | `/qr/<id>.png` | Korumalı | path `randevu_id` | `200`: `image/png`; `401` oturumsuz (JSON); `403` yabancı; `404` yok; `500` paket eksik |
| `POST` | `/qr_onayla` | Korumalı | `randevu_id` (`12` veya `RANDEVU_ID:12\|...`) | `200`: `ok`, `mesaj`, `randevu` (idempotent); `400` geçersiz id; `401`; `403`; `404`; `409` süre dolmuş/iptal |
| `GET/POST` | `/kapi_qr_okut` | Korumalı | opsiyonel `randevu_id` veya `qr` (query/form/JSON) | `200`: `ok`, `mesaj`, `randevu`; `401` oturumsuz (HTML `302`); `403`; `404` bekleyen yok; `409` süre dolmuş/iptal |
| `POST` | `/api/kamera_guncelle` | Opsiyonel `X-API-Key` | JSON `machine_id` (int, 1–40), `durum` (`BOŞ` \| `ÇALIŞIYOR`) | `200`: `ok`, `machine_id`, `yeni_durum`, `ad`; `400` geçersiz tip/durum; `401` API key hatası; `404` makine yok |

---

## 5. Doğrulama Komutları (PowerShell)

```powershell
# Tüm Faz 1 + Faz 2 birim ve eşzamanlılık testleri
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# Sunucuyu ayağa kaldır
.\venv\Scripts\python.exe app.py
```

```powershell
# 40 makinenin seçili tarih/saat uygunluğunu sorgula
$tarih = (Get-Date).AddDays(2).ToString("yyyy-MM-dd")
$durum = Invoke-RestMethod "http://127.0.0.1:5000/api/dolu_saatler?tarih=$tarih&saat=11:00"
"Uygun: $($durum.uygun_sayisi) | Dolu: $($durum.dolu_sayisi)"

# Kamera güncelleme kontratı (Makine #40)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/kamera_guncelle `
  -ContentType "application/json" -Body '{"machine_id":40,"durum":"ÇALIŞIYOR"}'
```

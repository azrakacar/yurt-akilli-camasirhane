# Faz 2 — Randevu, Gün/Saat Uygunluğu, Kota ve 15 Dakika Kuralı

**Dal:** `feature/backend-db`  
**Sorumlu:** 1. Üye (Backend & Veritabanı)  
**Kapsam:** 2. Hafta (40 makine için tarih/saat bazlı uygunluk, `user_id` bazlı kota ve 2 gün ara kuralı, `ALLOW_PAST_BOOKING`, 15 dk otomatik iptal, `BEGIN IMMEDIATE` atomik işlem kilidi, korumalı QR check-in ve `/api/kamera_guncelle` kontratları)

---

## 1. Dosya Yapısı (Faz 1 + Faz 2)

| Dosya | Görev |
| --- | --- |
| `config.py` | `MACHINE_COUNT=40`, `ZAMAN_DILIMLERI`, `ALLOW_PAST_BOOKING=False`, `DAILY_LIMIT=2`, `MONTHLY_LIMIT=4`, `MIN_DAYS_BETWEEN_DATES=2`, `CHECKIN_TIMEOUT_MINUTES=15`, `CAMERA_API_KEY`. |
| `db.py` | `PRAGMA foreign_keys = ON`, `busy_timeout = 10000`, `isolation_level = None`, şema, `idx_active_slot` ve idempotent 40 makine seed. |
| `auth.py` | Kayıt, giriş, çıkış, session fixation önlemi ve `@login_required`. |
| `services.py` | Tüm iş kuralları: `zaman_uygun_mu`, `suresi_dolan_randevulari_iptal_et`, `kota_ve_cakisma_kontrol`, `randevu_olustur`, `randevu_iptal_et`, `randevu_qr_onayla`, `gunluk_uygunluk_ve_yogunluk`, `kullanici_kota_ozeti`, `kamera_durumu_guncelle`. |
| `app.py` | Flask route ve JSON/form kontratları (2. ve 3. üyenin doğrudan bağlanacağı uç noktalar). |
| `tests/test_faz2.py` | Uygunluk, kota, geçmiş tarih/saat, 15 dk zaman aşımı, QR/kamera ve `threading` race condition testleri. |

---

## 2. İş Kuralları

### Geçmiş Tarih ve Aynı Gün Geçmiş Saat (`ALLOW_PAST_BOOKING`)
- Varsayılan değer `False` (`config.py` veya `ALLOW_PAST_BOOKING` ortam değişkeni).
- `False` iken geçmiş tarihler **ve** bugün içinde geçmiş/başlamış saat dilimleri (`slot_zamani <= now`) reddedilir (`400`).
- Demo/test senaryolarında tek noktadan `ALLOW_PAST_BOOKING=true` veya `create_app({"ALLOW_PAST_BOOKING": True})` ile açılabilir.

### `user_id` Bazlı Kota ve 2 Gün Ara Kuralları
Kota hesabına dahil durumlar: `BEKLİYOR`, `AKTİF (QR ONAYLI)`, `TAMAMLANDI`.  
(`İPTAL EDİLDİ` ve `İPTAL (SÜRE DOLDU)` kayıtları kotadan düşmez ve slotu yeniden açar.)

- **Aylık limit:** En fazla `4` randevu (aynı `YYYY-MM`).
- **Günlük limit:** Aynı gün içinde en fazla `2` randevu.
- **2 gün ara kuralı:** Farklı günlerdeki randevular arasında en az `2` gün fark olmalıdır (ör. Pazartesi → Salı red, Pazartesi → Çarşamba serbest).
- **Slot çakışma engeli:** `machine_id`, `tarih`, `saat` üçlüsü üzerinde `idx_active_slot` kısmi benzersiz indeksi ve `BEGIN IMMEDIATE` atomik kilidi.

### 15 Dakika Otomatik İptal Kuralı
- `suresi_dolan_randevulari_iptal_et(conn, now=None)`: `durum = 'BEKLİYOR'` ve `olusturma_zamani <= now - 15 dk` olan kayıtları `'İPTAL (SÜRE DOLDU)'` durumuna çeker.
- Tüm randevu oluşturma, iptal, QR check-in ve uygunluk sorgularının başında otomatik çalışır.
- Testlerde zamanı beklemeye gerek kalmadan `now` parametresi enjekte edilebilir.

### Atomik Eşzamanlılık (`BEGIN IMMEDIATE`)
- SQLite bağlantısı `isolation_level = None` ile açılır.
- Yazma işlemleri açık `BEGIN IMMEDIATE;` ... `COMMIT;` / `ROLLBACK;` bloğu içinde yürütülür.
- Aynı makine/saat için aynı anda gelen iki istekten yalnızca biri `201` ile kaydedilir; diğeri `409` ile reddedilir.

---

## 3. Faz 2 Endpoint Sözleşmeleri

| Yöntem | Uç Nokta | Yetki | Açıklama |
| --- | --- | --- | --- |
| `GET` | `/api/dolu_saatler?tarih=YYYY-AA-GG[&saat=HH:MM]` | Açık | 40 makinenin tarih (ve isteğe bağlı saat) bazlı uygun/dolu durumunu, `uygun_makineler`, `dolu_makineler`, `saat_sayilari` ve `yogunluk_ozeti` alanlarını döndürür. |
| `GET` | `/api/randevularim[?tarih=YYYY-AA-GG]` | Korumalı | Kullanıcının randevuları (`qr_icerik` dahil) ve aylık/günlük kota özeti. |
| `POST` | `/randevu_al` | Korumalı | Atomik randevu oluşturma (`machine_id`: 1–40, `tarih`, `saat`). Çakışmada `409`, kota/geçersiz girdide `400`, başarıda `201`. |
| `POST` | `/randevu_iptal` veya `/randevu_iptal/<id>` | Korumalı | Yalnızca randevu sahibinin `BEKLİYOR` randevusunu `'İPTAL EDİLDİ'` yapar (`403`/`404`/`409`). |
| `GET` | `/qr/<id>.png` | Korumalı | Yalnızca randevu sahibine PNG QR üretir (oturumsuz `401`, yabancı `403`, yok `404`). |
| `POST` | `/qr_onayla` | Korumalı | Yalnızca randevu sahibinin süresi dolmamış `BEKLİYOR` randevusunu `'AKTİF (QR ONAYLI)'` yapar. |
| `GET/POST` | `/kapi_qr_okut` | Korumalı | Oturumsuz erişimi `401` ile reddeder. `randevu_id` / `qr` (`RANDEVU_ID:...|USER:...`) ile veya parametresiz (son `BEKLİYOR` randevu) check-in yapar. |
| `POST` | `/api/kamera_guncelle` | Opsiyonel `X-API-Key` | `{ "machine_id": 1..40, "durum": "BOŞ" \| "ÇALIŞIYOR" }`. `CAMERA_API_KEY` ortam değişkeni tanımlıysa `X-API-Key` zorunludur; tanımlı değilse 3. üyenin yerel testleri doğrudan çalışır. |

---

## 4. Doğrulama ve Test Komutları (PowerShell)

```powershell
# Tüm Faz 1 + Faz 2 testlerini çalıştır
.\venv\Scripts\python.exe -m unittest tests/test_faz1.py tests/test_faz2.py -v

# Sunucuyu ayağa kaldır
.\venv\Scripts\python.exe app.py
```

### Manuel Doğrulama Örnekleri (sunucu çalışırken)

```powershell
# 1) 40 makinenin seçili tarih/saat uygunluğunu sorgula
$tarih = (Get-Date).AddDays(2).ToString("yyyy-MM-dd")
$durum = Invoke-RestMethod "http://127.0.0.1:5000/api/dolu_saatler?tarih=$tarih&saat=11:00"
"Uygun: $($durum.uygun_sayisi) | Dolu: $($durum.dolu_sayisi)"

# 2) Kamera güncelleme kontratı (Makine #40)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/kamera_guncelle `
  -ContentType "application/json" -Body '{"machine_id":40,"durum":"ÇALIŞIYOR"}'
```

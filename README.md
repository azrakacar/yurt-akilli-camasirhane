# Yurt Akıllı Çamaşırhane Randevu ve Doluluk Takip Sistemi

RYP335 – Gönüllülük Çalışmaları dersi kapsamında geliştirilen **Flask + SQLite** tabanlı randevu planlama, kota kontrolü, QR doğrulama ve OpenCV canlı makine doluluk takip sistemi.

## Ekip ve Roller

| Üye | Rol | Dal |
| --- | --- | --- |
| Azra Kaçar (`25019909019`) | Backend ve Veritabanı | `feature/backend-db` |
| Rabia Sindirir (`25019909034`) | Frontend ve Arayüz | `feature/frontend-ui` |
| Edanur İnan (`25019909018`) | Görüntü İşleme, QR ve Dokümantasyon | `feature/opencv-qr` |

---

## Temel İş Kuralları

- **Makine sayısı:** `40` ayrı makine (`id: 1–40`, `Makine #1` – `Makine #40`), başlangıçta `BOŞ` olarak `INSERT OR IGNORE` ile idempotent oluşturulur (`config.MACHINE_COUNT = 40`).
- **Eşzamanlılık (`BEGIN IMMEDIATE`):** SQLite bağlantısı `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 10000` ve `isolation_level = None` ile açılır; yazma işlemleri açık `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK` bloğunda yürütülür.
- **Çakışma engeli (`idx_active_slot`):** `(machine_id, tarih, saat)` üzerinde `WHERE durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')` kısmi benzersiz indeksi tanımlıdır.
- **Kota ve boşluk kuralları (`user_id` bazlı):** Aylık en fazla `4`, günlük en fazla `2`, farklı günler arasında en az `2` gün ara (`config.py`).
- **15 dakika zaman aşımı (`CHECKIN_TIMEOUT_MINUTES = 15`):** `BEKLİYOR` durumunda `15` dakika içinde onaylanmayan randevular `İPTAL (SÜRE DOLDU)` durumuna çekilir ve slot yeniden açılır.
- **Geçmiş tarih ve saat (`ALLOW_PAST_BOOKING = False`):** Geçmiş tarihler ve bugün içinde geçmiş/başlamış saat dilimleri reddedilir (`400`).
- **Zaman dilimleri:** `09:00`, `11:00`, `13:00`, `15:00`, `17:00`, `19:00`, `21:00`.
- **Oda numarası (`users.oda_no`):** `UNIQUE NOT NULL` kısıtı korunur (`409`).
- **Kamera API anahtarı (`X-API-Key`):** `CAMERA_API_KEY` ortam değişkeni tanımlıysa `/api/kamera_guncelle` isteğinde `X-API-Key` başlığı doğrulanır (`401`); tanımlı değilse yerel testler doğrudan çalışır.

### Durum Etiketleri
- **Makine (`machines.kamera_durumu`):** `BOŞ`, `ÇALIŞIYOR`
- **Randevu (`appointments.durum`):** `BEKLİYOR`, `AKTİF (QR ONAYLI)`, `TAMAMLANDI`, `İPTAL EDİLDİ`, `İPTAL (SÜRE DOLDU)`

---

## Kurulum, Test ve Çalıştırma (PowerShell)

```powershell
# Sanal ortam ve bağımlılıklar
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# Veritabanını ve 40 makineyi oluştur
.\venv\Scripts\python.exe db.py

# Birim ve eşzamanlılık testlerini çalıştır
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# Uygulamayı başlat (http://127.0.0.1:5000)
.\venv\Scripts\python.exe app.py
```

---

## API Endpoint ve JSON Payload Sözleşmesi

Başarılı JSON yanıtları `{"ok": true, ...}`, hatalı JSON yanıtları `{"ok": false, "hata": "..."}` biçimindedir.

| Yöntem | Uç Nokta | Yetki | Girdi / Payload | Başlıca Yanıt / Kodlar |
| --- | --- | --- | --- | --- |
| `POST` | `/kayit` | Açık | `{"ad_soyad":"...","oda_no":"304","sifre":"1234"}` *(min 4)* | `201`: `kullanici` (`sifre_hash` dönmez); `400` / `409` |
| `POST` | `/giris` | Açık | `{"oda_no":"304","sifre":"1234"}` | `200`: `kullanici` (session cookie); `400` / `401` |
| `GET/POST` | `/cikis` | Açık | — | `200`: `ok`, `mesaj` *(HTML `302` → `/`)* |
| `GET` | `/api/ben` | Korumalı | — | `200`: `kullanici`; `401` |
| `GET` | `/panel` | Korumalı | — | `200`: `kullanici`, `makine_sayisi` *(HTML `302` / JSON `401`)* |
| `GET` | `/api/health` | Açık | — | `200`: `ok`, `makine_sayisi`, `allow_past_booking` |
| `GET` | `/api/makineler` | Açık | — | `200`: `makine_sayisi`, `makineler[]` (`id`, `ad`, `kamera_durumu`) |
| `GET` | `/api/makineler/<id>` | Açık | path `machine_id` | `200`: `makine`; `404` |
| `GET` | `/api/dolu_saatler` | Açık | query `tarih=YYYY-AA-GG`, opsiyonel `saat=HH:MM` | `200`: `makineler[]`, `dolu_slotlar`, `saat_sayilari`, `yogunluk_ozeti`, `uygun_makineler`, `dolu_makineler`; `400` |
| `GET` | `/api/randevularim` | Korumalı | opsiyonel query `tarih=YYYY-AA-GG` | `200`: `randevular[]` (`qr_icerik` dahil), `kota`; `400` / `401` |
| `POST` | `/randevu_al` | Korumalı | `{"machine_id":1,"tarih":"YYYY-AA-GG","saat":"11:00"}` | `201`: `randevu` (`qr_icerik` dahil); `400` / `401` / `409` |
| `POST` | `/randevu_iptal` *(veya `/randevu_iptal/<id>`)* | Korumalı | `{"randevu_id":1}` *(veya URL path)* | `200`: `ok`, `mesaj`; `400` / `401` / `403` / `404` / `409` |
| `GET` | `/qr/<id>.png` | Korumalı | path `randevu_id` | `200`: `image/png`; `401` / `403` / `404` / `500` |
| `POST` | `/qr_onayla` | Korumalı | `{"randevu_id":1}` *(veya `RANDEVU_ID:1\|...`)* | `200`: `randevu`; `400` / `401` / `403` / `404` / `409` |
| `GET/POST` | `/kapi_qr_okut` | Korumalı | opsiyonel `randevu_id` veya `qr` | `200`: `randevu`; `401` *(HTML `302` → `/`)* / `403` / `404` / `409` |
| `POST` | `/api/kamera_guncelle` | Opsiyonel `X-API-Key` | `{"machine_id":40,"durum":"ÇALIŞIYOR"}` | `200`: `machine_id`, `yeni_durum`, `ad`; `400` / `401` / `404` |

QR metin formatı: `RANDEVU_ID:<id>|USER:<user_id>|MAKINE:<machine_id>|<YYYY-AA-GG HH:MM>`

---

## Dokümantasyon ve Faz Takibi

- [Faz 1 - Hesap ve 40 Makine Temeli](docs/faz-1-hesap-ve-40-makine-temeli.md)
- [Faz 2 - Randevu, Kota ve 15 Dakika Kuralı](docs/faz-2-randevu-kota-ve-15dk-kural.md)
- [Faz 3 - Frontend ve Arayüz](docs/faz-3-frontend-arayuz.md)
- [Faz 4 - OpenCV ve Kapı QR](docs/faz-4-opencv-ve-kapi-qr.md)
- [Faz 5 - Entegrasyon ve Final Rapor](docs/faz-5-entegrasyon-ve-final-rapor.md)

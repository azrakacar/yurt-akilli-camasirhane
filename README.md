# Yurt Akıllı Çamaşırhane Randevu ve Doluluk Takip Sistemi

RYP335 – Gönüllülük Çalışmaları dersi kapsamında geliştirilen **Flask + SQLite** tabanlı randevu planlama, çok kademeli kota kontrolü, QR doğrulama ve OpenCV canlı makine doluluk takip sistemi.

> **Dokümantasyon Notu:** Rapor, mockup ve ER görselleri (`RYP335_Gonulluluk_Calismalari_Proje_Raporu-v10.docx`, Şekil 2–4) **4. haftada** toplu olarak güncellenecektir.

---

## Ekip Tablosu ve Branch / Faz Dağılımı (Faz 0–6)

| Faz | Kapsam | Sorumlu | Dal (Branch) | Durum |
| --- | --- | --- | --- | --- |
| **Faz 0** | İlk proje iskeleti, gereksinim analizi ve temel repo kurulumu | Tüm Ekip | `main` | Tamamlandı |
| **Faz 1** | Gerçek kullanıcı hesapları, session güvenliği, FK şeması ve idempotent 40 makine temeli | Azra Kaçar (`25019909019`) | `feature/backend-db` | Tamamlandı (PR #1 ile `main`'de) |
| **Faz 2** | Randevu/iptal, gün-saat uygunluğu, kota, 15 dk iptal, QR ve kamera API kontratları | Azra Kaçar (`25019909019`) | `feature/backend-db` | Tamamlandı (PR #1 ile `main`'de) |
| **Faz 3** | HTML5 + Bootstrap 5 arayüz ekranları ve backend endpoint entegrasyonu | Rabia Sindirir (`25019909034`) | `feature/frontend-ui` | Devam ediyor |
| **Faz 4** | Kapı QR üretim betiği (`kapi_qr_uret.py`) ve OpenCV hareket algılama / kamera entegrasyonu | Edanur İnan (`25019909018`) | `feature/opencv-qr` | Devam ediyor |
| **Faz 5** | Dalların entegrasyonu, uçtan uca sistem ve sözleşme testleri | Tüm Ekip | `main` (PR sonrası) | Bekliyor |
| **Faz 6** | Rapor, mockup, ER diyagramı (Şekil 2–4) güncellemeleri ve final sunum | Tüm Ekip | `main` | 4. haftada toplu güncellenecek |

## Faz Dokümanları ve To-Do Takibi

Tikli to-do listeleri yalnızca `docs/` altındaki faz dosyalarında tutulur:

- [`docs/faz-1-hesap-ve-40-makine-temeli.md`](docs/faz-1-hesap-ve-40-makine-temeli.md)
- [`docs/faz-2-randevu-kota-ve-15dk-kural.md`](docs/faz-2-randevu-kota-ve-15dk-kural.md)
- [`docs/faz-3-frontend-arayuz.md`](docs/faz-3-frontend-arayuz.md)
- [`docs/faz-4-opencv-ve-kapi-qr.md`](docs/faz-4-opencv-ve-kapi-qr.md)
- [`docs/faz-5-entegrasyon-ve-final-rapor.md`](docs/faz-5-entegrasyon-ve-final-rapor.md)

---

## Temel Mimari ve İş Kuralları

| Modül | Sorumluluk |
| --- | --- |
| `config.py` | Merkezi sabitler (`MACHINE_COUNT=40`, `ZAMAN_DILIMLERI`, `ALLOW_PAST_BOOKING=False`, kota limitleri, `CHECKIN_TIMEOUT_MINUTES=15`, opsiyonel `CAMERA_API_KEY`). |
| `db.py` | SQLite bağlantısı (`PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 10000`, `isolation_level = None`), tablo/indeks kurulumu ve idempotent 40 makine seed. |
| `auth.py` | `/kayit`, `/giris`, `/cikis`, `/api/ben`, `/panel`, `werkzeug.security` parola hashleme, `session.clear()` fixation önlemi ve `@login_required`. |
| `services.py` | Zaman/kota/çakışma doğrulama, 15 dk otomatik iptal, `BEGIN IMMEDIATE` atomik işlemler, QR içerik üretimi ve kamera durumu güncelleme. |
| `app.py` | `create_app()` uygulama fabrikası ve JSON/form destekli HTTP/API uç noktaları. |
| `tests/` | `test_faz1.py` (6 test) ve `test_faz2.py` (8 test) — toplam 14 otomatik `unittest` testi. |

### Veritabanı ve Kısıt Kuralları
- **Makine sayısı:** `40` ayrı makine (`id: 1–40`, `Makine #1` – `Makine #40`), başlangıçta `'BOŞ'` olarak `INSERT OR IGNORE` ile idempotent oluşturulur (`config.MACHINE_COUNT = 40`).
- **Eşzamanlılık (`BEGIN IMMEDIATE`):** SQLite bağlantısı `isolation_level = None` ile açılır; yazma işlemleri (`kayit`, `randevu_olustur`, `randevu_iptal_et`, `randevu_qr_onayla`, `kamera_durumu_guncelle`) açık `BEGIN IMMEDIATE;` ... `COMMIT;` / `ROLLBACK;` bloğunda yürütülür.
- **Kısmi benzersiz indeks (`idx_active_slot`):** `(machine_id, tarih, saat)` üzerinde `WHERE durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')` koşuluyla aynı makine ve saatte mükerrer aktif randevu engellenir.
- **Kota ve boşluk kuralları (`user_id` bazlı):**
  - **Aylık limit:** Aynı `YYYY-MM` içinde en fazla **`4`** randevu (`MONTHLY_LIMIT = 4`).
  - **Günlük limit:** Aynı gün içinde en fazla **`2`** randevu (`DAILY_LIMIT = 2`).
  - **2 gün ara kuralı:** Farklı günlerdeki randevular arasında en az **`2` gün** fark olmalıdır (`MIN_DAYS_BETWEEN_DATES = 2`).
- **15 dakika kuralı (`CHECKIN_TIMEOUT_MINUTES = 15`):** `BEKLİYOR` durumunda olup `olusturma_zamani <= now - 15 dk` olan randevular `services.suresi_dolan_randevulari_iptal_et()` tarafından otomatik olarak `'İPTAL (SÜRE DOLDU)'` durumuna çekilir ve ilgili slot boşa çıkar.
- **Geçmiş tarih ve aynı gün geçmiş saat (`ALLOW_PAST_BOOKING = False`):** Tek noktadan (`config.py` veya `ALLOW_PAST_BOOKING` ortam değişkeni) yönetilir. `False` iken geçmiş tarihler ve bugün içinde geçmiş/başlamış saat dilimleri reddedilir (`400`).
- **Zaman dilimleri:** `09:00`, `11:00`, `13:00`, `15:00`, `17:00`, `19:00`, `21:00`.
- **Oda numarası (`users.oda_no`):** `UNIQUE NOT NULL` kısıtı korunur (mükerrer kayıtta `409`). Oda arkadaşı politikası için ekip kararı gerektirir.
- **Kamera API anahtarı (`X-API-Key`):** `CAMERA_API_KEY` ortam değişkeni tanımlıysa `/api/kamera_guncelle` isteğinde `X-API-Key` başlığı `hmac.compare_digest` ile doğrulanır (`401`); tanımlı değilse yerel testler doğrudan çalışır.

---

## Durum Etiketleri

### Makine Durumları (`machines.kamera_durumu`)
- `BOŞ` *(varsayılan)*
- `ÇALIŞIYOR`

### Randevu Durumları (`appointments.durum`)
- `BEKLİYOR` *(varsayılan — 15 dk onay penceresi aktif, aktif slot, kotaya dahil)*
- `AKTİF (QR ONAYLI)` *(QR check-in onaylandı, aktif slot, kotaya dahil)*
- `TAMAMLANDI` *(tamamlandı, kotaya dahil)*
- `İPTAL EDİLDİ` *(kullanıcı iptali, kotadan düşmez, slotu açar)*
- `İPTAL (SÜRE DOLDU)` *(15 dk zaman aşımı, kotadan düşmez, slotu açar)*

---

## Kurulum, Çalıştırma ve Test Komutları (PowerShell)

```powershell
# 1) Sanal ortam oluştur (ilk kurulumda) ve bağımlılıkları yükle
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) Veritabanını ve 40 makineyi idempotent oluştur
.\venv\Scripts\python.exe db.py

# 3) Tüm birim ve eşzamanlılık testlerini çalıştır (Faz 1 + Faz 2: 14 test)
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# 4) Flask uygulamasını başlat (varsayılan: http://127.0.0.1:5000)
.\venv\Scripts\python.exe app.py
```

---

## Endpoint ve JSON Payload Sözleşmesi

Genel JSON yanıt biçimi: başarılı yanıtlarda `{"ok": true, ...}`, hatalarda `{"ok": false, "hata": "..."}`.

| Yöntem | Uç Nokta | Yetki | Girdi / Payload | Başlıca Yanıt Alanları / Kodlar |
| --- | --- | --- | --- | --- |
| `POST` | `/kayit` | Açık | `{"ad_soyad":"...","oda_no":"304","sifre":"1234"}` *(min 4)* | `201`: `ok`, `mesaj`, `kullanici` (`sifre_hash` dönmez); `400` eksik/kısa; `409` mükerrer `oda_no` |
| `POST` | `/giris` | Açık | `{"oda_no":"304","sifre":"1234"}` | `200`: `ok`, `mesaj`, `kullanici` (`session.clear()` + cookie); `400` eksik; `401` hatalı bilgi |
| `GET/POST` | `/cikis` | Açık | — | `200`: `ok`, `mesaj` *(HTML'de `302` → `/`)* |
| `GET` | `/api/ben` | Korumalı | — | `200`: `ok`, `kullanici`; `401` oturumsuz |
| `GET` | `/panel` | Korumalı | — | `200`: `ok`, `kullanici`, `makine_sayisi` *(HTML `302` / JSON `401`)* |
| `GET` | `/api/health` | Açık | — | `200`: `ok`, `faz` (`2`), `makine_sayisi` (`40`), `allow_past_booking` |
| `GET` | `/api/makineler` | Açık | — | `200`: `ok`, `makine_sayisi` (`40`), `makineler[]` (`id`, `ad`, `kamera_durumu`) |
| `GET` | `/api/makineler/<id>` | Açık | path `machine_id` | `200`: `ok`, `makine`; `404` bulunamadı |
| `GET` | `/api/dolu_saatler` | Açık | query `tarih=YYYY-AA-GG`, opsiyonel `saat=HH:MM` | `200`: `ok`, `makine_sayisi`, `zaman_dilimleri`, `dolu_slotlar`, `saat_sayilari`, `en_yogun_saat`, `en_musait_saat`, `yogunluk_ozeti`, `makineler[]` (`dolu_saatler`, `uygun_saatler`, `secili_saat_durumu`), `saat` varsa `uygun_makineler`, `dolu_makineler`, `uygun_sayisi`, `dolu_sayisi`; `400` geçersiz tarih/saat |
| `GET` | `/api/randevularim` | Korumalı | opsiyonel query `tarih=YYYY-AA-GG` | `200`: `ok`, `randevular[]` (`qr_icerik` dahil), `kota` (`aylik_*`, `gunluk_*`, `min_gun_ara`); `400` / `401` |
| `POST` | `/randevu_al` | Korumalı | `{"machine_id":1,"tarih":"YYYY-AA-GG","saat":"11:00"}` | `201`: `ok`, `mesaj`, `randevu` (`qr_icerik` dahil); `400` geçersiz/kota/geçmiş; `401`; `409` dolu slot |
| `POST` | `/randevu_iptal` *(veya `/randevu_iptal/<id>`)* | Korumalı | `{"randevu_id":1}` *(veya URL path)* | `200`: `ok`, `mesaj`; `400` geçersiz id; `401`; `403` yabancı; `404` yok; `409` `BEKLİYOR` değil |
| `GET` | `/qr/<id>.png` | Korumalı | path `randevu_id` | `200`: `image/png`; `401` oturumsuz (JSON); `403` yabancı; `404` yok; `500` paket eksik |
| `POST` | `/qr_onayla` | Korumalı | `{"randevu_id":1}` *(veya `RANDEVU_ID:1\|...`)* | `200`: `ok`, `mesaj`, `randevu` (idempotent); `400`; `401`; `403`; `404`; `409` süre dolmuş/iptal |
| `GET/POST` | `/kapi_qr_okut` | Korumalı | opsiyonel `randevu_id` veya `qr` *(query/form/JSON; boşsa son `BEKLİYOR`)* | `200`: `ok`, `mesaj`, `randevu`; `401` oturumsuz *(HTML isteğinde `/` sayfasına `302`)*; `403`; `404`; `409` |
| `POST` | `/api/kamera_guncelle` | Opsiyonel `X-API-Key` | `{"machine_id":40,"durum":"ÇALIŞIYOR"}` *(`machine_id`: int 1–40, `durum`: `BOŞ` \| `ÇALIŞIYOR`)* | `200`: `ok`, `machine_id`, `yeni_durum`, `ad`; `400` geçersiz tip/durum; `401` API key hatası; `404` makine yok |

---

## QR Metin Formatı

```text
RANDEVU_ID:<id>|USER:<user_id>|MAKINE:<machine_id>|<YYYY-AA-GG HH:MM>
```

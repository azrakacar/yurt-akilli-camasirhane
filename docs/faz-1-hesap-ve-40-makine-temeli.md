# Faz 1 — Gerçek Hesap, Oturum Yönetimi ve 40 Makine Temeli

**Dal:** `feature/backend-db`  
**Sorumlu:** 1. Üye (Backend & Veritabanı)  
**Kapsam:** 1. Hafta (Gerçek kullanıcı hesapları, session güvenliği, `PRAGMA foreign_keys = ON`, idempotent 40 makine ve korumalı endpointler)

---

## Faz 1 To-Do Listesi

> **Takip Kuralı:** Bir görev tamamlandığında bu dosyadaki ilgili satır `[x]` yapılır ve kısa kanıt notuyla commit'lenir.

- [x] `db.py` bağlantılarında `PRAGMA foreign_keys = ON`, `busy_timeout = 10000` ve `isolation_level = None` kurulumu (`db.py`).
- [x] `users`, `machines`, `appointments` tabloları, `CHECK` kısıtları ve `idx_active_slot` kısmi benzersiz indeksinin tanımlanması (`db.py`).
- [x] 40 makinenin (`Makine #1` – `Makine #40`, `BOŞ`) `INSERT OR IGNORE` ile idempotent seed edilmesi (`db.py`, `test_40_machines_idempotent_seed` ok).
- [x] Gerçek kullanıcı hesapları (`/kayit`, `/giris`, `/cikis`), `werkzeug.security` parola hashleme ve `session.clear()` fixation koruması (`auth.py`).
- [x] `@login_required` dekoratörü ile korumalı endpoint ve sayfa kontrolü (`/api/ben`, `/panel`).
- [x] Faz 1 birim testleri (`tests/test_faz1.py` — `6/6 OK`, `unittest discover -s tests -v`).
- [x] Faz 1 commit'i (`2f6c515`) ve PR #1 ile `main` entegrasyonu (`c5b367a`).

---

## 1. Yedek ve Dal Hatırlatması

Çalışma öncesinde mevcut durumun korunması için aşağıdaki komutların çalıştırılması önerilir:

```powershell
git branch backup/backend-before-clean-rebuild
git push origin backup/backend-before-clean-rebuild
Copy-Item .\camasirhane.db .\camasirhane.backup.db
```

> **Not:** Eski `camasirhane.db` içinde 3 makinelik eski kayıtlar varsa (`1. Çamaşır Makinesi` vb.), temiz 40 makine (`Makine #1` – `Makine #40`) kurulumu için yedek aldıktan sonra `Remove-Item .\camasirhane.db` çalıştırıp `.\venv\Scripts\python.exe db.py` komutuyla yeniden oluşturabilirsiniz.

---

## 2. Dosya Yapısı

| Dosya | Görev |
| --- | --- |
| `config.py` | Merkezi yapılandırma (`MACHINE_COUNT=40`, `MACHINE_NAME_PREFIX="Makine #"`, `ALLOW_PAST_BOOKING=False`, kota/zaman dilimi sabitleri, session cookie ayarları). |
| `db.py` | SQLite bağlantı yönetimi (`PRAGMA foreign_keys = ON`, `busy_timeout = 10000`, `isolation_level = None`), tablo/indeks kurulumu ve idempotent 40 makine seed. |
| `auth.py` | Kayıt, giriş, çıkış, `session.clear()` ile session fixation önlemi, `werkzeug.security` parola hashleme ve `@login_required` dekoratörü. |
| `app.py` | `create_app()` uygulama fabrikası, otomatik `init_db()` çağrısı, sağlık ve 40 makine uç noktaları. |
| `tests/test_faz1.py` | Otomatik Faz 1 doğrulama testleri (`unittest` + Flask `test_client`). |

---

## 3. Veritabanı Şeması

Her bağlantıda `PRAGMA foreign_keys = ON;` aktif edilir. `isolation_level = None` ayarı ile SQLite bağlantısı açık transaction (`BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`) kontrolüne uygundur.

### `users`
- `id`: `INTEGER PRIMARY KEY AUTOINCREMENT`
- `ad_soyad`: `TEXT NOT NULL`
- `oda_no`: `TEXT NOT NULL` (oda başına en fazla 5 hesap)
- `sifre_hash`: `TEXT NOT NULL` (PBKDF2/scrypt hash — düz metin şifre saklanmaz)
- `kayit_tarihi`: `TEXT NOT NULL` (`YYYY-MM-DD HH:MM:SS`)

### `machines`
- `id`: `INTEGER PRIMARY KEY` (`1` – `40`)
- `ad`: `TEXT NOT NULL` (`Makine #1` – `Makine #40`)
- `kamera_durumu`: `TEXT NOT NULL DEFAULT 'BOŞ' CHECK (kamera_durumu IN ('BOŞ', 'ÇALIŞIYOR'))`

> **Idempotent Seed:** `seed_machines()` her çalıştırmada `INSERT OR IGNORE` kullanır. Uygulama veya `db.py` kaç kez çalıştırılırsa çalıştırılsın makine sayısı `40` olarak kalır ve mevcut `kamera_durumu` değerleri ezilmez. İsimlendirme `config.py` içindeki `MACHINE_NAME_PREFIX` sabitinden tek noktadan yönetilir.

### `appointments` (Faz 2'ye hazır şema)
- `id`: `INTEGER PRIMARY KEY AUTOINCREMENT`
- `user_id`: `INTEGER NOT NULL` (`FOREIGN KEY -> users(id) ON DELETE CASCADE`)
- `machine_id`: `INTEGER NOT NULL` (`FOREIGN KEY -> machines(id) ON DELETE CASCADE`)
- `tarih`: `TEXT NOT NULL`
- `saat`: `TEXT NOT NULL`
- `durum`: `TEXT NOT NULL DEFAULT 'BEKLİYOR'` (`CHECK` ile geçerli durumlar sınırlı)
- `olusturma_zamani`: `TEXT NOT NULL`
- Kısmi benzersiz indeks: `idx_active_slot` on `(machine_id, tarih, saat) WHERE durum IN ('BEKLİYOR', 'AKTİF (QR ONAYLI)')`

---

## 4. Faz 1 Endpoint Sözleşmeleri

Tüm hesap uç noktaları hem **JSON** (`Content-Type: application/json`) hem de **HTML form** isteklerini destekler.

| Yöntem | Uç Nokta | Yetki | Açıklama |
| --- | --- | --- | --- |
| `GET` | `/` | Açık | Özet durum (JSON veya HTML; `templates/index.html` varsa 3. hafta ile uyumlu render eder). |
| `GET` | `/api/health` | Açık | Sistem durumu ve güncel `makine_sayisi` (`40`). |
| `GET` | `/api/makineler` | Açık | 40 makinenin sıralı listesi (`id`, `ad`, `kamera_durumu`). |
| `GET` | `/api/makineler/<id>` | Açık | Tekil makine detayı (bulunamazsa `404`). |
| `POST` | `/kayit` | Açık | Yeni kullanıcı kaydı (`ad_soyad`, `oda_no`, min 4 karakter `sifre`). Odada 5 hesap varsa veya aynı ad kayıtlıysa `409`. |
| `POST` | `/giris` | Açık | Giriş (`ad_soyad`, `oda_no`, `sifre`). Başarılıysa önce `session.clear()`, sonra `session["user_id"]`. Hatalı bilgide `401`. |
| `GET/POST` | `/cikis` | Açık | Oturumu kapatır (`session.clear()`). |
| `GET` | `/api/ben` | Korumalı | Oturumdaki kullanıcı bilgisi (`sifre_hash` dönmez). Oturum yoksa `401`. |
| `GET` | `/panel` | Korumalı | Korumalı sayfa örneği. Oturumsuz HTML istekte `/` sayfasına yönlendirir, JSON istekte `401` döner. |

---

## 5. Faz 2'ye Hazırlık Notları

- `ALLOW_PAST_BOOKING` (`config.py`) varsayılan olarak `False` tanımlandı. Faz 2'de geçmiş tarih ve aynı gün geçmiş saat dilimi engeli bu tek bayraktan kontrol edilecek.
- Kota sabitleri (`DAILY_LIMIT=2`, `MONTHLY_LIMIT=4`, `MIN_DAYS_BETWEEN_DATES=2`, `CHECKIN_TIMEOUT_MINUTES=15`) ve zaman dilimleri (`09:00` – `21:00`) merkezi olarak `config.py` dosyasında hazırlandı.

---

## 6. Doğrulama ve Test Komutları (PowerShell)

```powershell
# 1) Temiz DB oluştur ve 40 makine sayımını doğrula
.\venv\Scripts\python.exe db.py
.\venv\Scripts\python.exe db.py   # İkinci çalıştırmada da sayı 40 kalır

# 2) Otomatik Faz 1 testlerini çalıştır
.\venv\Scripts\python.exe -m unittest tests/test_faz1.py -v

# 3) Uygulamayı ayağa kaldır
.\venv\Scripts\python.exe app.py
```

### Manuel API Doğrulama (uygulama çalışırken yeni bir PowerShell penceresinde)

```powershell
# 40 makine kontrolü
Invoke-RestMethod http://127.0.0.1:5000/api/health
(Invoke-RestMethod http://127.0.0.1:5000/api/makineler).makine_sayisi

# Kayıt, giriş, korumalı uç nokta ve çıkış
$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/kayit -ContentType "application/json" `
  -Body '{"ad_soyad":"Azra Kacar","oda_no":"304","sifre":"1234"}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/giris -ContentType "application/json" `
  -WebSession $session -Body '{"ad_soyad":"Azra Kacar","oda_no":"304","sifre":"1234"}'
Invoke-RestMethod -Uri http://127.0.0.1:5000/api/ben -WebSession $session
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/cikis -WebSession $session
```

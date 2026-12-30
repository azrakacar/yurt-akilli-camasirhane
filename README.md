# Yurt Akıllı Çamaşırhane

Yurt öğrencilerinin çamaşır makinesi için randevu aldığı, geldiğini QR kodla onayladığı ve makinelerin doluluğunu canlı gördüğü web uygulaması. RYP335 Gönüllülük Çalışmaları dersi projesidir.

**Canlı demo:** Henüz yayınlanmadı, yayınlanınca bağlantı buraya eklenecek.

## Özellikler

- 40 makine için gün ve saat seçerek randevu alma ve iptal etme
- Kapıdaki QR kodla onay ve tam ekran onay veya uyarı mesajı
- Görevlinin, öğrencinin telefonundaki kişisel QR kodu okutarak onay verebilmesi
- Randevu saatinden sonra 15 dakika içinde onaylanmayan randevunun iptal edilmesi
- Kamera görüntüsünden makinenin boş mu, çalışıyor mu olduğunun belirlenmesi
- Günün randevularını ve makine durumlarını gösteren yönetici paneli

### Kurallar

| Kural | Değer |
|---|---|
| Randevu saatleri | 09.00-21.00 arası, 2 saatte bir |
| Kota | Ayda en fazla 4, günde en fazla 2 randevu |
| Farklı günler arası | En az 2 gün |
| QR onayı | Randevudan 15 dakika önce açılır, randevu saatinden 15 dakika sonra kapanır |
| Hesap | Her oda numarasıyla bir hesap açılabilir |

## Kullanılan teknolojiler

| Katman | Teknoloji |
|---|---|
| Backend | Python, Flask 3 |
| Veritabanı | SQLite |
| Arayüz | HTML, CSS, JavaScript |
| QR kod | qrcode, Pillow |
| Görüntü işleme | OpenCV |

## Kurulum ve çalıştırma

Python 3.10 veya üzeri gerekir. Komutlar Windows PowerShell içindir.

```powershell
git clone https://github.com/azrakacar/yurt-akilli-camasirhane.git
cd yurt-akilli-camasirhane
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-kamera.txt
$env:YONETICI_SIFRESI = "bir-sifre-belirle"
.\venv\Scripts\python.exe app.py
```

Uygulama `http://127.0.0.1:5000` adresinde açılır. `YONETICI_SIFRESI` tanımlanmazsa yönetici girişi kapalı kalır.

**Kapı QR'ı.** Bilgisayar ve telefon aynı Wi-Fi ağında olmalıdır. Komut `kapi_qr.png` dosyasını oluşturur:

```powershell
.\venv\Scripts\python.exe kapi_qr_uret.py
```

**Kamera denemesi.** Uygulama açıkken ikinci bir pencerede:

```powershell
.\venv\Scripts\python.exe ornek_video_uret.py
.\venv\Scripts\python.exe kamera_izle.py --kaynak ornek_video.mp4 --dongu
```

**Testler:**

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Ortam değişkenleri

| Değişken | Görevi |
|---|---|
| `YONETICI_SIFRESI` | Yönetici girişinin şifresi |
| `QR_ERKEN_DAKIKA` | QR onayının kaç dakika önce açılacağı (varsayılan 15). Sunumda artırılabilir |
| `CAMERA_API_KEY` | Tanımlıysa kamera bildirimleri bu anahtarı ister |
| `FLASK_SECRET_KEY` | Oturum anahtarı, yayında zorunlu |
| `YAYIN_ORTAMI` | Yayında `1` yapılır, gizli anahtarları zorunlu kılar |

Siteyi internete açmak için: [Yayınlama adımları](docs/yayinlama.md)

## Klasör yapısı ve ekip

```text
app.py                  Sayfalar ve API
auth.py                 Kayıt, giriş ve oturum
services.py             Randevu, kota, süre ve QR kuralları
yonetici.py             Yönetici paneli ve QR sonuç ekranı
db.py, config.py        Veritabanı ve ayarlar
templates/, static/     Arayüz
kapi_qr_uret.py         Kapı QR kodu üretimi
kamera_izle.py          Kameradan doluluk takibi
ornek_video_uret.py     Kamera denemesi için örnek video
tests/                  Otomatik testler
deploy/, docs/          Yayınlama dosyası ve belgeler
```

| Üye | Sorumluluk | Dal |
|---|---|---|
| Azra Kaçar | Backend ve veritabanı | `feature/backend-db` |
| Rabia Sindirir | Arayüz | `feature/arayuz` |
| Edanur İnan | Görüntü işleme, QR ve dokümantasyon | `feature/opencv-qr` |

Uç noktaların listesi: [API sözleşmesi](docs/api.md)

## To-Do List

### Faz 1: Hesap ve veritabanı

- [x] Veritabanı şeması ve 40 makine
- [x] Kayıt, giriş, çıkış ve parola güvenliği

### Faz 2: Randevu kuralları

- [x] Randevu alma, iptal ve çakışma engeli
- [x] Aylık ve günlük kota, 2 gün ara
- [x] 15 dakika kuralı
- [x] QR ve kamera API'leri

### Faz 3: Arayüz

- [x] Öğrenci ekranları
- [x] Yönetici girişi ve paneli
- [x] QR onay ve uyarı ekranı
- [ ] Ekranların gerçek telefonlarda denenmesi

### Faz 4: QR ve görüntü işleme

- [x] Kapı QR kodu üretimi
- [x] Kameradan hareket algılama ve siteye bildirme
- [x] Örnek videoyla deneme
- [ ] Gerçek kamera ve basılı QR ile deneme

### Faz 5: Entegrasyon ve teslim

- [x] Backend, arayüz ve kamera kodlarının birlikte çalıştırılması
- [x] Entegrasyon testleri
- [ ] Tüm dalların `main` ile birleştirilmesi
- [ ] Sitenin yayınlanması
- [ ] Rapor ve görsellerin güncellenmesi
- [ ] Sunum ve canlı gösterim provası

## Roadmap

| Aşama | Hedef | Durum |
|---|---|---|
| 1. Temel sistem | Hesap, randevu ve kota kuralları | Tamamlandı |
| 2. Arayüz ve QR | Telefonda kullanılabilen ekranlar, QR ile onay | Tamamlandı |
| 3. Görüntü işleme | Makine durumunun kameradan alınması | Gerçek kamera denemesi bekliyor |
| 4. Entegrasyon ve yayın | Tek `main` dalı ve canlı site | Sürüyor |
| 5. Teslim | Rapor, sunum ve canlı gösterim | Bekliyor |

**Sonraki geliştirmeler**

- Oda arkadaşlarının ayrı hesap açabilmesi
- Kapıdaki QR'ın düzenli değişmesi (şu an sabit olduğu için adresi bilen öğrenci gelmeden de onaylayabilir)
- Art arda hatalı şifre denemelerinin sınırlanması
- Randevu yaklaşınca bildirim gönderilmesi

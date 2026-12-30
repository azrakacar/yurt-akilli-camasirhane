# Yurt Akıllı Çamaşırhane

Yurt öğrencilerinin çamaşır makinesi için randevu aldığı, geldiğini QR kodla onayladığı ve makinelerin doluluğunu canlı gördüğü web uygulaması. RYP335 Gönüllülük Çalışmaları dersi projesidir.

**Canlı demo:** <https://yurtcamasirhane.pythonanywhere.com>

## Özellikler

- 40 makine için gün ve saat seçerek randevu alma ve iptal etme
- Öğrencinin ekranındaki kişisel QR kodu yöneticinin okutmasıyla onay, tam ekran onay veya uyarı mesajı
- Randevu saatinden sonra 15 dakika içinde onaylanmayan randevunun iptal edilmesi
- Kamera görüntüsünden makinenin boş mu, çalışıyor mu olduğunun belirlenmesi
- Kamera makinenin çalıştığını görünce öğrencinin ekranında bitişe geri sayım, süre dolunca alarm ve bildirim
- Günün randevularını ve makine durumlarını gösteren yönetici paneli

### Kurallar

| Kural | Değer |
|---|---|
| Randevu saatleri | 09.00-21.00 arası, 2 saatte bir |
| Kota | Ayda en fazla 4, günde en fazla 2 randevu |
| Farklı günler arası | En az 2 gün |
| QR onayı | Randevudan 1 saat önce açılır, randevu saatinden 15 dakika sonra kapanır |
| Yıkama süresi | 60 dakikadan geri sayar, öğrenci makinede yazan süreyi girip düzeltebilir. Makine 5 dakika hareketsiz kalırsa bitti sayılır |
| Hesap | Bir odadan en fazla 5 kişi, her biri kendi adı ve şifresiyle hesap açabilir |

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

**QR onayını deneme.** Bilgisayar ve telefon aynı Wi-Fi ağında olmalı, siteye iki cihazdan da bilgisayarın ağ adresiyle (örneğin `http://192.168.1.25:5000`) girilmelidir. Öğrenci "QR kodum" düğmesine basar, yönetici girişi yapılmış telefon kodu kamerasıyla okutur.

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
| `QR_ERKEN_DAKIKA` | QR onayının kaç dakika önce açılacağı (varsayılan 60). Sunumda artırılabilir |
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

- [x] Öğrenciye özel, imzalı QR kod
- [x] Kameradan hareket algılama ve siteye bildirme
- [x] Örnek videoyla deneme
- [x] Yıkama geri sayımı ve bitiş alarmı
- [ ] Gerçek kamera ve telefonla QR onayı denemesi

### Faz 5: Entegrasyon ve teslim

- [x] Backend, arayüz ve kamera kodlarının birlikte çalıştırılması
- [x] Entegrasyon testleri
- [x] Tüm dalların `main` ile birleştirilmesi
- [x] Sitenin yayınlanması
- [ ] Rapor ve görsellerin güncellenmesi
- [ ] Sunum ve canlı gösterim provası

## Roadmap

| Aşama | Hedef | Durum |
|---|---|---|
| 1. Temel sistem | Hesap, randevu ve kota kuralları | Tamamlandı |
| 2. Arayüz ve QR | Telefonda kullanılabilen ekranlar, QR ile onay | Tamamlandı |
| 3. Görüntü işleme | Makine durumunun kameradan alınması | Gerçek kamera denemesi bekliyor |
| 4. Entegrasyon ve yayın | Tek `main` dalı ve canlı site | Tamamlandı |
| 5. Teslim | Rapor, sunum ve canlı gösterim | Bekliyor |

**Sonraki geliştirmeler**

- Art arda hatalı şifre denemelerinin sınırlanması
- Randevu yaklaşınca ve sayfa kapalıyken de bildirim gönderilmesi

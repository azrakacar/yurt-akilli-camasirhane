# Yayınlama (PythonAnywhere)

Uygulama Python (Flask) sunucusu ve kalıcı bir SQLite dosyası ister. GitHub Pages ve Netlify Python sunucusu çalıştırmaz. Vercel'de ve Render'ın ücretsiz planında dosyalar kalıcı değildir, kayıtlar silinir. PythonAnywhere'in ücretsiz hesabı ikisini de karşılar.

Ücretsiz hesapta site bir ay sonra durur. Süre dolmadan **Web** sekmesinden uzatın.

## Adımlar

1. [pythonanywhere.com](https://www.pythonanywhere.com) adresinde ücretsiz (Beginner) hesap açın. Kullanıcı adı site adresinde görünür.
2. **Consoles > Bash** açıp şunları çalıştırın:

   ```bash
   git clone https://github.com/azrakacar/yurt-akilli-camasirhane.git
   python3.13 -m venv ~/venv
   ~/venv/bin/pip install -r ~/yurt-akilli-camasirhane/requirements.txt
   python3.13 -c "import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(16))"
   ```

   Son komut iki satır yazar. İlki `FLASK_SECRET_KEY`, ikincisi `CAMERA_API_KEY` için kullanılır. `python3.13` bulunamazsa hesaptaki en yeni sürümü yazın, sonraki adımda da aynı sürümü seçin.
3. **Web > Add a new web app > Manual configuration > Python 3.13** seçin.
4. **Virtualenv** alanına `/home/KULLANICI_ADI/venv` yazın.
5. **WSGI configuration file** bağlantısını açın, içini silin ve [`deploy/pythonanywhere_wsgi.py`](../deploy/pythonanywhere_wsgi.py) içeriğini yapıştırıp büyük harfli yerleri doldurun.
6. **Force HTTPS** ayarını açın ve **Reload** düğmesine basın.
7. `https://KULLANICI_ADI.pythonanywhere.com/api/health` adresinde `"ok": true` görünüyorsa site çalışıyordur. Hata varsa **Web** sekmesindeki **Error log** dosyasına bakın.

## Yayından sonra

Kapı QR'ını canlı adresle üretin:

```powershell
python kapi_qr_uret.py --adres https://KULLANICI_ADI.pythonanywhere.com
```

Kamera, makineleri gören bilgisayarda çalışmaya devam eder ve durumu siteye gönderir:

```powershell
$env:CAMERA_API_KEY = "KAMERA_ANAHTARI"
python kamera_izle.py --kaynak ornek_video.mp4 --dongu --sunucu https://KULLANICI_ADI.pythonanywhere.com
```

Kod değişince Bash konsolunda `cd ~/yurt-akilli-camasirhane && git pull` çalıştırıp **Reload** düğmesine basın. Veritabanı (`camasirhane.db`) depoda olmadığı için kayıtlar korunur.

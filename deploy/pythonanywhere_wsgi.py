"""PythonAnywhere WSGI dosyasına yapıştırılacak şablon.

Büyük harfli yerleri doldurun. Gerçek şifreleri bu dosyaya değil, yalnızca
PythonAnywhere'deki WSGI dosyasına yazın; GitHub'a yüklemeyin.
"""

import os
import sys

PROJE = "/home/KULLANICI_ADI/yurt-akilli-camasirhane"

os.environ["YAYIN_ORTAMI"] = "1"
os.environ["FLASK_SECRET_KEY"] = "UZUN_RASTGELE_ANAHTAR"
os.environ["CAMERA_API_KEY"] = "KAMERA_ANAHTARI"
os.environ["YONETICI_SIFRESI"] = "YONETICI_SIFRESI"

sys.path.insert(0, PROJE)
from app import app as application  # noqa: E402

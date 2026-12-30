"""Çamaşırhane kapısına asılacak QR kodunu üretir (Faz 4).

QR kod, Flask uygulamasındaki /kapi_qr_okut adresini açar. Öğrenci giriş
yapmış telefonuyla okuttuğunda bekleyen randevusu onaylanır.

Kullanım:
    python kapi_qr_uret.py
    python kapi_qr_uret.py --adres http://192.168.1.25:5000
"""

import argparse
import socket
import sys

import qrcode
from PIL import Image, ImageDraw, ImageFont

KAPI_YOLU = "/kapi_qr_okut"
VARSAYILAN_PORT = 5000
VARSAYILAN_CIKTI = "kapi_qr.png"

BASLIK = "Çamaşırhane Girişi"
ACIKLAMA = "Randevunu onaylamak için QR kodu okut"


def yerel_ip_bul():
    """Bilgisayarın yerel ağdaki IP adresini döndürür, bulamazsa None."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            # UDP connect veri göndermez, yalnızca kullanılacak ağ kartını seçer.
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def kapi_adresi_olustur(sunucu_adresi):
    """Sunucu adresini QR'a yazılacak tam bağlantıya çevirir."""
    adres = sunucu_adresi.strip().rstrip("/")
    if not adres.startswith(("http://", "https://")):
        adres = "http://" + adres
    return adres + KAPI_YOLU


def yazi_tipi(boyut):
    """Türkçe karakterleri destekleyen bir yazı tipi bulur."""
    for ad in ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(ad, boyut)
        except OSError:
            continue
    return ImageFont.load_default(boyut)


def kapi_qr_uret(baglanti, cikti=VARSAYILAN_CIKTI):
    """Başlık ve açıklama içeren QR görselini oluşturup kaydeder."""
    # H seviyesi: baskı biraz kirlense veya çizilse de QR okunabilir.
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=16, border=4
    )
    qr.add_data(baglanti)
    qr.make(fit=True)
    qr_gorsel = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    genislik = max(qr_gorsel.width, 720)
    afis = Image.new("RGB", (genislik, qr_gorsel.height + 220), "white")
    afis.paste(qr_gorsel, ((genislik - qr_gorsel.width) // 2, 110))

    cizim = ImageDraw.Draw(afis)
    orta = genislik // 2
    alt = 110 + qr_gorsel.height
    cizim.text((orta, 70), BASLIK, fill="black", font=yazi_tipi(48), anchor="mm")
    cizim.text((orta, alt + 25), ACIKLAMA, fill="black", font=yazi_tipi(28), anchor="mm")
    cizim.text((orta, alt + 70), baglanti, fill="gray", font=yazi_tipi(20), anchor="mm")

    afis.save(cikti)
    return cikti


def main():
    parser = argparse.ArgumentParser(description="Çamaşırhane kapı QR kodunu üretir.")
    parser.add_argument("--adres", help="Sunucu adresi, örn. http://192.168.1.25:5000")
    parser.add_argument("--cikti", default=VARSAYILAN_CIKTI, help="Kaydedilecek PNG dosyası")
    args = parser.parse_args()

    adres = args.adres
    if not adres:
        ip = yerel_ip_bul()
        if ip is None:
            sys.exit("Yerel IP bulunamadı. Wi-Fi'ye bağlan veya --adres ile adresi yaz.")
        adres = f"http://{ip}:{VARSAYILAN_PORT}"

    baglanti = kapi_adresi_olustur(adres)
    dosya = kapi_qr_uret(baglanti, args.cikti)
    print(f"Kapı QR kodu kaydedildi: {dosya}")
    print(f"QR'ın açtığı adres: {baglanti}")


if __name__ == "__main__":
    main()

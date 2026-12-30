"""Çamaşır makinelerini görüntüden izler ve doluluk durumunu bildirir (Faz 4).

Görüntüde her makine için bir bölge tanımlanır. Bölgede hareket sürüyorsa
makine ÇALIŞIYOR, bir süre hareket yoksa BOŞ sayılır. Durum değişince Flask
uygulamasındaki /api/kamera_guncelle adresine gönderilir.

Kullanım:
    python kamera_izle.py --kaynak video.mp4 --sec 1 2 3   (bölgeleri fareyle seç)
    python kamera_izle.py --kaynak video.mp4 --dongu       (izlemeyi başlat)
    python kamera_izle.py --kaynak 0                       (bilgisayar kamerası)
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

import cv2

BOS = "BOŞ"
CALISIYOR = "ÇALIŞIYOR"

VARSAYILAN_SUNUCU = "http://127.0.0.1:5000"
VARSAYILAN_BOLGELER = "bolgeler.json"
API_YOLU = "/api/kamera_guncelle"

PIKSEL_FARKI = 20        # Bir pikselin "değişti" sayılması için gereken fark (0-255)
HAREKET_ORANI = 0.01     # Bölgenin en az %1'i değişirse hareket var
BASLAMA_SANIYESI = 1.5   # Hareket bu kadar sürerse ÇALIŞIYOR
DURMA_SANIYESI = 5.0     # Bu kadar süre hareket yoksa BOŞ
KISA_ARA = 0.5           # Hareketteki bu kadarlık kesinti yok sayılır
YENIDEN_DENEME = 5.0     # Gönderilemeyen durum kaç saniyede bir tekrar denenir
EN_BUYUK_BOYUT = (960, 640)  # Daha büyük görüntüler buna sığacak kadar küçültülür (genişlik, yükseklik)


class MakineIzleyici:
    """Tek bir makinenin bölgesini izler ve durumuna karar verir."""

    def __init__(self, machine_id, bolge, hareket_orani=HAREKET_ORANI,
                 baslama=BASLAMA_SANIYESI, durma=DURMA_SANIYESI):
        self.machine_id = machine_id
        self.bolge = bolge
        self.hareket_orani = hareket_orani
        self.baslama = baslama
        self.durma = durma
        self.durum = BOS
        self.oran = 0.0
        self._onceki = None
        self._hareket_basi = None
        self._son_hareket = None

    def onceki_kareyi_unut(self):
        """Video başa sarınca oluşan ani farkın hareket sayılmasını önler."""
        self._onceki = None

    def isle(self, kare, simdi):
        """Yeni kareyi değerlendirir ve makinenin güncel durumunu döndürür."""
        x, y, g, yuk = self.bolge
        gri = cv2.cvtColor(kare[y:y + yuk, x:x + g], cv2.COLOR_BGR2GRAY)
        gri = cv2.GaussianBlur(gri, (5, 5), 0)

        if self._onceki is None:
            self.oran = 0.0
        else:
            fark = cv2.absdiff(self._onceki, gri)
            self.oran = float((fark > PIKSEL_FARKI).mean())
        self._onceki = gri

        if self.oran >= self.hareket_orani:
            if self._hareket_basi is None:
                self._hareket_basi = simdi
            self._son_hareket = simdi
        elif self._son_hareket is not None and simdi - self._son_hareket > KISA_ARA:
            self._hareket_basi = None

        if self.durum == BOS:
            if self._hareket_basi is not None and simdi - self._hareket_basi >= self.baslama:
                self.durum = CALISIYOR
        elif simdi - self._son_hareket >= self.durma:
            self.durum = BOS
        return self.durum


class DurumGonderici:
    """Değişen durumları sunucuya bildirir, başarısız olanı yeniden dener."""

    def __init__(self, sunucu, api_anahtari=None):
        self.adres = sunucu.rstrip("/") + API_YOLU
        self.api_anahtari = api_anahtari
        self._gonderilen = {}
        self._sonraki_deneme = 0.0

    def guncelle(self, durumlar):
        """Sunucunun bilmediği durumları gönderir."""
        if time.monotonic() < self._sonraki_deneme:
            return
        for machine_id, durum in durumlar.items():
            if self._gonderilen.get(machine_id) == durum:
                continue
            if not self._gonder(machine_id, durum):
                self._sonraki_deneme = time.monotonic() + YENIDEN_DENEME
                return
            self._gonderilen[machine_id] = durum

    def _gonder(self, machine_id, durum):
        basliklar = {"Content-Type": "application/json"}
        if self.api_anahtari:
            basliklar["X-API-Key"] = self.api_anahtari
        veri = json.dumps({"machine_id": machine_id, "durum": durum}).encode("utf-8")
        istek = urllib.request.Request(self.adres, data=veri, headers=basliklar, method="POST")
        try:
            with urllib.request.urlopen(istek, timeout=3):
                pass
        except urllib.error.HTTPError as hata:
            mesaj = hata.read().decode("utf-8", "replace")
            print(f"Makine #{machine_id} gönderilemedi ({hata.code}): {mesaj}")
            return False
        except OSError as hata:
            print(f"Sunucuya ulaşılamadı, tekrar denenecek: {hata}")
            return False
        print(f"Makine #{machine_id} -> {durum}")
        return True


def kare_oku(yakalayici):
    """Sıradaki kareyi okur, büyükse oranını koruyarak küçültür."""
    var, kare = yakalayici.read()
    if not var:
        return False, None
    oran = min(EN_BUYUK_BOYUT[0] / kare.shape[1], EN_BUYUK_BOYUT[1] / kare.shape[0])
    if oran < 1:
        kare = cv2.resize(kare, None, fx=oran, fy=oran, interpolation=cv2.INTER_AREA)
    return True, kare


def bolgeleri_yukle(dosya):
    """{"1": [x, y, genişlik, yükseklik]} biçimindeki dosyayı okur."""
    with open(dosya, encoding="utf-8") as f:
        ham = json.load(f)
    return {int(machine_id): tuple(int(d) for d in bolge) for machine_id, bolge in ham.items()}


def bolgeleri_kaydet(dosya, bolgeler):
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump({str(m): list(b) for m, b in bolgeler.items()}, f, indent=2)


def bolgeleri_dogrula(bolgeler, kare):
    """Bölgelerin görüntünün içinde kaldığını denetler."""
    yukseklik, genislik = kare.shape[:2]
    for machine_id, (x, y, g, yuk) in bolgeler.items():
        if x < 0 or y < 0 or g <= 0 or yuk <= 0 or x + g > genislik or y + yuk > yukseklik:
            raise ValueError(
                f"Makine #{machine_id} bölgesi görüntünün dışında ({genislik}x{yukseklik}). "
                "Bölgeleri --sec ile yeniden seç."
            )


def bolgeleri_sec(kare, machine_idler):
    """Her makine için fareyle dikdörtgen seçtirir."""
    bolgeler = {}
    for machine_id in machine_idler:
        pencere = f"Makine {machine_id}: fareyle sec, ENTER'a bas"
        bolge = cv2.selectROI(pencere, kare, showCrosshair=False)
        cv2.destroyWindow(pencere)
        if bolge[2] == 0 or bolge[3] == 0:
            sys.exit(f"Makine #{machine_id} için bölge seçilmedi, kayıt yapılmadı.")
        bolgeler[machine_id] = tuple(int(d) for d in bolge)
    return bolgeler


def ekrana_ciz(kare, izleyiciler):
    # OpenCV'nin yazı tipi Türkçe karakterleri çizemediği için ASCII yazılır.
    for izleyici in izleyiciler:
        x, y, g, yuk = izleyici.bolge
        calisiyor = izleyici.durum == CALISIYOR
        renk = (0, 0, 255) if calisiyor else (0, 200, 0)
        yazi = f"#{izleyici.machine_id} {'CALISIYOR' if calisiyor else 'BOS'}"
        cv2.rectangle(kare, (x, y), (x + g, y + yuk), renk, 2)
        cv2.putText(kare, yazi, (x, max(y - 8, 16)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, renk, 2)


def izle(yakalayici, izleyiciler, gonderici, dosya_mi, dongu=False, goster=True):
    """Görüntü bitene veya q tuşuna basılana kadar makineleri izler."""
    fps = yakalayici.get(cv2.CAP_PROP_FPS)
    if not 1 <= fps <= 240:
        fps = 25.0
    baslangic = time.monotonic()
    kare_no = 0
    bu_turda_kare = 0

    while True:
        var, kare = kare_oku(yakalayici)
        if not var:
            if not (dosya_mi and dongu and bu_turda_kare):
                break
            yakalayici.set(cv2.CAP_PROP_POS_FRAMES, 0)
            bu_turda_kare = 0
            for izleyici in izleyiciler:
                izleyici.onceki_kareyi_unut()
            continue

        # Videoda süre kare sayısından, canlı kamerada saatten hesaplanır.
        simdi = kare_no / fps if dosya_mi else time.monotonic() - baslangic
        kare_no += 1
        bu_turda_kare += 1

        durumlar = {i.machine_id: i.isle(kare, simdi) for i in izleyiciler}
        gonderici.guncelle(durumlar)

        if goster:
            ekrana_ciz(kare, izleyiciler)
            cv2.imshow("Camasirhane kamerasi (cikis: q)", kare)
            bekleme = 1
            if dosya_mi:
                gecikme = baslangic + kare_no / fps - time.monotonic()
                bekleme = max(1, int(gecikme * 1000))
            if cv2.waitKey(bekleme) & 0xFF == ord("q"):
                break
        elif dosya_mi:
            # Pencere yokken de video gerçek hızında oynatılır.
            time.sleep(max(0.0, baslangic + kare_no / fps - time.monotonic()))


def main():
    parser = argparse.ArgumentParser(description="Makineleri görüntüden izler.")
    parser.add_argument("--kaynak", required=True, help="Video dosyası veya kamera numarası (0)")
    parser.add_argument("--bolgeler", default=VARSAYILAN_BOLGELER, help="Bölge dosyası")
    parser.add_argument("--sec", nargs="+", type=int, metavar="ID",
                        help="Bu makinelerin bölgelerini fareyle seçip kaydeder")
    parser.add_argument("--sunucu", default=VARSAYILAN_SUNUCU, help="Flask adresi")
    parser.add_argument("--durma", type=float, default=DURMA_SANIYESI,
                        help="Kaç saniye hareketsizlikten sonra BOŞ sayılacağı")
    parser.add_argument("--dongu", action="store_true", help="Video bitince başa sarar")
    parser.add_argument("--penceresiz", action="store_true", help="Görüntü penceresi açmaz")
    args = parser.parse_args()

    dosya_mi = not args.kaynak.isdigit()
    yakalayici = cv2.VideoCapture(args.kaynak if dosya_mi else int(args.kaynak))
    try:
        var, ilk_kare = kare_oku(yakalayici)
        if not var:
            sys.exit(f"Görüntü açılamadı: {args.kaynak}")

        if args.sec:
            bolgeleri_kaydet(args.bolgeler, bolgeleri_sec(ilk_kare, args.sec))
            print(f"Bölgeler kaydedildi: {args.bolgeler}")
            return

        try:
            bolgeler = bolgeleri_yukle(args.bolgeler)
            bolgeleri_dogrula(bolgeler, ilk_kare)
        except FileNotFoundError:
            sys.exit(f"{args.bolgeler} bulunamadı. Önce --sec ile bölgeleri seç.")
        except ValueError as hata:
            sys.exit(f"Bölge dosyası geçersiz: {hata}")

        if dosya_mi:
            yakalayici.set(cv2.CAP_PROP_POS_FRAMES, 0)
        izleyiciler = [MakineIzleyici(m, b, durma=args.durma) for m, b in bolgeler.items()]
        gonderici = DurumGonderici(args.sunucu, os.environ.get("CAMERA_API_KEY"))
        izle(yakalayici, izleyiciler, gonderici, dosya_mi, args.dongu, not args.penceresiz)
    except KeyboardInterrupt:
        pass
    finally:
        yakalayici.release()
        if not args.penceresiz:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

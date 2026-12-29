"""Kamera betiğini denemek için dört makineli örnek video üretir (Faz 4).

ornek_video.mp4 ve ona uygun bolgeler.json dosyasını oluşturur.
"""

import math

import cv2
import numpy as np

from kamera_izle import bolgeleri_kaydet

FPS = 20
SURE = 30
GENISLIK, YUKSEKLIK = 960, 360

# Makine numarası -> tamburun döndüğü saniye aralığı (None: hep duruyor)
CALISMA = {1: (0, 30), 2: None, 3: (5, 15), 4: (12, 30)}


def kare_uret(saniye):
    kare = np.full((YUKSEKLIK, GENISLIK, 3), 215, np.uint8)
    for sira, (machine_id, aralik) in enumerate(CALISMA.items()):
        x = 20 + sira * 235
        cv2.rectangle(kare, (x, 50), (x + 215, 330), (250, 250, 250), -1)
        cv2.rectangle(kare, (x, 50), (x + 215, 330), (140, 140, 140), 2)
        cv2.putText(kare, f"Makine {machine_id}", (x + 55, 85),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (60, 60, 60), 2)
        merkez = (x + 107, 210)
        cv2.circle(kare, merkez, 85, (120, 120, 120), -1)
        cv2.circle(kare, merkez, 72, (70, 50, 40), -1)
        donuyor = aralik is not None and aralik[0] <= saniye < aralik[1]
        aci = saniye * 5 if donuyor else 0
        for i, renk in enumerate([(60, 60, 220), (220, 160, 40), (60, 200, 220)]):
            a = aci + i * 2 * math.pi / 3
            nokta = (int(merkez[0] + 40 * math.cos(a)), int(merkez[1] + 40 * math.sin(a)))
            cv2.circle(kare, nokta, 22, renk, -1)
    return kare


def main():
    video = cv2.VideoWriter("ornek_video.mp4", cv2.VideoWriter_fourcc(*"mp4v"),
                            FPS, (GENISLIK, YUKSEKLIK))
    for no in range(FPS * SURE):
        video.write(kare_uret(no / FPS))
    video.release()
    bolgeleri_kaydet("bolgeler.json", {
        m: (20 + sira * 235 + 22, 125, 170, 170) for sira, m in enumerate(CALISMA)
    })
    print("ornek_video.mp4 ve bolgeler.json oluşturuldu.")


if __name__ == "__main__":
    main()

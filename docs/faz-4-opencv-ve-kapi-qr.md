# Faz 4 — OpenCV Görüntü İşleme ve Kapı QR

**Dal:** `feature/opencv-qr`  
**Sorumlu:** 3. Üye — Edanur İnan (`25019909018`)  
**Kapsam:** Kapı QR üretim betiği (`kapi_qr_uret.py`) ve OpenCV hareket algılama / `/api/kamera_guncelle` entegrasyonu

---

## Faz 4 To-Do Listesi

> **Takip Kuralı:** Bir görev tamamlandığında bu dosyadaki ilgili satır `[x]` yapılır ve kısa kanıt notuyla commit'lenir.

- [x] Kapı QR üretim betiğinin (`kapi_qr_uret.py`, `/kapi_qr_okut` bağlantısı) eklenmesi (`origin/feature/opencv-qr`, commit `410ba25`).
- [x] OpenCV hareket algılama betiğinin (`kamera_ai.py`) eklenmesi ve `/api/kamera_guncelle` (`machine_id` JSON int `1–40`, `durum`: `BOŞ` | `ÇALIŞIYOR`) entegrasyonu. (dosya adı `kamera_izle.py` oldu, commit `b0bddf1`)
- [x] `CAMERA_API_KEY` aktif edildiğinde `X-API-Key` başlık desteğinin kamera istemcisine eklenmesi. (commit `b0bddf1`)
- [x] `feature/opencv-qr` dalının güncel `main` (`c5b367a`) ile eşitlenmesi ve PR açılması.
- [ ] Gerçek kamera ve kapı QR ile uçtan uca check-in / canlı durum testi.

---

## Notlar (Son Salt-Okunur Denetim — `410ba25`)
- `kapi_qr_uret.py`, backend'deki `/kapi_qr_okut` endpoint'iyle uyumlu çalışacak şekilde parametresiz URL üretiyor.
- Oturumsuz taramada `/kapi_qr_okut` giriş ekranını açar; öğrenci 10 dakika içinde giriş yaparsa onay kendiliğinden tamamlanır (`tests/test_entegrasyon.py`).

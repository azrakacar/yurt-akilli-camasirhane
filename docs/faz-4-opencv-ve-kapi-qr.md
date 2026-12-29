# Faz 4 — OpenCV Görüntü İşleme ve Kapı QR

**Dal:** `feature/opencv-qr`  
**Sorumlu:** 3. Üye — Edanur İnan (`25019909018`)  
**Kapsam:** Kapı QR üretim betiği (`kapi_qr_uret.py`) ve OpenCV hareket algılama / `/api/kamera_guncelle` entegrasyonu

---

## Faz 4 To-Do Listesi

> **Takip Kuralı:** Bir görev tamamlandığında bu dosyadaki ilgili satır `[x]` yapılır ve kısa kanıt notuyla commit'lenir.

- [x] Kapı QR üretim betiğinin (`kapi_qr_uret.py`, `/kapi_qr_okut` bağlantısı) eklenmesi (`origin/feature/opencv-qr`, commit `410ba25`).
- [ ] OpenCV hareket algılama betiğinin (`kamera_ai.py`) eklenmesi ve `/api/kamera_guncelle` (`machine_id` JSON int `1–40`, `durum`: `BOŞ` | `ÇALIŞIYOR`) entegrasyonu.
- [ ] `CAMERA_API_KEY` aktif edildiğinde `X-API-Key` başlık desteğinin kamera istemcisine eklenmesi.
- [ ] `feature/opencv-qr` dalının güncel `main` (`c5b367a`) ile eşitlenmesi ve PR açılması.
- [ ] Gerçek kamera ve kapı QR ile uçtan uca check-in / canlı durum testi.

---

## Notlar (Son Salt-Okunur Denetim — `410ba25`)
- `kapi_qr_uret.py`, backend'deki `/kapi_qr_okut` endpoint'iyle uyumlu çalışacak şekilde parametresiz URL üretiyor.
- Oturumsuz tarayıcı taramasında `/kapi_qr_okut` şu an `/` giriş ekranına `302` yönlendirir; giriş sonrası check-in akışı Faz 3–5 entegrasyonunda doğrulanacaktır.

# Faz 3 — Frontend ve Arayüz Geliştirme

**Dal:** `feature/frontend-ui`  
**Sorumlu:** 2. Üye — Rabia Sindirir (`25019909034`)  
**Kapsam:** HTML5 + Bootstrap 5 ekranları ve backend endpoint entegrasyonu

---

## Faz 3 To-Do Listesi

> **Takip Kuralı:** Bir görev tamamlandığında bu dosyadaki ilgili satır `[x]` yapılır ve kısa kanıt notuyla commit'lenir.

- [x] Taslak arayüz şablonlarının (`templates/index.html`, `templates/panel.html`) oluşturulması (`origin/feature/frontend-ui`, commit `efb9b6f`).
- [ ] Üyelik/oturum formlarının ve çağrılarının `/kayit`, `/giris`, `/cikis` (`ad_soyad`, `oda_no`, `sifre`) ile bağlanması.
- [ ] Makine listesi ve uygunluk görünümünün `/api/makineler` ve `/api/dolu_saatler` (`Makine #1` – `Makine #40`) ile bağlanması.
- [ ] Kota ve saat kurallarının backend sözleşmesiyle hizalanması (aylık `4` / günlük `2` / `2` gün ara; `09:00`–`21:00` 2 saatlik dilimler).
- [ ] Randevu alma, iptal, randevularım ve QR ekranlarının `/randevu_al`, `/randevu_iptal`, `/api/randevularim`, `/qr/<id>.png`, `/qr_onayla` ile bağlanması.
- [ ] `feature/frontend-ui` dalının güncel `main` ile eşitlenmesi ve PR açılması.

---

## Notlar (Son Salt-Okunur Denetim — `efb9b6f`)
- Mevcut `templates/index.html` (+550) ve `templates/panel.html` (+1817) statik mockup/JS state içeriyor; gerçek `fetch`/form bağlantısı henüz yapılmadı.
- Arayüzdeki taslak kurallar (`Kişi Başı Max 2 Hak`, `1. Hafta aktif`, `14:00 - 14:45`, `Makine #1–#4`) entegrasyon sırasında backend sözleşmesiyle (`40` makine, aylık `4` / günlük `2` / `2` gün ara, `09:00`–`21:00`) hizalanmalıdır.

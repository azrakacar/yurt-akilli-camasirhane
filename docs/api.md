# API Sözleşmesi

Başarılı JSON yanıtları `{"ok": true, ...}`, hatalı JSON yanıtları `{"ok": false, "hata": "..."}` biçimindedir.

| Yöntem | Uç Nokta | Yetki | Girdi / Payload | Başlıca Yanıt / Kodlar |
| --- | --- | --- | --- | --- |
| `POST` | `/kayit` | Açık | `{"ad_soyad":"...","oda_no":"304","sifre":"1234"}` *(min 4)* | `201`: `kullanici` (`sifre_hash` dönmez); `400` / `409` |
| `POST` | `/giris` | Açık | `{"oda_no":"304","sifre":"1234"}` | `200`: `kullanici` (session cookie); `400` / `401` |
| `GET/POST` | `/cikis` | Açık | — | `200`: `ok`, `mesaj` *(HTML `302` → `/`)* |
| `GET` | `/api/ben` | Korumalı | — | `200`: `kullanici`; `401` |
| `GET` | `/panel` | Korumalı | — | `200`: `kullanici`, `makine_sayisi` *(HTML `302` / JSON `401`)* |
| `GET` | `/api/health` | Açık | — | `200`: `ok`, `makine_sayisi`, `allow_past_booking` |
| `GET` | `/api/makineler` | Açık | — | `200`: `makine_sayisi`, `makineler[]` (`id`, `ad`, `kamera_durumu`) |
| `GET` | `/api/makineler/<id>` | Açık | path `machine_id` | `200`: `makine`; `404` |
| `GET` | `/api/dolu_saatler` | Açık | query `tarih=YYYY-AA-GG`, opsiyonel `saat=HH:MM` | `200`: `makineler[]`, `dolu_slotlar`, `saat_sayilari`, `yogunluk_ozeti`, `uygun_makineler`, `dolu_makineler`; `400` |
| `GET` | `/api/randevularim` | Korumalı | opsiyonel query `tarih=YYYY-AA-GG` | `200`: `randevular[]` (`qr_icerik` dahil), `kota`; `400` / `401` |
| `POST` | `/randevu_al` | Korumalı | `{"machine_id":1,"tarih":"YYYY-AA-GG","saat":"11:00"}` | `201`: `randevu` (`qr_icerik` dahil); `400` / `401` / `409` |
| `POST` | `/randevu_iptal` *(veya `/randevu_iptal/<id>`)* | Korumalı | `{"randevu_id":1}` *(veya URL path)* | `200`: `ok`, `mesaj`; `400` / `401` / `403` / `404` / `409` |
| `GET` | `/qr/<id>.png` | Korumalı | path `randevu_id` | `200`: `image/png`; `401` / `403` / `404` / `500` |
| `POST` | `/qr_onayla` | Korumalı | `{"randevu_id":1}` *(veya `RANDEVU_ID:1\|...`)* | `200`: `randevu`; `400` / `401` / `403` / `404` / `409` |
| `GET/POST` | `/kapi_qr_okut` | Korumalı | opsiyonel `randevu_id` veya `qr` | `200`: `randevu`; `401` *(HTML `302` → `/`)* / `403` / `404` / `409` |
| `POST` | `/yonetici/giris` | Açık | form `sifre` | HTML `302` → `/yonetici` |
| `GET` | `/yonetici` | Yönetici | — | HTML yönetici paneli |
| `GET` | `/yonetici/qr/<kod>` | Yönetici | öğrencinin QR kodundaki imzalı kod | HTML onay veya uyarı ekranı; `400` / `404` / `409` |
| `GET` | `/api/yonetici/randevular` | Yönetici | query `tarih=YYYY-AA-GG` | `200`: `randevular[]`; `400` / `401` |
| `POST` | `/api/kamera_guncelle` | Opsiyonel `X-API-Key` | `{"machine_id":40,"durum":"ÇALIŞIYOR"}` | `200`: `machine_id`, `yeni_durum`, `ad`; `400` / `401` / `404` |

`/kapi_qr_okut` tarayıcıda açıldığında JSON yerine tam ekran onay veya uyarı sayfası (`templates/qr_sonuc.html`) gösterir.

`qr_icerik` alanının biçimi: `RANDEVU_ID:<id>|USER:<user_id>|MAKINE:<machine_id>|<YYYY-AA-GG HH:MM>`

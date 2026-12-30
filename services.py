from datetime import datetime, timedelta
import sqlite3

from config import (
    ACTIVE_APPOINTMENT_STATUSES,
    ALLOW_PAST_BOOKING,
    CHECKIN_TIMEOUT_MINUTES,
    DAILY_LIMIT,
    EN_UZUN_YIKAMA_DAKIKA,
    MIN_DAYS_BETWEEN_DATES,
    MONTHLY_LIMIT,
    QR_ERKEN_DAKIKA,
    QUOTA_COUNTED_STATUSES,
    RANDEVU_SURESI_DAKIKA,
    VALID_MACHINE_STATUSES,
    YIKAMA_DURMA_DAKIKA,
    YIKAMA_GOSTERIM_DAKIKA,
    YIKAMA_SURESI_DAKIKA,
    ZAMAN_DILIMLERI,
    simdi as turkiye_saati,
)
from db import get_db

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"
DATE_FMT = "%Y-%m-%d"


def _now(now=None):
    return now if now is not None else turkiye_saati()


def parse_tarih(tarih_str):
    """YYYY-AA-GG formatını doğrular ve date nesnesi döndürür."""
    return datetime.strptime(str(tarih_str).strip(), DATE_FMT).date()


def parse_randevu_id(raw_value):
    """Sayısal id veya 'RANDEVU_ID:12|USER:...' metninden randevu id çıkarır."""
    if raw_value is None:
        return 0
    temiz = str(raw_value).strip()
    if not temiz:
        return 0
    if "RANDEVU_ID:" in temiz:
        temiz = temiz.split("RANDEVU_ID:", 1)[1].split("|", 1)[0].strip()
    try:
        parsed = int(temiz)
    except ValueError:
        return 0
    return parsed if parsed > 0 else 0


def qr_icerigi_olustur(randevu):
    """3. üyenin QR standardı ile uyumlu randevu QR metnini üretir."""
    return (
        f"RANDEVU_ID:{randevu['id']}|USER:{randevu['user_id']}|"
        f"MAKINE:{randevu['machine_id']}|{randevu['tarih']} {randevu['saat']}"
    )


def zaman_uygun_mu(tarih_str, saat_str, now=None, allow_past=None):
    """Tarih/saat formatını ve tek noktadan ALLOW_PAST_BOOKING kuralını denetler."""
    try:
        secili_tarih = parse_tarih(tarih_str)
    except ValueError:
        return False, "Geçersiz tarih formatı (YYYY-AA-GG olmalı)."

    if saat_str not in ZAMAN_DILIMLERI:
        return False, "Geçersiz saat dilimi seçildi."

    effective_allow_past = ALLOW_PAST_BOOKING if allow_past is None else bool(allow_past)
    if effective_allow_past:
        return True, "Uygun"

    simdi = _now(now)
    bugun = simdi.date()
    if secili_tarih < bugun:
        return False, "Geçmiş bir tarihe randevu alamazsınız."

    if secili_tarih == bugun:
        slot_zamani = datetime.strptime(f"{tarih_str} {saat_str}", "%Y-%m-%d %H:%M")
        if slot_zamani <= simdi:
            return False, "Bugün için geçmiş bir saat dilimine randevu alamazsınız."

    return True, "Uygun"


def suresi_dolan_randevulari_iptal_et(conn, now=None, timeout_minutes=CHECKIN_TIMEOUT_MINUTES):
    """Süresi geçen BEKLİYOR randevularını iptal eder, süresi biten onaylı randevuları tamamlar."""
    sinir_zaman = (_now(now) - timedelta(minutes=timeout_minutes)).strftime("%Y-%m-%d %H:%M")
    cur = conn.execute(
        """
        UPDATE appointments
        SET durum = 'İPTAL (SÜRE DOLDU)'
        WHERE durum = 'BEKLİYOR' AND tarih || ' ' || saat <= ?
        """,
        (sinir_zaman,),
    )
    bitis_siniri = (_now(now) - timedelta(minutes=RANDEVU_SURESI_DAKIKA)).strftime("%Y-%m-%d %H:%M")
    conn.execute(
        """
        UPDATE appointments
        SET durum = 'TAMAMLANDI'
        WHERE durum = 'AKTİF (QR ONAYLI)' AND tarih || ' ' || saat <= ?
        """,
        (bitis_siniri,),
    )
    return cur.rowcount


def kota_ve_cakisma_kontrol(conn, user_id, machine_id, tarih_str, saat_str, now=None, allow_past=None):
    """Geçmiş tarih/saat, makine varlığı, slot çakışması ve user_id kota/boşluk kurallarını denetler."""
    zaman_ok, zaman_mesaj = zaman_uygun_mu(tarih_str, saat_str, now=now, allow_past=allow_past)
    if not zaman_ok:
        return False, zaman_mesaj, 400

    secili_tarih = parse_tarih(tarih_str)

    makine = conn.execute("SELECT id, ad FROM machines WHERE id = ?", (machine_id,)).fetchone()
    if not makine:
        return False, "Geçersiz makine seçimi.", 400

    active_placeholders = ",".join("?" for _ in ACTIVE_APPOINTMENT_STATUSES)
    cakisma = conn.execute(
        f"""
        SELECT id FROM appointments
        WHERE machine_id = ? AND tarih = ? AND saat = ?
          AND durum IN ({active_placeholders})
        """,
        (machine_id, tarih_str, saat_str, *ACTIVE_APPOINTMENT_STATUSES),
    ).fetchone()
    if cakisma:
        return False, "Seçilen makine ve saat dilimi dolu.", 409

    quota_placeholders = ",".join("?" for _ in QUOTA_COUNTED_STATUSES)
    mevcut_randevular = conn.execute(
        f"""
        SELECT id, tarih, saat, durum FROM appointments
        WHERE user_id = ? AND durum IN ({quota_placeholders})
        """,
        (user_id, *QUOTA_COUNTED_STATUSES),
    ).fetchall()

    aylik_sayi = sum(1 for r in mevcut_randevular if r["tarih"][:7] == tarih_str[:7])
    if aylik_sayi >= MONTHLY_LIMIT:
        return False, f"Aylık maksimum {MONTHLY_LIMIT} randevu kotanız doldu.", 400

    gunluk_sayi = sum(1 for r in mevcut_randevular if r["tarih"] == tarih_str)
    if gunluk_sayi >= DAILY_LIMIT:
        return False, f"Aynı gün için maksimum {DAILY_LIMIT} randevu alabilirsiniz.", 400

    for r in mevcut_randevular:
        if r["tarih"] != tarih_str:
            kayit_tarihi = parse_tarih(r["tarih"])
            if abs((secili_tarih - kayit_tarihi).days) < MIN_DAYS_BETWEEN_DATES:
                return (
                    False,
                    f"Farklı günlerdeki randevular arasında en az {MIN_DAYS_BETWEEN_DATES} gün ara olmalıdır.",
                    400,
                )

    return True, "Uygun", 200


def kullanici_kota_ozeti(conn, user_id, tarih_str=None, now=None):
    """Kullanıcının aylık/günlük kota kullanım ve kalan hak özetini döndürür."""
    hedef_tarih = tarih_str or _now(now).strftime(DATE_FMT)
    quota_placeholders = ",".join("?" for _ in QUOTA_COUNTED_STATUSES)
    kayitlar = conn.execute(
        f"""
        SELECT tarih FROM appointments
        WHERE user_id = ? AND durum IN ({quota_placeholders})
        """,
        (user_id, *QUOTA_COUNTED_STATUSES),
    ).fetchall()

    aylik_kullanilan = sum(1 for r in kayitlar if r["tarih"][:7] == hedef_tarih[:7])
    gunluk_kullanilan = sum(1 for r in kayitlar if r["tarih"] == hedef_tarih)
    return {
        "tarih": hedef_tarih,
        "ay": hedef_tarih[:7],
        "aylik_limit": MONTHLY_LIMIT,
        "aylik_kullanilan": aylik_kullanilan,
        "aylik_kalan": max(0, MONTHLY_LIMIT - aylik_kullanilan),
        "gunluk_limit": DAILY_LIMIT,
        "gunluk_kullanilan": gunluk_kullanilan,
        "gunluk_kalan": max(0, DAILY_LIMIT - gunluk_kullanilan),
        "min_gun_ara": MIN_DAYS_BETWEEN_DATES,
    }


def randevu_olustur(db_path, user_id, machine_id, tarih_str, saat_str, now=None, allow_past=None):
    """BEGIN IMMEDIATE ile atomik olarak çakışma/kota kontrolü yapıp randevu oluşturur."""
    simdi = _now(now)
    conn = get_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        suresi_dolan_randevulari_iptal_et(conn, now=simdi)

        uygun, mesaj, status_code = kota_ve_cakisma_kontrol(
            conn,
            user_id=user_id,
            machine_id=machine_id,
            tarih_str=tarih_str,
            saat_str=saat_str,
            now=simdi,
            allow_past=allow_past,
        )
        if not uygun:
            conn.execute("ROLLBACK;")
            return False, mesaj, status_code, None

        olusturma_zamani = simdi.strftime(DATETIME_FMT)
        cur = conn.execute(
            """
            INSERT INTO appointments (user_id, machine_id, tarih, saat, durum, olusturma_zamani)
            VALUES (?, ?, ?, ?, 'BEKLİYOR', ?)
            """,
            (user_id, machine_id, tarih_str, saat_str, olusturma_zamani),
        )
        randevu_id = cur.lastrowid
        randevu = conn.execute(
            """
            SELECT a.id, a.user_id, a.machine_id, m.ad AS makine_adi,
                   a.tarih, a.saat, a.durum, a.olusturma_zamani
            FROM appointments a
            JOIN machines m ON a.machine_id = m.id
            WHERE a.id = ?
            """,
            (randevu_id,),
        ).fetchone()
        conn.execute("COMMIT;")

        sonuc = dict(randevu)
        sonuc["qr_icerik"] = qr_icerigi_olustur(sonuc)
        return (
            True,
            f"Randevunuz oluşturuldu. Saat {saat_str} itibarıyla {CHECKIN_TIMEOUT_MINUTES} dakika içinde QR okutmazsanız iptal olur.",
            201,
            sonuc,
        )
    except sqlite3.IntegrityError:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        return (
            False,
            "Bu makine ve saat dilimi az önce başka bir kullanıcı tarafından alındı.",
            409,
            None,
        )
    finally:
        conn.close()


def randevu_iptal_et(db_path, randevu_id, user_id, now=None):
    """Yalnızca randevu sahibinin BEKLİYOR durumundaki randevusunu atomik olarak iptal eder."""
    conn = get_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        suresi_dolan_randevulari_iptal_et(conn, now=now)

        randevu = conn.execute(
            "SELECT id, user_id, durum FROM appointments WHERE id = ?",
            (randevu_id,),
        ).fetchone()
        if not randevu:
            conn.execute("ROLLBACK;")
            return False, "Randevu bulunamadı.", 404

        if randevu["user_id"] != user_id:
            conn.execute("ROLLBACK;")
            return False, "Bu randevuyu iptal etme yetkiniz yok.", 403

        if randevu["durum"] != "BEKLİYOR":
            conn.execute("ROLLBACK;")
            return (
                False,
                f"'{randevu['durum']}' durumundaki randevu bu adımdan iptal edilemez.",
                409,
            )

        conn.execute(
            "UPDATE appointments SET durum = 'İPTAL EDİLDİ' WHERE id = ? AND user_id = ?",
            (randevu_id, user_id),
        )
        conn.execute("COMMIT;")
        return True, "Randevunuz iptal edildi.", 200
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def randevu_qr_onayla(db_path, randevu_id, user_id, now=None, erken_dakika=QR_ERKEN_DAKIKA):
    """Sahiplik ve 15 dk kuralını denetleyerek BEKLİYOR randevuyu AKTİF (QR ONAYLI) yapar."""
    conn = get_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        suresi_dolan_randevulari_iptal_et(conn, now=now)

        randevu = conn.execute(
            "SELECT id, user_id, machine_id, tarih, saat, durum, olusturma_zamani FROM appointments WHERE id = ?",
            (randevu_id,),
        ).fetchone()
        if not randevu:
            conn.execute("ROLLBACK;")
            return False, "Randevu bulunamadı.", 404, None

        if randevu["user_id"] != user_id:
            conn.execute("ROLLBACK;")
            return False, "Bu randevu için QR onay yetkiniz yok.", 403, None

        if randevu["durum"] == "AKTİF (QR ONAYLI)":
            conn.execute("COMMIT;")
            return True, "Randevu zaten QR onaylı durumda.", 200, dict(randevu)

        if randevu["durum"] != "BEKLİYOR":
            conn.execute("ROLLBACK;")
            return (
                False,
                f"Randevu durumu '{randevu['durum']}' olduğu için QR check-in yapılamaz.",
                409,
                dict(randevu),
            )

        randevu_zamani = datetime.strptime(f"{randevu['tarih']} {randevu['saat']}", "%Y-%m-%d %H:%M")
        acilis = randevu_zamani - timedelta(minutes=erken_dakika)
        if _now(now) < acilis:
            conn.execute("ROLLBACK;")
            return (
                False,
                f"QR onayı henüz açılmadı. {acilis:%d.%m.%Y %H:%M} itibarıyla okutabilirsiniz.",
                409,
                dict(randevu),
            )

        conn.execute(
            "UPDATE appointments SET durum = 'AKTİF (QR ONAYLI)' WHERE id = ?",
            (randevu_id,),
        )
        # Makine onaydan önce çalıştırıldıysa kamera yeni bildirim göndermez, sayım burada başlar
        makine = conn.execute(
            "SELECT kamera_durumu FROM machines WHERE id = ?", (randevu["machine_id"],)
        ).fetchone()
        if makine["kamera_durumu"] == "ÇALIŞIYOR" and randevu_zamani <= _now(now):
            _yikamayi_guncelle(conn, randevu["machine_id"], "ÇALIŞIYOR", _now(now))
        guncel = conn.execute(
            "SELECT id, user_id, machine_id, tarih, saat, durum, olusturma_zamani FROM appointments WHERE id = ?",
            (randevu_id,),
        ).fetchone()
        conn.execute("COMMIT;")
        return (
            True,
            "QR check-in onaylandı. Randevunuz artık AKTİF (QR ONAYLI).",
            200,
            dict(guncel),
        )
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def gunluk_uygunluk_ve_yogunluk(conn, tarih_str, saat_str=None, now=None):
    """Seçilen tarih (ve opsiyonel saat) için 40 makinenin uygun/dolu durumunu hesaplar."""
    parse_tarih(tarih_str)
    if saat_str is not None and saat_str != "" and saat_str not in ZAMAN_DILIMLERI:
        raise ValueError("Geçersiz saat dilimi seçildi.")

    makineler_raw = conn.execute(
        "SELECT id, ad, kamera_durumu FROM machines ORDER BY id ASC"
    ).fetchall()
    makine_sayisi = len(makineler_raw)

    active_placeholders = ",".join("?" for _ in ACTIVE_APPOINTMENT_STATUSES)
    kayitlar = conn.execute(
        f"""
        SELECT machine_id, saat, durum
        FROM appointments
        WHERE tarih = ? AND durum IN ({active_placeholders})
        """,
        (tarih_str, *ACTIVE_APPOINTMENT_STATUSES),
    ).fetchall()

    dolu_slotlar = [
        {"machine_id": k["machine_id"], "saat": k["saat"], "durum": k["durum"]}
        for k in kayitlar
    ]
    makine_dolu_map = {m["id"]: set() for m in makineler_raw}
    saat_sayilari = {s: 0 for s in ZAMAN_DILIMLERI}

    for k in kayitlar:
        if k["machine_id"] in makine_dolu_map:
            makine_dolu_map[k["machine_id"]].add(k["saat"])
        if k["saat"] in saat_sayilari:
            saat_sayilari[k["saat"]] += 1

    makineler_durumu = []
    uygun_makineler = []
    dolu_makineler = []

    for m in makineler_raw:
        m_dolu = [s for s in ZAMAN_DILIMLERI if s in makine_dolu_map[m["id"]]]
        m_uygun = [s for s in ZAMAN_DILIMLERI if s not in makine_dolu_map[m["id"]]]
        item = {
            "id": m["id"],
            "ad": m["ad"],
            "kamera_durumu": m["kamera_durumu"],
            "dolu_saatler": m_dolu,
            "uygun_saatler": m_uygun,
        }
        if saat_str:
            is_dolu = saat_str in makine_dolu_map[m["id"]]
            item["secili_saat_durumu"] = "DOLU" if is_dolu else "UYGUN"
            if is_dolu:
                dolu_makineler.append(m["id"])
            else:
                uygun_makineler.append(m["id"])
        makineler_durumu.append(item)

    if not kayitlar:
        en_yogun_saat = None
        en_musait_saat = ZAMAN_DILIMLERI[0]
        ozet = f"{tarih_str} tarihi için tüm saat dilimleri ({makine_sayisi} makine) müsait."
    else:
        en_yogun_saat = max(ZAMAN_DILIMLERI, key=lambda s: saat_sayilari[s])
        en_musait_saat = min(ZAMAN_DILIMLERI, key=lambda s: saat_sayilari[s])
        ozet = (
            f"{tarih_str} tarihinde en yoğun saat {en_yogun_saat} "
            f"({saat_sayilari[en_yogun_saat]}/{makine_sayisi} makine), "
            f"en sakin saat {en_musait_saat} ({saat_sayilari[en_musait_saat]}/{makine_sayisi} makine)."
        )

    sonuc = {
        "tarih": tarih_str,
        "saat": saat_str or None,
        "makine_sayisi": makine_sayisi,
        "zaman_dilimleri": list(ZAMAN_DILIMLERI),
        "dolu_slotlar": dolu_slotlar,
        "saat_sayilari": saat_sayilari,
        "en_yogun_saat": en_yogun_saat,
        "en_musait_saat": en_musait_saat,
        "yogunluk_ozeti": ozet,
        "makineler": makineler_durumu,
    }
    if saat_str:
        sonuc["uygun_makineler"] = uygun_makineler
        sonuc["dolu_makineler"] = dolu_makineler
        sonuc["uygun_sayisi"] = len(uygun_makineler)
        sonuc["dolu_sayisi"] = len(dolu_makineler)
    return sonuc


def _zaman(metin):
    return datetime.strptime(metin, DATETIME_FMT) if metin else None


def _yikamayi_baslat(conn, randevu_id, simdi, dakika=YIKAMA_SURESI_DAKIKA):
    conn.execute(
        "UPDATE appointments SET yikama_baslangic = ?, yikama_bitis = ?, yikama_durma = NULL WHERE id = ?",
        (simdi.strftime(DATETIME_FMT), (simdi + timedelta(minutes=dakika)).strftime(DATETIME_FMT), randevu_id),
    )


def _yikamayi_guncelle(conn, machine_id, durum, simdi):
    """Kamera bildirimine göre makineyi kullanan öğrencinin geri sayımını başlatır veya durdurur."""
    son = conn.execute(
        """
        SELECT id, yikama_bitis, yikama_durma FROM appointments
        WHERE machine_id = ? AND yikama_baslangic IS NOT NULL
        ORDER BY yikama_baslangic DESC LIMIT 1
        """,
        (machine_id,),
    ).fetchone()

    if durum == "BOŞ":
        if son and son["yikama_durma"] is None:
            conn.execute(
                "UPDATE appointments SET yikama_durma = ? WHERE id = ?", (simdi.strftime(DATETIME_FMT), son["id"])
            )
        return

    # Saati gelmiş onaylı randevu, yoksa QR onayı açılmış ilk randevu
    aday = conn.execute(
        """
        SELECT id FROM appointments
        WHERE machine_id = ? AND durum = 'AKTİF (QR ONAYLI)' AND tarih || ' ' || saat <= ?
        ORDER BY tarih || ' ' || saat <= ? DESC, tarih, saat LIMIT 1
        """,
        (
            machine_id,
            (simdi + timedelta(minutes=RANDEVU_SURESI_DAKIKA)).strftime("%Y-%m-%d %H:%M"),
            simdi.strftime("%Y-%m-%d %H:%M"),
        ),
    ).fetchone()

    if son:
        durma = _zaman(son["yikama_durma"])
        suruyor = durma is None or simdi < durma + timedelta(minutes=YIKAMA_DURMA_DAKIKA)
        baskasi = aday is not None and aday["id"] != son["id"]
        if suruyor and not (baskasi and simdi >= _zaman(son["yikama_bitis"])):
            # Program arasındaki kısa duraklama: aynı yıkama devam ediyor
            conn.execute("UPDATE appointments SET yikama_durma = NULL WHERE id = ?", (son["id"],))
            return
    if aday:
        _yikamayi_baslat(conn, aday["id"], simdi)


def yikama_bilgisi(randevu, now=None):
    """Öğrenci ekranındaki geri sayım: başlangıç, bitiş ve makinenin durup durmadığı. Yıkama yoksa None."""
    if not randevu["yikama_baslangic"]:
        return None
    bitis, durma = _zaman(randevu["yikama_bitis"]), _zaman(randevu["yikama_durma"])
    if durma:
        bitis = min(bitis, durma + timedelta(minutes=YIKAMA_DURMA_DAKIKA))
    if _now(now) >= bitis + timedelta(minutes=YIKAMA_GOSTERIM_DAKIKA):
        return None
    return {
        "baslangic": _zaman(randevu["yikama_baslangic"]).isoformat(),
        "bitis": bitis.isoformat(),
        "durdu": durma is not None,
    }


def yikama_suresi_ayarla(db_path, randevu_id, user_id, dakika, now=None):
    """Öğrenci makinenin ekranında yazan kalan süreyi girince bitiş saatini düzeltir."""
    if not isinstance(dakika, int) or isinstance(dakika, bool) or not 1 <= dakika <= EN_UZUN_YIKAMA_DAKIKA:
        return False, f"Kalan süre 1 ile {EN_UZUN_YIKAMA_DAKIKA} dakika arasında olmalı.", 400
    simdi = _now(now)
    conn = get_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        randevu = conn.execute("SELECT * FROM appointments WHERE id = ?", (randevu_id,)).fetchone()
        hata = None
        if not randevu:
            hata = "Randevu bulunamadı.", 404
        elif randevu["user_id"] != user_id:
            hata = "Bu randevu için yetkiniz yok.", 403
        else:
            yikama = yikama_bilgisi(randevu, now=simdi)
            if yikama is None or datetime.fromisoformat(yikama["bitis"]) <= simdi:
                hata = "Bu randevuda süren bir yıkama yok.", 409
        if hata:
            conn.execute("ROLLBACK;")
            return False, *hata
        bitis = simdi + timedelta(minutes=dakika)
        conn.execute(
            "UPDATE appointments SET yikama_bitis = ? WHERE id = ?", (bitis.strftime(DATETIME_FMT), randevu_id)
        )
        conn.execute("COMMIT;")
        return True, f"Bitiş saati {bitis:%H:%M} olarak ayarlandı.", 200
    finally:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        conn.close()


def kamera_durumu_guncelle(db_path, machine_id, durum, now=None):
    """OpenCV/kamera API kontratı için makine durumunu (BOŞ/ÇALIŞIYOR) günceller."""
    if not isinstance(machine_id, int) or isinstance(machine_id, bool) or machine_id <= 0:
        return False, "Geçersiz machine_id.", 400, None

    if durum not in VALID_MACHINE_STATUSES:
        return False, "Geçersiz durum. ('BOŞ' veya 'ÇALIŞIYOR' olmalı)", 400, None

    conn = get_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        makine = conn.execute(
            "SELECT id, ad, kamera_durumu FROM machines WHERE id = ?",
            (machine_id,),
        ).fetchone()
        if not makine:
            conn.execute("ROLLBACK;")
            return False, "Makine bulunamadı.", 404, None

        conn.execute(
            "UPDATE machines SET kamera_durumu = ? WHERE id = ?",
            (durum, machine_id),
        )
        _yikamayi_guncelle(conn, machine_id, durum, _now(now))
        conn.execute("COMMIT;")
        return (
            True,
            "Makine durumu güncellendi.",
            200,
            {"machine_id": machine_id, "yeni_durum": durum, "ad": makine["ad"]},
        )
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()

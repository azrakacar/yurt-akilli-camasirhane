"use strict";

const ONAY_SURESI_DK = 15;      // config.py: CHECKIN_TIMEOUT_MINUTES
const YENILEME_MS = 5000;       // Kamera durumları bu aralıkla yenilenir
const GUN_SAYISI = 14;

const $ = (secici) => document.querySelector(secici);
const $$ = (secici) => [...document.querySelectorAll(secici)];

function ogeYap(etiket, { sinif, metin, tikla, kapali } = {}, ...cocuklar) {
  const oge = document.createElement(etiket);
  if (sinif) oge.className = sinif;
  if (metin !== undefined) oge.textContent = metin;
  if (tikla) oge.addEventListener("click", tikla);
  if (kapali) oge.disabled = true;
  oge.append(...cocuklar);
  return oge;
}

function bildir(metin, tur = "success") {
  const mesaj = ogeYap("p", { sinif: `mesaj ${tur}`, metin });
  mesaj.setAttribute("role", "status");
  $(".mesajlar").append(mesaj);
  setTimeout(() => mesaj.remove(), 5000);
}

async function api(yol, govde) {
  const secenek = { headers: { Accept: "application/json" } };
  if (govde) {
    secenek.method = "POST";
    secenek.headers["Content-Type"] = "application/json";
    secenek.body = JSON.stringify(govde);
  }
  let yanit;
  try {
    yanit = await fetch(yol, secenek);
  } catch {
    throw new Error("Sunucuya ulaşılamadı. Bağlantını kontrol et.");
  }
  if (yanit.status === 401) location.reload();
  const veri = await yanit.json();
  if (!veri.ok) throw new Error(veri.hata);
  return veri;
}

const tarihMetni = (t) =>
  `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
const okunurTarih = (metin) =>
  new Date(`${metin}T00:00`).toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });

const saatGecti = (tarih, saat) => new Date(`${tarih}T${saat}`) <= new Date();

const DURUMLAR = {
  "BEKLİYOR": ["QR bekliyor", "bekliyor"], "AKTİF (QR ONAYLI)": ["Onaylı", "aktif"],
  "TAMAMLANDI": ["Tamamlandı", ""], "İPTAL EDİLDİ": ["İptal edildi", ""], "İPTAL (SÜRE DOLDU)": ["Süre doldu", ""],
};
function durumEtiketi(durumAdi) {
  const [metin, sinif] = DURUMLAR[durumAdi] || [durumAdi, ""];
  return ogeYap("span", { sinif: `etiket ${sinif}`, metin });
}

/* ---------- Giriş ekranı ---------- */

function ekranAc(ad) {
  ["rol", "ogrenci", "yonetici"].forEach((e) => ($(`#ekran-${e}`).hidden = e !== ad));
  // Hatalı girişte sayfa yenilenince aynı ekrana dönülür.
  try { sessionStorage.setItem("ekran", ad); } catch { /* depolama kapalı olabilir */ }
}

function girisEkraniniKur() {
  $$("[data-ekran]").forEach((d) => d.addEventListener("click", () => ekranAc(d.dataset.ekran)));
  $$("[data-form]").forEach((dugme) =>
    dugme.addEventListener("click", () => {
      $$("[data-form]").forEach((d) => d.setAttribute("aria-pressed", d === dugme));
      $("#form-giris").hidden = dugme.dataset.form !== "giris";
      $("#form-kayit").hidden = dugme.dataset.form !== "kayit";
    }));
  let ekran = null;
  try { ekran = sessionStorage.getItem("ekran"); } catch { /* depolama kapalı olabilir */ }
  const mesajVar = $(".mesajlar .success, .mesajlar .danger");
  // QR okutup gelen kişiye doğrudan ilgili giriş formu açılır.
  ekranAc($(".giris").dataset.ekranAc || (mesajVar && ekran ? ekran : "rol"));
}

/* ---------- Uygulama ---------- */

const durum = { randevular: [], kota: null, makineler: [], filtre: "", tarih: null, saat: null, makine: null, gun: null };

function sekmeAc(ad) {
  $$("main > section").forEach((s) => (s.hidden = s.id !== `sekme-${ad}`));
  $$("[data-sekme]").forEach((d) =>
    d.dataset.sekme === ad ? d.setAttribute("aria-current", "page") : d.removeAttribute("aria-current"));
  scrollTo(0, 0);
  if (ad === "randevu") gunuYukle();
}

function kalanMs(randevu) {
  return new Date(`${randevu.tarih}T${randevu.saat}`).getTime() + ONAY_SURESI_DK * 60000 - Date.now();
}

function qrAcilisi(randevu) {
  return new Date(new Date(`${randevu.tarih}T${randevu.saat}`) - $(".uygulama").dataset.qrErken * 60000);
}

function aktifRandevulariCiz() {
  const bugun = tarihMetni(new Date());
  const aktifler = durum.randevular.filter(
    (r) => r.durum === "BEKLİYOR" || (r.durum === "AKTİF (QR ONAYLI)" && r.tarih >= bugun));
  const kutu = $("#aktif-randevu");
  if (!aktifler.length) {
    kutu.replaceChildren(ogeYap("div", { sinif: "kart" },
      ogeYap("h2", { metin: "Aktif randevun yok" }),
      ogeYap("p", { sinif: "soluk", metin: "Uygun bir gün ve saat seçip makineni ayırt." }),
      ogeYap("button", { sinif: "ana", metin: "Randevu al", tikla: () => sekmeAc("randevu") })));
    kutu.querySelector(".ana").style.marginTop = "14px";
    return;
  }
  kutu.replaceChildren(...aktifler.map((r) => {
    const bekliyor = r.durum === "BEKLİYOR";
    const kart = ogeYap("div", { sinif: `kart randevu-karti ${bekliyor ? "" : "onayli"}` },
      ogeYap("span", { metin: bekliyor ? "QR onayı bekliyor" : "Onaylandı" }),
      ogeYap("h2", { metin: `${r.makine_adi} · ${r.saat}` }),
      ogeYap("p", { metin: okunurTarih(r.tarih) }));
    if (bekliyor) {
      const sayac = ogeYap("div", { sinif: "sayac" });
      sayac.dataset.randevu = r.id;
      kart.append(sayac,
        ogeYap("p", { metin: `Geldiğinde kapıdaki QR kodu telefonunun kamerasıyla okut. Randevu saatinden sonra ${ONAY_SURESI_DK} dakika içinde okutmazsan randevu iptal olur.` }),
        ogeYap("div", { sinif: "dugmeler" },
          ogeYap("button", { sinif: "qr-dugmesi", metin: "QR kodum", tikla: () => qrGoster(r) }),
          ogeYap("button", { sinif: "saydam", metin: "İptal et", tikla: () => iptalSor(r) })));
    }
    return kart;
  }));
  sayaclariGuncelle();
}

function sayaclariGuncelle() {
  $$(".sayac").forEach((sayac) => {
    const randevu = durum.randevular.find((r) => r.id === Number(sayac.dataset.randevu));
    const kalan = Math.max(0, Math.ceil(kalanMs(randevu) / 1000));
    const acilis = qrAcilisi(randevu);
    const kapali = acilis > new Date();
    sayac.closest(".randevu-karti").querySelector(".qr-dugmesi").disabled = kapali;
    if (kapali) {
      sayac.className = "sayac uzak";
      sayac.textContent = `QR onayı ${acilis.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })} itibarıyla açılır`;
      return;
    }
    if (kalan > 3600) {
      sayac.className = "sayac uzak";
      sayac.textContent = `Son QR okutma: ${new Date(Date.now() + kalan * 1000)
        .toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}`;
      return;
    }
    sayac.className = "sayac";
    sayac.textContent = `${String(Math.floor(kalan / 60)).padStart(2, "0")}:${String(kalan % 60).padStart(2, "0")}`;
  });
}

function hesabiCiz() {
  const k = durum.kota;
  $("#ozet-kota").textContent = `${k.aylik_kalan} / ${k.aylik_limit}`;
  $("#ozet-gunluk").textContent = `Bugün kalan: ${k.gunluk_kalan}`;
  $("#kota-cubugu").style.width = `${(k.aylik_kullanilan / k.aylik_limit) * 100}%`;
  $("#kota-metni").textContent = `Bu ay ${k.aylik_limit} haktan ${k.aylik_kullanilan} tanesini kullandın.`;
  $("#kurallar").replaceChildren(...[
    `Ayda en fazla ${k.aylik_limit}, günde en fazla ${k.gunluk_limit} randevu`,
    `Farklı günlerdeki randevular arasında en az ${k.min_gun_ara} gün`,
    `QR onayı randevuya ${$(".uygulama").dataset.qrErken} dakika kala açılır`,
    `Randevu saatinden sonra ${ONAY_SURESI_DK} dakika içinde QR okutulmazsa iptal`,
  ].map((metin) => ogeYap("li", { metin })));

  $("#gecmis").replaceChildren(...(durum.randevular.length
    ? durum.randevular.map((r) => ogeYap("div", { sinif: "kart gecmis-satiri" },
        ogeYap("div", {}, ogeYap("strong", { metin: `${r.makine_adi} · ${r.saat}` }),
          ogeYap("p", { sinif: "soluk", metin: okunurTarih(r.tarih) })),
        durumEtiketi(r.durum)))
    : [ogeYap("p", { sinif: "kart soluk", metin: "Henüz randevun yok." })]));
}

function makineleriCiz() {
  const bos = durum.makineler.filter((m) => m.kamera_durumu === "BOŞ").length;
  $("#ozet-bos").textContent = bos;
  $("#ozet-calisan").textContent = `${durum.makineler.length - bos} makine çalışıyor`;
  $("#son-guncelleme").textContent = `Güncellendi: ${new Date().toLocaleTimeString("tr-TR")}`;
  const liste = durum.makineler.filter((m) => !durum.filtre || m.kamera_durumu === durum.filtre);
  $("#makine-izgarasi").replaceChildren(...(liste.length
    ? liste.map((m) => {
        const calisiyor = m.kamera_durumu === "ÇALIŞIYOR";
        return ogeYap("div", { sinif: calisiyor ? "calisiyor" : "bos" },
          ogeYap("strong", { metin: `#${m.id}` }), ogeYap("span", { metin: calisiyor ? "Çalışıyor" : "Boş" }));
      })
    : [ogeYap("p", { sinif: "soluk", metin: "Bu durumda makine yok." })]));
}

function yogunluguCiz(gun) {
  $("#yogunluk").replaceChildren(...gun.zaman_dilimleri.map((saat) => {
    const dolu = gun.saat_sayilari[saat];
    const cubuk = ogeYap("b");
    cubuk.style.width = `${(dolu / gun.makine_sayisi) * 100}%`;
    return ogeYap("div", {}, ogeYap("span", { metin: saat }), ogeYap("i", {}, cubuk),
      ogeYap("span", { metin: saatGecti(gun.tarih, saat) ? "Geçti" : `${gun.makine_sayisi - dolu} boş` }));
  }));
}

/* ---------- Randevu alma ---------- */

function gunleriCiz() {
  $("#gunler").replaceChildren(...Array.from({ length: GUN_SAYISI }, (_, i) => {
    const t = new Date();
    t.setDate(t.getDate() + i);
    const metin = tarihMetni(t);
    const dugme = ogeYap("button", {
      sinif: metin === durum.tarih ? "secili" : "",
      tikla: () => { durum.tarih = metin; durum.saat = durum.makine = null; gunuYukle(); },
    },
      ogeYap("span", { metin: i === 0 ? "Bugün" : t.toLocaleDateString("tr-TR", { weekday: "short" }) }),
      ogeYap("strong", { metin: t.getDate() }),
      ogeYap("span", { metin: t.toLocaleDateString("tr-TR", { month: "short" }) }));
    dugme.setAttribute("aria-pressed", metin === durum.tarih);
    return dugme;
  }));
}

async function gunuYukle() {
  durum.tarih ??= tarihMetni(new Date());
  gunleriCiz();
  const istenen = durum.tarih;
  try {
    const gun = await api(`/api/dolu_saatler?tarih=${istenen}`);
    if (istenen !== durum.tarih) return;   // Bu sırada başka gün seçildi
    durum.gun = gun;
    secimiCiz();
  } catch (hata) {
    bildir(hata.message, "danger");
  }
}

function secimiCiz() {
  const gun = durum.gun;
  $("#saatler").replaceChildren(...gun.zaman_dilimleri.map((saat) => {
    const gecti = saatGecti(durum.tarih, saat);
    const bos = gun.makine_sayisi - gun.saat_sayilari[saat];
    return ogeYap("button", {
      sinif: saat === durum.saat ? "secili" : "", kapali: gecti || !bos,
      tikla: () => { durum.saat = saat; durum.makine = null; secimiCiz(); },
    }, ogeYap("strong", { metin: saat }), ogeYap("span", { metin: gecti ? "Geçti" : bos ? `${bos} boş` : "Dolu" }));
  }));

  $("#makine-secimi").hidden = !durum.saat;
  if (durum.saat) {
    $("#secim-izgarasi").replaceChildren(...gun.makineler.map((m) => {
      const dolu = m.dolu_saatler.includes(durum.saat);
      return ogeYap("button", {
        sinif: m.id === durum.makine ? "secili" : dolu ? "" : "bos", kapali: dolu,
        tikla: () => { durum.makine = m.id; secimiCiz(); },
      }, ogeYap("strong", { metin: `#${m.id}` }), ogeYap("span", { metin: dolu ? "Dolu" : "Uygun" }));
    }));
  }
  const dugme = $("#randevu-al");
  dugme.disabled = !durum.makine;
  dugme.textContent = durum.makine ? `Makine #${durum.makine} · ${durum.saat} için randevu al`
    : durum.saat ? "Makine seç" : "Saat seç";
}

async function randevuAl() {
  const dugme = $("#randevu-al");
  dugme.disabled = true;
  try {
    const veri = await api("/randevu_al", { machine_id: durum.makine, tarih: durum.tarih, saat: durum.saat });
    bildir(veri.mesaj);
    durum.saat = durum.makine = null;
    await kisiselYukle();
    sekmeAc("ana");
  } catch (hata) {
    bildir(hata.message, "danger");
    durum.makine = null;
    gunuYukle();
  }
}

/* ---------- Pencereler ---------- */

let acikQr = null;   // QR penceresinde gösterilen randevu

function qrGoster(randevu) {
  acikQr = randevu.id;
  $("#qr-okutma").hidden = false;
  $("#qr-onaylandi").hidden = true;
  $("#qr-gorsel").src = `/qr/${randevu.id}.png`;
  $("#qr-bilgi").textContent = `${randevu.makine_adi} · ${okunurTarih(randevu.tarih)} · ${randevu.saat}`;
  $("#qr-penceresi").showModal();
}

function qrOnayiniGoster() {
  const randevu = durum.randevular.find((r) => r.id === acikQr);
  if (!$("#qr-penceresi").open || randevu?.durum !== "AKTİF (QR ONAYLI)") return;
  $("#qr-onay-bilgi").textContent = `${randevu.makine_adi} · ${randevu.saat}`;
  $("#qr-okutma").hidden = true;
  $("#qr-onaylandi").hidden = false;
}

function iptalSor(randevu) {
  $("#iptal-bilgi").textContent = `${randevu.makine_adi} · ${okunurTarih(randevu.tarih)} · ${randevu.saat}`;
  $("#iptal-onayla").onclick = async () => {
    $("#iptal-penceresi").close();
    try {
      bildir((await api("/randevu_iptal", { randevu_id: randevu.id })).mesaj, "info");
    } catch (hata) {
      bildir(hata.message, "danger");
    }
    kisiselYukle();
  };
  $("#iptal-penceresi").showModal();
}

/* ---------- Veri yükleme ---------- */

async function kisiselYukle() {
  const [kisisel, gun] = await Promise.all([
    api("/api/randevularim"),
    api(`/api/dolu_saatler?tarih=${tarihMetni(new Date())}`),
  ]);
  const onceki = JSON.stringify(durum.randevular);
  durum.randevular = kisisel.randevular;
  durum.kota = kisisel.kota;
  if (onceki !== JSON.stringify(durum.randevular) || !$("#aktif-randevu").children.length) aktifRandevulariCiz();
  hesabiCiz();
  qrOnayiniGoster();
  yogunluguCiz(gun);
}

async function hepsiniYukle() {
  try {
    durum.makineler = (await api("/api/makineler")).makineler;
    makineleriCiz();
    await kisiselYukle();
    hepsiniYukle.hataVerildi = false;
  } catch (hata) {
    if (!hepsiniYukle.hataVerildi) bildir(hata.message, "danger");
    hepsiniYukle.hataVerildi = true;   // Her 5 saniyede aynı uyarı çıkmasın
  }
}

function sekmeleriVeFiltreyiKur() {
  $$("[data-sekme]").forEach((d) => d.addEventListener("click", () => sekmeAc(d.dataset.sekme)));
  $$("[data-filtre]").forEach((dugme) =>
    dugme.addEventListener("click", () => {
      $$("[data-filtre]").forEach((d) => d.setAttribute("aria-pressed", d === dugme));
      durum.filtre = dugme.dataset.filtre;
      makineleriCiz();
    }));
}

function uygulamayiKur() {
  sekmeleriVeFiltreyiKur();
  $$("[data-git]").forEach((d) => d.addEventListener("click", () => sekmeAc(d.dataset.git)));
  $$("[data-kapat]").forEach((d) => d.addEventListener("click", () => d.closest("dialog").close()));
  $("#randevu-al").addEventListener("click", randevuAl);
  hepsiniYukle();
  setInterval(() => { if (!document.hidden) hepsiniYukle(); }, YENILEME_MS);
  setInterval(sayaclariGuncelle, 1000);
}

/* ---------- Yönetici paneli ---------- */

function programiCiz(tarih, randevular) {
  const gelecekler = randevular.filter((r) => ["BEKLİYOR", "AKTİF (QR ONAYLI)"].includes(r.durum));
  const saatler = [...new Set(gelecekler.map((r) => r.saat))];
  $("#program-baslik").textContent = okunurTarih(tarih);
  $("#program-ozet").textContent = gelecekler.length ? `${gelecekler.length} randevu` : "";
  $("#program").replaceChildren(...(saatler.length
    ? saatler.map((saat) => ogeYap("div", { sinif: "kart program-saati" },
        ogeYap("h2", { metin: saat }),
        ...gelecekler.filter((r) => r.saat === saat).map((r) => ogeYap("div", { sinif: "program-kisi" },
          ogeYap("div", {}, ogeYap("strong", { metin: r.ad_soyad }),
            ogeYap("p", { sinif: "soluk", metin: `Oda ${r.oda_no} · ${r.makine_adi}` })),
          durumEtiketi(r.durum)))))
    : [ogeYap("p", { sinif: "kart soluk", metin: "Bugün gelecek öğrenci yok." })]));
}

async function yoneticiYukle() {
  const tarih = $("#yonetici-tarih").value || tarihMetni(new Date());
  try {
    const bugun = tarihMetni(new Date());
    const [veri, bugunku, makineVerisi] = await Promise.all([
      api(`/api/yonetici/randevular?tarih=${tarih}`),
      api(`/api/yonetici/randevular?tarih=${bugun}`), api("/api/makineler")]);
    programiCiz(bugun, bugunku.randevular);
    if (tarih !== ($("#yonetici-tarih").value || bugun)) return;
    const say = (d) => veri.randevular.filter((r) => r.durum === d).length;
    $("#sayi-bekleyen").textContent = say("BEKLİYOR");
    $("#sayi-onayli").textContent = say("AKTİF (QR ONAYLI)");
    $("#randevu-listesi").replaceChildren(...(veri.randevular.length
      ? veri.randevular.map((r) => ogeYap("div", { sinif: "kart gecmis-satiri" },
          ogeYap("div", {}, ogeYap("strong", { metin: `${r.saat} · ${r.makine_adi}` }),
            ogeYap("p", { sinif: "soluk", metin: `${r.ad_soyad} · Oda ${r.oda_no}` })),
          durumEtiketi(r.durum)))
      : [ogeYap("p", { sinif: "kart soluk", metin: "Bu tarihte randevu yok." })]));
    durum.makineler = makineVerisi.makineler;
    makineleriCiz();
    yoneticiYukle.hataVerildi = false;
  } catch (hata) {
    if (!yoneticiYukle.hataVerildi) bildir(hata.message, "danger");
    yoneticiYukle.hataVerildi = true;
  }
}

function yoneticiyiKur() {
  $("#yonetici-tarih").value = tarihMetni(new Date());
  $("#yonetici-tarih").addEventListener("change", yoneticiYukle);
  sekmeleriVeFiltreyiKur();
  yoneticiYukle();
  setInterval(() => { if (!document.hidden) yoneticiYukle(); }, YENILEME_MS);
}

setTimeout(() => $$(".mesajlar .mesaj").forEach((m) => m.remove()), 7000);
if ($(".yonetici")) yoneticiyiKur();
else if ($(".uygulama")) uygulamayiKur();
else girisEkraniniKur();

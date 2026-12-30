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

const durum = { saatFarki: 0, randevular: [], kota: null, makineler: [], filtre: "", tarih: null, saat: null, makine: null, gun: null };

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
    (r) => r.yikama || r.durum === "BEKLİYOR" || (r.durum === "AKTİF (QR ONAYLI)" && r.tarih >= bugun));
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
      ogeYap("span", { metin: bekliyor ? "QR onayı bekliyor" : r.yikama ? "Kamera makineni izliyor" : "Onaylandı" }),
      ogeYap("h2", { metin: `${r.makine_adi} · ${r.saat}` }),
      ogeYap("p", { metin: okunurTarih(r.tarih) }));
    if (bekliyor) {
      const sayac = ogeYap("div", { sinif: "sayac" });
      sayac.dataset.randevu = r.id;
      kart.append(sayac,
        ogeYap("p", { metin: `Geldiğinde "QR kodum"a bas, kodu yöneticiye okut. Randevu saatinden sonra ${ONAY_SURESI_DK} dakika içinde okutulmazsa randevu iptal olur.` }),
        ogeYap("div", { sinif: "dugmeler" },
          ogeYap("button", { sinif: "qr-dugmesi", metin: "QR kodum", tikla: () => qrGoster(r) }),
          ogeYap("button", { sinif: "saydam", metin: "İptal et", tikla: () => iptalSor(r) })));
    } else if (r.yikama) {
      kart.append(yikamaBolumu(r));
    } else {
      kart.append(ogeYap("p", { metin: "Makine çalışmaya başlayınca geri sayım burada görünür." }));
    }
    if (!bekliyor && alarmKapali() && (!r.yikama || yikamaKalani(r.yikama))) {
      kart.append(ogeYap("div", { sinif: "dugmeler" },
        ogeYap("button", { sinif: "alarm-ac", metin: "Bitince haber ver", tikla: alarmiAc })));
    }
    return kart;
  }));
  sayaclariGuncelle();
}

/* ---------- Yıkama geri sayımı ve alarm ---------- */

const yikamaKalani = (yikama) =>
  Math.max(0, Math.ceil((new Date(yikama.bitis) - Date.now() - durum.saatFarki) / 1000));
const ikiHane = (sayi) => String(sayi).padStart(2, "0");
const saatDakika = (metin) => metin.slice(11, 16);

function sureMetni(saniye) {
  const saat = Math.floor(saniye / 3600);
  return `${saat ? `${saat}:` : ""}${ikiHane(Math.floor(saniye / 60) % 60)}:${ikiHane(saniye % 60)}`;
}

function yikamaBolumu(randevu) {
  const cubuk = ogeYap("span");
  const bolum = ogeYap("div", { sinif: "yikama" },
    ogeYap("p", { sinif: "yikama-durumu" }), ogeYap("div", { sinif: "geri-sayim" }),
    ogeYap("div", { sinif: "cubuk" }, cubuk),
    ogeYap("div", { sinif: "dugmeler" },
      ogeYap("button", { sinif: "saydam sure-duzelt", metin: "Makinedeki süreyi gir", tikla: () => sureSor(randevu.id) })));
  bolum.dataset.randevu = randevu.id;
  return bolum;
}

function yikamalariGuncelle() {
  let baslik = "";
  $$(".yikama").forEach((bolum) => {
    const { yikama } = durum.randevular.find((r) => r.id === Number(bolum.dataset.randevu));
    const kalan = yikamaKalani(yikama);
    const toplam = (new Date(yikama.bitis) - new Date(yikama.baslangic)) / 1000;
    bolum.querySelector(".geri-sayim").textContent = kalan ? sureMetni(kalan) : yikama.durdu ? "Bitti" : "Süre doldu";
    bolum.querySelector(".cubuk span").style.width = `${Math.min(100, 100 - (kalan / toplam) * 100)}%`;
    bolum.querySelector(".sure-duzelt").hidden = !kalan;
    bolum.querySelector(".yikama-durumu").textContent = !kalan ? (yikama.durdu ? "Makine durdu, çamaşırlarını alabilirsin." : "Makine durduysa çamaşırlarını alabilirsin.")
      : yikama.durdu ? "Makine durdu. Birkaç dakika içinde yeniden dönmezse bitti sayılır."
        : `Yıkanıyor · yaklaşık ${saatDakika(yikama.bitis)} gibi biter`;
    if (kalan) baslik = `${sureMetni(kalan)} · `;
  });
  document.title = `${baslik}Yurt Akıllı Çamaşırhane`;
  yikamaBildirimleri();
}

/* Her yıkama için "başladı" ve "bitti" haberi yalnızca bir kez verilir. */
const verilenHaberler = new Set();
function ilkKezMi(anahtar) {
  let kayitli = false;
  try {
    kayitli = localStorage.getItem(anahtar) !== null;
    localStorage.setItem(anahtar, "1");
  } catch { /* depolama kapalı olabilir */ }
  if (kayitli || verilenHaberler.has(anahtar)) return false;
  verilenHaberler.add(anahtar);
  return true;
}

function yikamaBildirimleri() {
  durum.randevular.filter((r) => r.yikama).forEach((r) => {
    const anahtar = `yikama-${r.id}-${r.yikama.baslangic}`;
    if (yikamaKalani(r.yikama)) {
      if (!verilenHaberler.has(`${anahtar}-basladi`) && ilkKezMi(`${anahtar}-basladi`)) {
        const metin = `${r.makine_adi} çalışmaya başladı. Yaklaşık ${saatDakika(r.yikama.bitis)} gibi biter.`;
        bildir(metin);
        telefonBildirimi("Yıkama başladı", metin);
      }
      verilenHaberler.add(`${anahtar}-basladi`);
    } else if (!verilenHaberler.has(`${anahtar}-bitti`)) {
      if (ilkKezMi(`${anahtar}-bitti`)) alarmCal(r);
      verilenHaberler.add(`${anahtar}-bitti`);
    }
  });
}

const alarmKapali = () => "Notification" in window && Notification.permission === "default";

async function alarmiAc() {
  sesiHazirla();
  const izin = await Notification.requestPermission();
  if (izin === "granted") bildir("Bildirimler açıldı. Bu sayfayı kapatma, bitince haber vereceğim.");
  else if (izin === "denied") bildir("Bildirim izni verilmedi. Sayfa açıkken alarm yine de çalar.", "warning");
  aktifRandevulariCiz();
}

async function telefonBildirimi(baslik, metin) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  try {
    const kayit = await navigator.serviceWorker.ready;   // Android yalnızca bu yolla bildirim gösterir
    await kayit.showNotification(baslik, { body: metin, tag: "yikama", renotify: true, vibrate: [400, 200, 400] });
  } catch { /* bildirim desteklenmiyorsa sayfa içi uyarı yeterlidir */ }
}

let ses = null;          // Tarayıcılar sese ancak kullanıcı ekrana dokunduktan sonra izin verir
let alarmDongusu = null;
function sesiHazirla() {
  const Ses = window.AudioContext || window.webkitAudioContext;
  if (!Ses) return;
  ses ??= new Ses();
  if (ses.state === "suspended") ses.resume().catch(() => {});
}

function bipCal() {
  if (ses?.state === "running") {
    [0, 0.25, 0.5].forEach((gecikme) => {
      const osilator = ses.createOscillator();
      const seviye = ses.createGain();
      osilator.frequency.value = 880;
      seviye.gain.value = 0.3;
      osilator.connect(seviye).connect(ses.destination);
      osilator.start(ses.currentTime + gecikme);
      osilator.stop(ses.currentTime + gecikme + 0.15);
    });
  }
  navigator.vibrate?.([300, 150, 300]);
}

function alarmCal({ makine_adi: makine, yikama }) {
  const baslik = yikama.durdu ? "Çamaşırın bitti" : "Yıkama süresi doldu";
  const metin = yikama.durdu ? `${makine} durdu, çamaşırlarını alabilirsin.`
    : `${makine} birazdan durabilir, çamaşırlarını almaya gelebilirsin.`;
  $("#alarm-baslik").textContent = baslik;
  $("#alarm-bilgi").textContent = metin;
  if (!$("#alarm-penceresi").open) $("#alarm-penceresi").showModal();
  telefonBildirimi(baslik, metin);
  clearInterval(alarmDongusu);
  bipCal();
  let kalanCalis = 40;   // Kapatılmazsa yaklaşık bir dakika çalar
  alarmDongusu = setInterval(() => (kalanCalis-- ? bipCal() : clearInterval(alarmDongusu)), 1500);
}

function sureSor(randevuId) {
  $("#sure-dakika").value = "";
  $("#sure-formu").onsubmit = async (olay) => {
    olay.preventDefault();
    try {
      const veri = await api("/yikama_suresi", { randevu_id: randevuId, dakika: Number($("#sure-dakika").value) });
      $("#sure-penceresi").close();
      bildir(veri.mesaj);
      await kisiselYukle();
    } catch (hata) {
      $("#sure-penceresi").close();
      bildir(hata.message, "danger");
    }
  };
  $("#sure-penceresi").showModal();
}

function sayaclariGuncelle() {
  yikamalariGuncelle();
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
  durum.saatFarki = new Date(kisisel.simdi) - Date.now();   // Telefonun saati yanlış olabilir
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
  // Onaylı randevu varken arka planda da yenilenir ki yıkama haberleri kaçmasın.
  const izleniyor = () => durum.randevular.some((r) => r.yikama || r.durum === "AKTİF (QR ONAYLI)");
  setInterval(() => { if (!document.hidden || izleniyor()) hepsiniYukle(); }, YENILEME_MS);
  setInterval(sayaclariGuncelle, 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) hepsiniYukle(); });
  document.addEventListener("pointerdown", sesiHazirla);
  $("#alarm-penceresi").addEventListener("close", () => { clearInterval(alarmDongusu); navigator.vibrate?.(0); });
  $("#alarm-kapat").addEventListener("click", () => $("#alarm-penceresi").close());
  navigator.serviceWorker?.register("/bildirim.js").catch(() => {});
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

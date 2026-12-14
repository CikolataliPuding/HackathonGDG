/* AYAZ 3D komuta merkezi — MapLibre GL (yerel), kaydırma ile anlatım.
 * Veri: /api/ozet (bina düzeyi değil), /api/binalar (yalnızca kilit açıkken; okuma denetim kaydına düşer),
 * /api/harita (OSM altlığı). Yükseklikler TEMSİLİDİR: gerçek kat verisi yoktur. */
"use strict";

const RENK = {
  kritik: "#e5484d", yuksek: "#f76b15", orta: "#ffc53d", sicak: "#f2a541", sicakAcik: "#f7c987",
  veriYok: "#8b97a3", mavi: "#3e8ef7", senaryo: "#9b8afb", bina: "#1b3a58", binaUst: "#24507a", yol: "#2f5a80",
};
const KADEME_RENK = { "Kritik": RENK.kritik, "Yüksek": RENK.yuksek, "Orta": RENK.orta };
const NEDEN = { sayac_verisi_yok: "sayaç verisi yok", sayac_arizali: "sayaç arızalı", abonelik_yok: "abonelik kaydı yok" };
const YENILEME_MS = 5000;
const oturum = sessionStorage.getItem("ayaz-oturum") || (() => {
  // Kriptografik rastgele oturum kimliği (yalnızca denetim kaydında okumayı oturum başına bir kez saymak için)
  const o = Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, "0")).join("");
  sessionStorage.setItem("ayaz-oturum", o); return o;
})();

const durum = { ozet: null, binalar: { acik: false, binalar: [], verisiz_binalar: [] }, bolum: "giris" };
const $ = (s) => document.querySelector(s);

/* Güvenli DOM kurucu: sunucudan gelen her metin textContent ile girer (innerHTML yok). */
function h(etiket, ozellik = {}, ...cocuklar) {
  const el = document.createElement(etiket);
  for (const [k, v] of Object.entries(ozellik)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") for (const [sk, sv] of Object.entries(v)) el.style.setProperty(sk, String(sv));
    else el.setAttribute(k, String(v));
  }
  for (const c of cocuklar.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
const doldur = (el, ...c) => el.replaceChildren(...c.flat().filter((x) => x != null && x !== false));

/* ---------- harita köprüsü (harita.js, Codex) ---------- */
const UCLAR = new Set(["/api/ozet", "/api/binalar", "/api/harita", "/api/afet", "/api/kapat", "/api/bina_durumu"]);
async function getir(yol, secenek, sorgu) {
  if (!UCLAR.has(yol)) throw new Error("bilinmeyen uç: " + yol);       // yalnız sabit, bilinen uçlar
  const adres = new URL(yol, window.location.origin);
  for (const [k, v] of Object.entries(sorgu || {})) adres.searchParams.set(k, v);
  const r = await fetch(adres, { cache: "no-store", ...secenek });
  const j = await r.json();
  if (!r.ok) throw new Error(j.hata || r.statusText);
  return j;
}
const H = () => window.AyazHarita;
let arazi = null;          // Codex terrain.js (yalnız #arazi bölümünde dış karo ister)
function bolumeGec(ad) {
  if (durum.bolum === "arazi" && ad !== "arazi") arazi?.leave?.();
  durum.bolum = ad;
  if (ad === "arazi") { document.querySelectorAll(".ray a").forEach((a) => a.classList.toggle("aktif", a.dataset.bolum === ad)); lejantCiz(ad); arazi?.start?.(); return; }
  document.querySelectorAll(".ray a").forEach((a) => a.classList.toggle("aktif", a.dataset.bolum === ad));
  lejantCiz(ad);
  H()?.bolumeGec(ad);
}

/* ---------- panel içerikleri ---------- */
function sayac(el, hedef, bicim = (x) => x) {
  const bas = parseFloat(el.dataset.d || 0), t0 = performance.now();
  el.dataset.d = hedef;
  const adim = (t) => { const p = Math.min(1, (t - t0) / 700), e = 1 - (1 - p) ** 3; el.textContent = bicim(Math.round(bas + (hedef - bas) * e)); if (p < 1) requestAnimationFrame(adim); };
  requestAnimationFrame(adim);
}

function ustSerit() {
  const o = durum.ozet, k = o.kilit;
  document.body.dataset.mod = k.acik ? "deprem" : "normal";
  document.body.dataset.kilit = k.acik ? "acik" : "kapali";
  $("#modRozeti").textContent = k.acik ? "DEPREM · KİLİT AÇIK" : "NORMAL GÜN";
  const kalan = k.kalan_sn, sa = Math.floor(kalan / 3600), dk = Math.floor((kalan % 3600) / 60);
  $("#kilitOzet").lastElementChild.textContent = k.acik ? `Kilit açık · ${sa ? sa + " sa " : ""}${dk} dk sonra kendiliğinden kapanır` : "Kilit kapalı";
  $("#sentetikRozet").hidden = !o.sentetik;
  $("#yenileme").textContent = "Son yenileme " + new Date().toLocaleTimeString("tr-TR");
  const s = o.senaryo;
  $("#senaryo").textContent = `Senaryo · ${s.deprem_zamani.slice(8, 10)}.${s.deprem_zamani.slice(5, 7)}.${s.deprem_zamani.slice(0, 4)} ${s.deprem_zamani.slice(11, 16)} · ${s.sicaklik_c} °C · rüzgâr ${s.ruzgar_kmh} km/sa`;
}

function girisKpi() {
  const o = durum.ozet;
  $("#kpiHava").textContent = `${o.senaryo.sicaklik_c} °C`;
  const sg = o.mahalleler.map((m) => m.ruzgar_sogugu_c).filter((x) => x != null);
  if (sg.length) $("#kpiSoguk").textContent = `${Math.round(Math.min(...sg))} °C`;
  sayac($("#kpiMahalle"), o.mahalleler.length);
  sayac($("#kpiMerkez"), o.merkezler.length);
  $("#kpiKapasite").textContent = `${o.merkezler.reduce((t, m) => t + (m.kapasite || 0), 0)} kişi kapasite`;
}

function zeminPaneli() {
  const o = durum.ozet, say = { Kritik: 0, "Yüksek": 0, Orta: 0 };
  o.mahalleler.forEach((m) => (say[m.risk_kademesi] = (say[m.risk_kademesi] || 0) + 1));
  doldur($("#riskOzet"), Object.entries(say).map(([k, v]) => h("div", { style: { "--r": KADEME_RENK[k] } }, h("strong", {}, v), h("span", {}, k))));
  doldur($("#mahalleTablo tbody"), o.mahalleler.map((m) => h("tr", {},
    h("td", {}, m.mahalle, m.gaz_var === false ? [" ", h("em", { class: "rozet senaryo" }, "GAZ YOK")] : null),
    h("td", {}, m.zemin_duyarliligi),
    h("td", {}, (+m.hasar_olasiligi).toFixed(2)),
    h("td", {}, `${Math.round(m.ruzgar_sogugu_c)} °C`),
    h("td", {}, h("span", { class: "kademe", style: { "--r": KADEME_RENK[m.risk_kademesi] || RENK.orta } }, m.risk_kademesi)))));
}

function kilitPaneli() {
  const k = durum.ozet.kilit, top = durum.ozet.senaryo.kilit_suresi_dk * 60;
  $("#kilitSure").textContent = `${durum.ozet.senaryo.kilit_suresi_dk} dakikalığına`;
  $("#kilitHalka").style.strokeDashoffset = 326.7 * (1 - (k.acik ? k.kalan_sn / top : 0));
  const dk = Math.ceil(k.kalan_sn / 60);
  doldur($("#kilitKalan"), k.acik ? [`${Math.floor(dk / 60)}:${String(dk % 60).padStart(2, "0")}`, h("br"), h("small", {}, "kalan")] : "KAPALI");
  $("#kilitKim").textContent = k.acik ? k.kim : "—";
  $("#kilitGerekce").textContent = k.acik ? k.gerekce : "—";
  $("#kilitBitis").textContent = k.acik && k.bitis ? k.bitis.slice(11, 16) : "—";
  $("#afetDugme").hidden = k.acik; $("#kapatDugme").hidden = !k.acik;
}

function kimPaneli() {
  const { binalar, verisiz_binalar, meta, acik, neden } = durum.binalar;
  if (!binalar.length && !verisiz_binalar.length) {
    // Kilit açıldı ama model henüz yayınlamadı (~5 sn): boş panel yerine durum mesajı
    doldur($("#kimSayilar"), acik ? h("div", {}, h("strong", {}, "…"), h("span", {}, neden || "Tahmin hazırlanıyor")) : null);
    doldur($("#binaListe"));
    return;
  }
  const top = (a) => binalar.reduce((t, b) => t + (b[a] || 0), 0);
  const yikik = [...binalar, ...verisiz_binalar].filter((b) => b.durum === "yikik").length;
  const kutu = (deger, etiket) => h("div", {}, h("strong", {}, deger), h("span", {}, etiket));
  doldur($("#kimSayilar"), kutu(`${top("kisi_min")}–${top("kisi_max")}`, "kişi · bina aralıkları toplamı"),
    kutu(binalar.length, "binada tahmin"), kutu(verisiz_binalar.length, "binada veri yok"), kutu(yikik, "yıkık bildirildi"));
  const enCok = Math.max(1, ...binalar.map((b) => b.kisi_max));
  const satir = (b, verisiz) => {
    const sinif = ["bina", verisiz ? "verisiz" : "", b.durum === "yikik" ? "yikik" : "", b.veri_durumu === "eski" ? "eski" : ""].join(" ");
    const orta = verisiz ? `${b.mahalle} · ${b.daire_sayisi} daire`
      : `${b.mahalle} · ${b.aktif_hane_min ?? "?"}–${b.aktif_hane_max ?? "?"}/${b.daire_sayisi} hane`;
    const yas = verisiz ? "Veri yok" : (b.veri_yasi_dk != null ? `${b.veri_yasi_dk} dk önceki veri` : "");
    const sag = verisiz ? h("span", { class: "yas" }, NEDEN[b.neden] || "veri yok")
      : h("div", { class: "aralik" },
        h("span", { class: "bant", style: { left: `${(b.kisi_min / enCok) * 70}%`, width: `${Math.max(3, ((b.kisi_max - b.kisi_min) / enCok) * 70)}%` } }),
        h("span", { class: "yazi" }, `${b.kisi_min}–${b.kisi_max}`));
    return h("div", { class: sinif, "data-bina": b.bina_id }, h("span", { class: "kimlik" }, b.bina_id),
      h("span", { class: "mah" }, orta), h("span", { class: "yas" }, yas), sag);
  };
  doldur($("#binaListe"), binalar.map((b) => satir(b, false)), verisiz_binalar.map((b) => satir(b, true)));
  $("#kaynakNot").textContent = (meta?.veri_kaynagi === "lcl_tuketim+sentetik_etiket"
    ? "Tüketim: gerçek Londra kış eğrileri (LCL, CC BY 4.0) · Etiket: sentetik" : "Tüketim ve etiket: sentetik")
    + " · %80 güven aralığı · aktif hane: kaç hanede biri vardı (bina düzeyi)";
}

function isinmaPaneli() {
  const o = durum.ozet, dol = Object.fromEntries(o.doluluk.map((d) => [d.merkez_id, d]));
  doldur($("#merkezListe"), o.merkezler.map((m) => {
    const ic = dol[m.merkez_id]?.iceride ?? 0, oran = m.kapasite ? ic / m.kapasite : 0, dolu = oran >= o.senaryo.doluluk_esigi;
    const et = [m.tur, dolu ? "dolmak üzere" : "", m.jenerator_gerekli ? "jeneratör gerekli" : "",
      m.erisim_var === false ? "erişim yok" : "", m.bina_kontrolu_gerekli ? "bina kontrolü" : ""].filter(Boolean);
    return h("div", { class: "merkez" + (dolu ? " dolu" : "") },
      h("div", { class: "ust" }, h("b", {}, m.ad), h("span", {}, `${m.merkez_id} · ${ic}/${m.kapasite} · %${Math.round(oran * 100)}`)),
      h("div", { class: "cubuk" }, h("i", { style: { width: `${Math.min(100, oran * 100)}%` } })),
      h("div", { class: "etiketler" }, et.map((e) => h("em", { class: /dolmak|jeneratör|erişim|kontrol/.test(e) ? "uyari" : "" }, e))));
  }));
  doldur($("#uyarilar"), o.uyarilar.map((u) => h("li", {}, u)));
}

function cubukGrafik(el, satirlar, enCok = 1) {
  doldur(el, satirlar.map(([ad, v, biz]) => h("div", { class: "c-satir" + (biz ? " biz" : "") },
    h("span", { class: "ad" }, ad),
    h("span", { class: "iz" }, h("i", { "data-w": v == null ? 0 : (v / enCok) * 100 })),
    h("span", { class: "deger" }, v == null ? "—" : Number(v).toFixed(3).replace(".", ",")))));
  requestAnimationFrame(() => el.querySelectorAll("i").forEach((i) => (i.style.width = i.dataset.w + "%")));
}

function kanitPaneli() {
  const d = durum.ozet.dogrulama || {};
  const s = d.sentetik || {};
  cubukGrafik($("#grafikSentetik"), [["Bizim model", s.f1_makro ?? null, true], ["Herkes evde deseydik", s.herkes_evde_f1_makro ?? 0.444], ["Sadece 03:00 tüketimi", 0.444]]);
  const e = d.eco || {};
  cubukGrafik($("#grafikEco"), [["Bizim model", e.auc_model ?? null, true], ["Sadece 03:00 tüketimi", e.auc_sadece_0300 ?? null], ["Yazı-tura", 0.5]]);
  const day = d.dayaniklilik || [];
  cubukGrafik($("#grafikDayanik"), day.map((x) => [x.senaryo, x.f1_makro, false]));
}

const ISLEM = { kilit_acildi: "Kilit açıldı", okuma: "Okuma", okuma_reddedildi: "Okuma reddedildi", kilit_kapatildi: "Kilit kapatıldı",
  kilit_kapandi: "Kilit kendiliğinden kapandı", bina_durumu_bildirildi: "Bina durumu bildirildi", kurcalama_tespit: "Kurcalama tespit edildi" };
function denetimPaneli() {
  const o = durum.ozet, r = o.denetim_dogrulama || {};
  doldur($("#zincirDurum"), h("span", { class: r.zincir ? "" : "kotu" }, `zincir ${r.zincir ? "sağlam" : "kırık"}`),
    h("span", { class: r.capa === "uyumsuz" ? "kotu" : "" }, `çapa ${r.capa}`), h("span", {}, `${r.kayit_sayisi} kayıt`),
    r.kurcalama ? h("span", { class: "kotu" }, `${r.kurcalama} kurcalama tespiti`) : null);
  const kayitlar = o.denetim.slice().reverse().map((k) => h("li", { class: (k.islem === "kilit_acildi" ? "acildi" : "") + (k.islem === "kurcalama_tespit" ? " kurcalama" : "") },
    h("div", { class: "z" }, (k.zaman || "").replace("T", " ")),
    h("div", { class: "i" }, (ISLEM[k.islem] || k.islem) + (k.bina_id ? " · " + k.bina_id : "") + (k.durum ? " · " + k.durum : "")),
    h("div", { class: "g" }, `${k.kim} — ${k.gerekce}`),
    h("div", { class: "h" }, `${(k.ozet || "").slice(0, 12)}…`)));
  doldur($("#denetimListe"), kayitlar.length ? kayitlar : h("li", {}, h("div", { class: "g" }, "Henüz kayıt yok.")));
}

function lejantCiz(ad) {
  const s = (stil, ...metin) => h("div", {}, h("i", { style: stil }), ...metin);
  const ic = {
    giris: [s({ background: "#24507a" }, "Bina · ", h("b", {}, "temsili yükseklik"), " (kat verisi yok)"),
      s({ border: "1px solid #fff" }, "Beyaz halkalar: ", h("b", {}, "temsili"), " deprem dalgası")],
    zemin: [s({ background: RENK.kritik }, "Kritik"), s({ background: RENK.yuksek }, "Yüksek"), s({ background: RENK.orta }, "Orta"),
      s({ border: `1.5px dashed ${RENK.senaryo}` }, "Gaz kesintisi · ", h("b", {}, "senaryo"))],
    kim: [s({ background: RENK.sicak }, "Yükseklik ∝ tahmini kişi (üst sınır)"), s({ background: "#d98a2b" }, "60 dk'dan eski veri"),
      s({ background: RENK.veriYok }, "Veri yok ≠ insan yok"), s({ background: RENK.kritik }, "Yıkık bildirildi (saha)")],
    isinma: [s({ background: RENK.mavi }, "Merkezde yer var"), s({ background: RENK.sicak }, "%90 ve üstü dolu"),
      s({ "border-top": `2px dashed ${RENK.kritik}`, height: "0" }, "Atama yayı · risk renginde")],
  };
  ic.arazi = [s({ background: "#6b8f5e" }, "Gerçek arazi (DEM) + Sentinel-2 · ", h("b", {}, "internet gerekir")),
    s({ border: "1px solid #a9c7de" }, "Dikey ölçek 1× = doğal oran")];
  ic.kilit = ic.kim; ic.denetim = ic.kim; ic.kanit = ic.isinma; ic.yol = ic.giris;
  doldur($("#lejant"), h("h4", {}, "Lejant"), ic[ad] || []);
}

/* ---------- etkileşim ---------- */
function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("goster"); clearTimeout(t._z); t._z = setTimeout(() => t.classList.remove("goster"), 3200); }

function binaSec(id, lngLat) {
  const tum = [...durum.binalar.binalar, ...durum.binalar.verisiz_binalar];
  const b = tum.find((x) => x.bina_id === id); if (!b) return;
  if (lngLat) {
    H().popupGoster(lngLat, h("div", {}, h("b", {}, b.bina_id), ` · ${b.mahalle}`, h("br"),
      b.kisi_min != null ? `${b.kisi_min}–${b.kisi_max} kişi (%80) · ${b.aktif_hane_min ?? "?"}–${b.aktif_hane_max ?? "?"}/${b.daire_sayisi} hane`
        : "Veri yok, insan olmadığı anlamına gelmez",
      b.veri_yasi_dk != null ? [h("br"), `${b.veri_yasi_dk} dk önceki veri`] : null));
  } else {
    H().binayaOdaklan(b);
  }
  $("#binaBaslik").textContent = `${b.bina_id} · ${b.mahalle}`;
  $("#binaBilgi").textContent = b.kisi_min != null ? `${b.kisi_min}–${b.kisi_max} kişi · ${b.aktif_hane_min ?? "?"}–${b.aktif_hane_max ?? "?"}/${b.daire_sayisi} hane` : "Veri yok, insan olmadığı anlamına gelmez";
  $("#binaDialog").dataset.bina = b.bina_id;
  $("#binaDialog").showModal();
}

$("#binaListe").addEventListener("click", (e) => { const s = e.target.closest("[data-bina]"); if (s) binaSec(s.dataset.bina); });
$("#binaDialog").addEventListener("close", async () => {
  const d = $("#binaDialog"), deger = d.returnValue;
  if (!["yikik", "saglam"].includes(deger)) return;
  const f = new FormData($("#binaForm"));
  try {
    await getir("/api/bina_durumu", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ bina_id: d.dataset.bina, durum: deger, kim: f.get("kim"), gerekce: f.get("gerekce") }) });
    toast(`${d.dataset.bina}: ${deger === "yikik" ? "yıkık" : "sağlam"} bildirildi · denetim kaydına yazıldı`);
    await yenile();
  } catch (err) { toast("Bildirim yapılamadı: " + err.message); }
});

$("#afetForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target), d = $("#afetDugme");
  d.disabled = true; d.textContent = "Kilit açılıyor, model çalışıyor (~5 sn)…";
  try {
    await getir("/api/afet", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kim: f.get("kim"), gerekce: f.get("gerekce") }) });
    toast("Afet ilan edildi · kilit açıldı · denetim kaydına yazıldı");
    await yenile();
    document.getElementById("kim").scrollIntoView({ behavior: "smooth" });
  } catch (err) { toast("Afet ilanı yapılamadı: " + err.message); }
  d.disabled = false; d.textContent = "Afet ilan et · kilidi aç";
});
$("#kapatDugme").addEventListener("click", async () => {
  const f = new FormData($("#afetForm"));
  try { await getir("/api/kapat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kim: f.get("kim"), gerekce: "Normal güne dönüş" }) }); toast("Kilit kapatıldı · bina verisi artık paylaşılmıyor"); await yenile(); }
  catch (err) { toast("Kilit kapatılamadı: " + err.message); }
});

/* ---------- kaydırma: bölüm görünür olunca ---------- */
const gozcu = new IntersectionObserver((girdiler) => {
  for (const g of girdiler) {
    if (!g.isIntersecting) continue;
    g.target.classList.add("gorunur");
    if (g.intersectionRatio > 0.45 && durum.bolum !== g.target.dataset.kamera) bolumeGec(g.target.dataset.kamera);
  }
}, { threshold: [0.15, 0.5] });
document.querySelectorAll(".bolum").forEach((b) => gozcu.observe(b));

/* ---------- yenileme döngüsü ---------- */
async function yenile() {
  try {
    durum.ozet = await getir("/api/ozet");
    durum.binalar = await getir("/api/binalar", {}, { oturum });
  } catch (err) { $("#yenileme").textContent = "Bağlantı yok · " + err.message; return; }
  ustSerit(); girisKpi(); zeminPaneli(); kilitPaneli(); kimPaneli(); isinmaPaneli(); kanitPaneli(); denetimPaneli();
  H()?.veriGuncelle({ ozet: durum.ozet, binalar: durum.binalar });
}

(async () => {
  let altlik = null;
  try { altlik = await getir("/api/harita"); } catch (err) { toast("Harita altlığı yüklenemedi: " + err.message); }
  await H().baslat("harita", { altlik, binaSec,
    onizleme: (harita, dur) => { if (window.araziKur) arazi = window.araziKur(harita, dur); } });
  await yenile();
  bolumeGec("giris");
  setInterval(yenile, YENILEME_MS);
})().catch((err) => toast("Arayüz başlatılamadı: " + err.message));

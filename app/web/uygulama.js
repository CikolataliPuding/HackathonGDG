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
  const o = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)).slice(0, 36);
  sessionStorage.setItem("ayaz-oturum", o); return o;
})();

const durum = { ozet: null, binalar: { acik: false, binalar: [], verisiz_binalar: [] }, bolum: "giris" };
const $ = (s) => document.querySelector(s);
const kacis = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------- harita köprüsü (harita.js, Codex) ---------- */
async function getir(yol, secenek) {
  const r = await fetch(yol, { cache: "no-store", ...secenek });
  const j = await r.json();
  if (!r.ok) throw new Error(j.hata || r.statusText);
  return j;
}
const H = () => window.AyazHarita;
function bolumeGec(ad) {
  durum.bolum = ad;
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
  $("#riskOzet").innerHTML = Object.entries(say).map(([k, v]) => `<div style="--r:${KADEME_RENK[k]}"><strong>${v}</strong><span>${k}</span></div>`).join("");
  $("#mahalleTablo tbody").innerHTML = o.mahalleler.map((m) => `<tr><td>${kacis(m.mahalle)}${m.gaz_var === false ? ' <em class="rozet senaryo">GAZ YOK</em>' : ""}</td><td>${kacis(m.zemin_duyarliligi)}</td>
    <td>${(+m.hasar_olasiligi).toFixed(2)}</td><td>${Math.round(m.ruzgar_sogugu_c)} °C</td><td><span class="kademe" style="--r:${KADEME_RENK[m.risk_kademesi]}">${kacis(m.risk_kademesi)}</span></td></tr>`).join("");
}

function kilitPaneli() {
  const k = durum.ozet.kilit, top = durum.ozet.senaryo.kilit_suresi_dk * 60;
  $("#kilitSure").textContent = `${durum.ozet.senaryo.kilit_suresi_dk} dakikalığına`;
  $("#kilitHalka").style.strokeDashoffset = 326.7 * (1 - (k.acik ? k.kalan_sn / top : 0));
  const dk = Math.ceil(k.kalan_sn / 60);
  $("#kilitKalan").innerHTML = k.acik ? `${Math.floor(dk / 60)}:${String(dk % 60).padStart(2, "0")}<br><small>kalan</small>` : "KAPALI";
  $("#kilitKim").textContent = k.acik ? k.kim : "—";
  $("#kilitGerekce").textContent = k.acik ? k.gerekce : "—";
  $("#kilitBitis").textContent = k.acik && k.bitis ? k.bitis.slice(11, 16) : "—";
  $("#afetDugme").hidden = k.acik; $("#kapatDugme").hidden = !k.acik;
}

function kimPaneli() {
  const { binalar, verisiz_binalar, meta } = durum.binalar;
  if (!binalar.length && !verisiz_binalar.length) return;
  const top = (a) => binalar.reduce((t, b) => t + (b[a] || 0), 0);
  $("#kimSayilar").innerHTML = `
    <div><strong>${top("kisi_min")}–${top("kisi_max")}</strong><span>kişi · bina aralıkları toplamı</span></div>
    <div><strong>${binalar.length}</strong><span>binada tahmin</span></div>
    <div><strong>${verisiz_binalar.length}</strong><span>binada veri yok</span></div>
    <div><strong>${binalar.filter((b) => b.durum === "yikik").length + verisiz_binalar.filter((b) => b.durum === "yikik").length}</strong><span>yıkık bildirildi</span></div>`;
  const enCok = Math.max(1, ...binalar.map((b) => b.kisi_max));
  const satir = (b, verisiz) => {
    const sinif = ["bina", verisiz ? "verisiz" : "", b.durum === "yikik" ? "yikik" : "", b.veri_durumu === "eski" ? "eski" : ""].join(" ");
    const sag = verisiz ? `<span class="yas">${kacis(NEDEN[b.neden] || "veri yok")}</span>`
      : `<div class="aralik"><span class="bant" style="left:${(b.kisi_min / enCok) * 70}%;width:${Math.max(3, ((b.kisi_max - b.kisi_min) / enCok) * 70)}%"></span><span class="yazi">${b.kisi_min}–${b.kisi_max}</span></div>`;
    const orta = verisiz ? `<span class="mah">${kacis(b.mahalle)} · ${b.daire_sayisi} daire</span>`
      : `<span class="mah">${kacis(b.mahalle)} · ${b.aktif_hane_min ?? "?"}–${b.aktif_hane_max ?? "?"}/${b.daire_sayisi} hane</span>`;
    return `<div class="${sinif}" data-bina="${kacis(b.bina_id)}"><span class="kimlik">${kacis(b.bina_id)}</span>${orta}
      <span class="yas">${verisiz ? "Veri yok" : (b.veri_yasi_dk != null ? b.veri_yasi_dk + " dk önceki veri" : "")}</span>${sag}</div>`;
  };
  $("#binaListe").innerHTML = binalar.map((b) => satir(b, false)).join("") + verisiz_binalar.map((b) => satir(b, true)).join("");
  $("#kaynakNot").textContent = (meta?.veri_kaynagi === "lcl_tuketim+sentetik_etiket"
    ? "Tüketim: gerçek Londra kış eğrileri (LCL, CC BY 4.0) · Etiket: sentetik" : "Tüketim ve etiket: sentetik") + " · %80 güven aralığı · aktif hane: kaç hanede biri vardı (bina düzeyi)";
}

function isinmaPaneli() {
  const o = durum.ozet, dol = Object.fromEntries(o.doluluk.map((d) => [d.merkez_id, d]));
  $("#merkezListe").innerHTML = o.merkezler.map((m) => {
    const ic = dol[m.merkez_id]?.iceride ?? 0, oran = m.kapasite ? ic / m.kapasite : 0, dolu = oran >= o.senaryo.doluluk_esigi;
    const et = [m.tur, dolu ? "dolmak üzere" : "", m.jenerator_gerekli ? "jeneratör gerekli" : "", m.erisim_var === false ? "erişim yok" : "", m.bina_kontrolu_gerekli ? "bina kontrolü" : ""].filter(Boolean);
    return `<div class="merkez${dolu ? " dolu" : ""}"><div class="ust"><b>${kacis(m.ad)}</b><span>${kacis(m.merkez_id)} · ${ic}/${m.kapasite} · %${Math.round(oran * 100)}</span></div>
      <div class="cubuk"><i style="width:${Math.min(100, oran * 100)}%"></i></div><div class="etiketler">${et.map((e) => `<em class="${/dolmak|jeneratör|erişim|kontrol/.test(e) ? "uyari" : ""}">${kacis(e)}</em>`).join("")}</div></div>`;
  }).join("");
  $("#uyarilar").innerHTML = o.uyarilar.map((u) => `<li>${kacis(u)}</li>`).join("");
}

function cubukGrafik(el, satirlar, enCok = 1) {
  el.innerHTML = satirlar.map(([ad, v, biz]) => `<div class="c-satir${biz ? " biz" : ""}"><span class="ad">${kacis(ad)}</span><span class="iz"><i data-w="${v == null ? 0 : (v / enCok) * 100}"></i></span><span class="deger">${v == null ? "—" : v.toFixed(3).replace(".", ",")}</span></div>`).join("");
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

function denetimPaneli() {
  const o = durum.ozet, r = o.denetim_dogrulama || {};
  $("#zincirDurum").innerHTML = `<span class="${r.zincir ? "" : "kotu"}">zincir ${r.zincir ? "sağlam" : "kırık"}</span><span class="${r.capa === "uyumsuz" ? "kotu" : ""}">çapa ${kacis(r.capa)}</span>
    <span>${r.kayit_sayisi} kayıt</span>${r.kurcalama ? `<span class="kotu">${r.kurcalama} kurcalama tespiti</span>` : ""}`;
  const ISLEM = { kilit_acildi: "Kilit açıldı", okuma: "Okuma", okuma_reddedildi: "Okuma reddedildi", kilit_kapatildi: "Kilit kapatıldı", kilit_kapandi: "Kilit kendiliğinden kapandı", bina_durumu_bildirildi: "Bina durumu bildirildi", kurcalama_tespit: "Kurcalama tespit edildi" };
  $("#denetimListe").innerHTML = o.denetim.slice().reverse().map((k) => `<li class="${k.islem === "kilit_acildi" ? "acildi" : ""}${k.islem === "kurcalama_tespit" ? " kurcalama" : ""}">
    <div class="z">${kacis((k.zaman || "").replace("T", " "))}</div><div class="i">${kacis(ISLEM[k.islem] || k.islem)}${k.bina_id ? " · " + kacis(k.bina_id) : ""}${k.durum ? " · " + kacis(k.durum) : ""}</div>
    <div class="g">${kacis(k.kim)} — ${kacis(k.gerekce)}</div><div class="h">${kacis((k.ozet || "").slice(0, 12))}…</div></li>`).join("") || "<li><div class='g'>Henüz kayıt yok.</div></li>";
}

function lejantCiz(ad) {
  const s = (renk, metin, ek = "") => `<div><i style="background:${renk};${ek}"></i>${metin}</div>`;
  const ic = {
    giris: [s("#24507a", "Bina · <b>temsili yükseklik</b> (kat verisi yok)"), s("transparent", "Beyaz halkalar: <b>temsili</b> deprem dalgası", "border:1px solid #fff")],
    zemin: [s(RENK.kritik, "Kritik"), s(RENK.yuksek, "Yüksek"), s(RENK.orta, "Orta"), s("transparent", "Gaz kesintisi · <b>senaryo</b>", `border:1.5px dashed ${RENK.senaryo}`)],
    kim: [s(RENK.sicak, "Yükseklik ∝ tahmini kişi (üst sınır)"), s("#d98a2b", "60 dk'dan eski veri"), s(RENK.veriYok, "Veri yok ≠ insan yok"), s(RENK.kritik, "Yıkık bildirildi (saha)")],
    isinma: [s(RENK.mavi, "Merkezde yer var"), s(RENK.sicak, "%90 ve üstü dolu"), s("transparent", "Atama yayı · risk renginde", `border-top:2px dashed ${RENK.kritik};height:0`)],
  };
  ic.kilit = ic.kim; ic.denetim = ic.kim; ic.kanit = ic.isinma; ic.yol = ic.giris;
  $("#lejant").innerHTML = `<h4>Lejant</h4>${(ic[ad] || []).join("")}`;
}

/* ---------- etkileşim ---------- */
function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("goster"); clearTimeout(t._z); t._z = setTimeout(() => t.classList.remove("goster"), 3200); }

function binaSec(id, lngLat) {
  const tum = [...durum.binalar.binalar, ...durum.binalar.verisiz_binalar];
  const b = tum.find((x) => x.bina_id === id); if (!b) return;
  if (lngLat) {
    H().popupGoster(lngLat, 
      `<b>${kacis(b.bina_id)}</b> · ${kacis(b.mahalle)}<br>${b.kisi_min != null ? `${b.kisi_min}–${b.kisi_max} kişi (%80) · ${b.aktif_hane_min ?? "?"}–${b.aktif_hane_max ?? "?"}/${b.daire_sayisi} hane` : "Veri yok, insan olmadığı anlamına gelmez"}${b.veri_yasi_dk != null ? `<br>${b.veri_yasi_dk} dk önceki veri` : ""}`);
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
    durum.binalar = await getir(`/api/binalar?oturum=${encodeURIComponent(oturum)}`);
  } catch (err) { $("#yenileme").textContent = "Bağlantı yok · " + err.message; return; }
  ustSerit(); girisKpi(); zeminPaneli(); kilitPaneli(); kimPaneli(); isinmaPaneli(); kanitPaneli(); denetimPaneli();
  H()?.veriGuncelle({ ozet: durum.ozet, binalar: durum.binalar });
}

(async () => {
  let altlik = null;
  try { altlik = await getir("/api/harita"); } catch (err) { toast("Harita altlığı yüklenemedi: " + err.message); }
  await H().baslat("harita", { altlik, binaSec });
  await yenile();
  bolumeGec("giris");
  setInterval(yenile, YENILEME_MS);
})();

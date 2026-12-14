/* AYAZ · Harita ve 3D katmanı (Codex sorumluluğunda) — sözleşme: docs/VISUAL_INTEGRATION_CONTRACT.md
 * Bu dosya DOM'a sadece #harita kabına ve MapLibre işaretlerine dokunur; panel/akış uygulama.js'tedir.
 * Dışa açık arayüz: window.AyazHarita = { baslat, veriGuncelle, bolumeGec, binayaOdaklan, popupGoster }.
 * Yükseklikler TEMSİLİDİR (gerçek kat verisi yok). Deprem dalgası TEMSİLİDİR. */
"use strict";
(() => {
const RENK = {
  kritik: "#e5484d", yuksek: "#f76b15", orta: "#ffc53d", sicak: "#f2a541", sicakAcik: "#f7c987",
  veriYok: "#8b97a3", mavi: "#3e8ef7", senaryo: "#9b8afb", bina: "#1b3a58", binaUst: "#24507a", yol: "#2f5a80",
};
const KADEME_RENK = { "Kritik": RENK.kritik, "Yüksek": RENK.yuksek, "Orta": RENK.orta };
const durum = { ozet: null, binalar: { acik: false, binalar: [], verisiz_binalar: [] }, bolum: "giris", ayakIzleri: [], merkez: [39.4895, 39.7478] };
const geriCagri = {};
let harita, ucus, popup, bilgi, kilitSaat;
const azalt = matchMedia("(prefers-reduced-motion: reduce)");
const kok = new URL(".", document.currentScript.src);
const css = document.createElement("link");
css.rel = "stylesheet";
css.href = new URL("gorsel.css", kok);
document.head.append(css);
const motor = document.createElement("script");
motor.src = new URL("vendor/gsap.min.js", kok);
document.head.append(motor);

function ucur(center, zoom, pitch, bearing, duration = 2600) {
  ucus?.kill();
  harita.stop();
  const w = harita.getContainer().clientWidth;
  const padding = {left: w > 900 ? Math.min(720, Math.round(w * .46)) : 0};
  const hedef = {center, zoom, pitch, bearing, padding};
  if (azalt.matches) return harita.jumpTo(hedef);
  // Kamera uçuşu MapLibre flyTo ile (tarayıcıda doğrulandı); GSAP sürümü hedef yakınlaştırmaya
  // ulaşmıyordu. GSAP diğer efektler için yüklü kalır. Geri almak için AYAZ_GSAP_KAMERA = true.
  if (!window.gsap || !window.AYAZ_GSAP_KAMERA) return harita.flyTo({...hedef, duration, curve: 1.35});
  const bas = harita.getCenter();
  const poz = {x: bas.lng, y: bas.lat, z: harita.getZoom(), p: harita.getPitch(),
    b: harita.getBearing(), l: harita.getPadding().left, t: 0};
  const yay = Math.min(.85, Math.hypot(center[0]-poz.x, center[1]-poz.y)*45);
  ucus = gsap.to(poz, {
    x:center[0], y:center[1], z:zoom, p:pitch, l:padding.left, t:1,
    b:poz.b + ((bearing - poz.b + 540) % 360 - 180),
    duration:duration/1000, ease:"power2.inOut",
    onUpdate:()=>harita.jumpTo({center:[poz.x,poz.y], pitch:poz.p, bearing:poz.b,
      padding:{left:poz.l}, zoom:poz.z-yay*Math.sin(Math.PI*poz.t)})
  });
}

/* ---------- geometri yardımcıları ---------- */
const M_ENLEM = 111320;
function daire(lon, lat, r, n = 48) {
  const k = [];
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * Math.PI * 2;
    k.push([lon + (r * Math.cos(a)) / (M_ENLEM * Math.cos((lat * Math.PI) / 180)), lat + (r * Math.sin(a)) / M_ENLEM]);
  }
  k[n] = k[0];
  return { type: "Polygon", coordinates: [k] };
}
function alanVeMerkez(halka) {
  const lat0 = (halka[0][1] * Math.PI) / 180;
  let a = 0, cx = 0, cy = 0;
  for (let i = 0; i < halka.length - 1; i++) {
    const [x1, y1] = [halka[i][0] * M_ENLEM * Math.cos(lat0), halka[i][1] * M_ENLEM];
    const [x2, y2] = [halka[i + 1][0] * M_ENLEM * Math.cos(lat0), halka[i + 1][1] * M_ENLEM];
    const c = x1 * y2 - x2 * y1; a += c; cx += (x1 + x2) * c; cy += (y1 + y2) * c;
  }
  a /= 2;
  if (Math.abs(a) < 1e-6) return { alan: 0, lon: halka[0][0], lat: halka[0][1] };
  return { alan: Math.abs(a), lon: cx / (6 * a) / (M_ENLEM * Math.cos(lat0)), lat: cy / (6 * a) / M_ENLEM };
}
const fc = (features) => ({ type: "FeatureCollection", features });

/* ---------- harita ---------- */
function haritaKur(kap) {
harita = new maplibregl.Map({
  container: kap,
  style: { version: 8, sources: {}, layers: [{ id: "zemin", type: "background", paint: { "background-color": "#07131f" } }] },
  center: durum.merkez, zoom: 12.4, pitch: 32, bearing: -24, maxPitch: 78, antialias: true, attributionControl: false,
});
harita.scrollZoom.disable();            // sayfa kaydırması anlatımı sürer; yakınlaştırma için +/- ya da çift tık
harita.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
harita.addControl(new maplibregl.ScaleControl({maxWidth:110}), "top-right");
bilgi = document.createElement("div");
bilgi.className = "ayaz-not";
harita.getContainer().append(bilgi);
for (const e of ["pointerdown","keydown","wheel"]) {
  harita.getContainer().addEventListener(e, () => { ucus?.kill(); cancelAnimationFrame(yorunge); }, {passive:true});
}
azalt.addEventListener("change", () => bolumeGec(durum.bolum));
}

const etiketler = new Map();
function altlikKatmanlari(geo) {
  const binalar = [], yollar = [], adlar = [];
  for (const f of geo.features || []) {
    const t = f.properties?.tur;
    if (t === "bina" && f.geometry.type === "Polygon") {
      const { alan, lon, lat } = alanVeMerkez(f.geometry.coordinates[0]);
      const kat = Math.max(1, Math.min(7, Math.round(Math.sqrt(alan) / 5)));      // TEMSİLİ yükseklik
      binalar.push({ type: "Feature", geometry: f.geometry, properties: { h: kat * 3.2, alan } });
      durum.ayakIzleri.push({ lon, lat, geometri: f.geometry, kat });
    } else if (t === "yol") yollar.push(f);
    else if (t === "mahalle") adlar.push(f);
  }
  harita.addSource("osm-bina", { type: "geojson", data: fc(binalar) });
  harita.addSource("osm-yol", { type: "geojson", data: fc(yollar) });
  harita.addLayer({ id: "yol-golge", type: "line", source: "osm-yol", paint: { "line-color": "#020a12", "line-width": ["case", ["get", "ana"], 9, 5], "line-blur": 6, "line-opacity": 0.6 } });
  harita.addLayer({id:"bulvar-isik",type:"line",source:"osm-yol",filter:["==",["get","ana"],true],
    paint:{"line-color":"#3e8ef7","line-width":14,"line-blur":12,"line-opacity":.32}});
  harita.addLayer({ id: "yol", type: "line", source: "osm-yol", layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": ["case", ["get", "ana"], "#3b6a94", RENK.yol], "line-width": ["interpolate", ["linear"], ["zoom"], 13, ["case", ["get", "ana"], 2, 0.8], 17, ["case", ["get", "ana"], 9, 4]] } });
  harita.addLayer({id:"yol-aks",type:"line",source:"osm-yol",minzoom:15,
    filter:["==",["get","ana"],true],paint:{"line-color":"#a9c7de","line-width":1,"line-dasharray":[5,4]}});
  harita.addLayer({id:"golge",type:"fill",source:"osm-bina",layout:{visibility:"none"},
    paint:{"fill-color":"#020912","fill-opacity":.65,"fill-translate":[5,4]}});
  harita.addLayer({ id: "osm-bina-3d", layout:{visibility:"none"}, type: "fill-extrusion", source: "osm-bina",
    paint: { "fill-extrusion-color": ["interpolate", ["linear"], ["get", "h"], 3, "#152f48", 22, "#24507a"],
      "fill-extrusion-height": ["get", "h"], "fill-extrusion-base": 0, "fill-extrusion-opacity": 0.92, "fill-extrusion-vertical-gradient": true } });
  for (const f of adlar) {
    const el = document.createElement("div"); el.className = "etiket-mahalle"; el.textContent = f.properties.ad;
    etiketler.set(f.properties.ad, el);
    new maplibregl.Marker({ element: el }).setLngLat(f.geometry.coordinates).addTo(harita);
  }
  harita.setLight({ anchor: "viewport", color: "#d6e8ff", intensity: 0.42, position: [1.4, 205, 38] });
}

function veriKatmanlari() {
  const bos = fc([]);
  for (const id of ["risk", "kesinti", "ayaz-bina", "merkez", "atama", "dalga", "akim"]) harita.addSource(id, { type: "geojson", data: bos });
  harita.addLayer({ id: "risk-dolgu", type: "fill", source: "risk", paint: { "fill-color": ["get", "renk"], "fill-opacity": 0.2 } }, "osm-bina-3d");
  harita.addLayer({ id: "risk-cizgi", type: "line", source: "risk", paint: { "line-color": ["get", "renk"], "line-width": 1.6, "line-opacity": 0.85 } });
  harita.addLayer({ id: "kesinti", type: "line", source: "kesinti", paint: { "line-color": RENK.senaryo, "line-width": 2, "line-dasharray": [2, 2] } });
  harita.addLayer({ id: "dalga", type: "line", source: "dalga", paint: { "line-color": "#ffffff", "line-width": 1.4, "line-opacity": ["get", "op"] } });
  harita.addLayer({ id: "atama", type: "line", source: "atama", layout: { "line-cap": "round" },
    paint: { "line-color": ["get", "renk"], "line-width": 2.4, "line-opacity": 0.9, "line-dasharray": [1.5, 1.5] } });
  harita.addLayer({id:"akim",type:"circle",source:"akim",paint:{"circle-radius":4,
    "circle-color":"#e8f1f8","circle-stroke-color":"#3e8ef7","circle-stroke-width":2}});
  harita.addLayer({id:"kabuk",type:"fill-extrusion",source:"ayaz-bina",
    paint:{"fill-extrusion-color":["get","renk"],"fill-extrusion-base":["get","min"],
      "fill-extrusion-height":["get","h"],"fill-extrusion-opacity":.42}});
  harita.addLayer({ id: "ayaz-bina", type: "fill-extrusion", source: "ayaz-bina",
    paint: { "fill-extrusion-color": ["get", "renk"], "fill-extrusion-height": ["get", "min"], "fill-extrusion-opacity": 0.95, "fill-extrusion-vertical-gradient": true } });
  harita.addLayer({ id: "merkez", type: "fill-extrusion", source: "merkez",
    paint: { "fill-extrusion-color": ["get", "renk"], "fill-extrusion-height": ["get", "h"], "fill-extrusion-base": 0, "fill-extrusion-opacity": 0.9 } });
  harita.on("click", ["ayaz-bina","kabuk"], (e) => durum.binalar.acik && geriCagri.binaSec?.(e.features[0].properties.bina_id, e.lngLat));
  harita.on("mouseenter", "ayaz-bina", () => (harita.getCanvas().style.cursor = "pointer"));
  harita.on("mouseleave", "ayaz-bina", () => (harita.getCanvas().style.cursor = ""));
}

/* ---------- bölümler: kamera + katmanlar ---------- */
const KAMERA = {
  giris:   { zoom: 13.95, pitch: 60, bearing: -28, gorunur: ["risk-dolgu", "risk-cizgi", "dalga"] },
  zemin:   { zoom: 14.3, pitch: 48, bearing: 12, gorunur: ["risk-dolgu", "risk-cizgi", "kesinti"] },
  kilit:   { zoom: 15.1, pitch: 64, bearing: 38, gorunur: ["ayaz-bina"] },
  kim:     { zoom: 16.1, pitch: 66, bearing: -32, gorunur: ["ayaz-bina", "risk-cizgi"], odak: "bina" },
  isinma:  { zoom: 13.55, pitch: 52, bearing: 6, gorunur: ["merkez", "atama", "risk-cizgi"] },
  kanit:   { zoom: 13.9, pitch: 36, bearing: -10, gorunur: ["ayaz-bina", "merkez"] },
  denetim: { zoom: 15.2, pitch: 72, bearing: 64, gorunur: ["ayaz-bina"] },
  yol:     { zoom: 13.2, pitch: 20, bearing: 0, gorunur: [] },
};
const VERI_KATMANLARI = ["risk-dolgu", "risk-cizgi", "kesinti", "dalga", "atama", "ayaz-bina", "merkez"];

function gorunurluk() {
  const ad = durum.bolum;
  const aktif = new Set(KAMERA[ad].gorunur);
  if (!aktif.has("ayaz-bina")) popup?.remove();
  if (aktif.has("atama")) aktif.add("akim");
  if (aktif.has("ayaz-bina") && durum.binalar.acik) {
    for (const id of ["kabuk","golge","osm-bina-3d"]) aktif.add(id);
  } else aktif.delete("ayaz-bina");
  for (const id of [...VERI_KATMANLARI,"kabuk","golge","osm-bina-3d","akim"]) {
    const v = aktif.has(id) ? "visible" : "none";
    if (harita.getLayoutProperty(id,"visibility") !== v) harita.setLayoutProperty(id,"visibility",v);
  }
  for (const m of merkezIsaretleri) m.getElement().hidden = !aktif.has("merkez");
  harita.getContainer().dataset.sahne = ad;
  bilgi.textContent = aktif.has("ayaz-bina") ? "Bina yüksekliği temsili · Dolu / saydam bölüm = alt / üst sınır"
    : ad === "isinma" ? "Atama yönü · Yol güzergâhı değildir"
    : ad === "zemin" ? "Zemin duyarlılığı ağırlığı · Kesikli halka gaz kesintisi senaryosunu gösterir"
    : ad === "giris" ? "Senaryo · Temsili deprem dalgası"
    : ad === "yol" ? "" : "Bina katmanı kilitli";
}

let yorunge, akim, yaylar = [];
function bolumeGec(ad) {
  if (!KAMERA[ad]) return;
  durum.bolum = ad;
  if (!harita?.getSource("akim")) return;
  cancelAnimationFrame(yorunge);
  cancelAnimationFrame(akim);
  cancelAnimationFrame(dalgaZaman);
  harita.getSource("dalga").setData(fc([]));
  harita.getSource("akim").setData(fc([]));
  popup?.remove();
  gorunurluk();
  const k = KAMERA[ad];
  const b = k.odak && durum.binalar.acik && durum.binalar.binalar[0];
  ucur(b ? [b.lon,b.lat] : durum.merkez, k.zoom,k.pitch,k.bearing);
  if (azalt.matches) return;
  if (ad === "giris") {
    dalgaBaslat();
    const bas = performance.now()+2700;
    function don(t) {
      if (t>bas && !harita.isMoving()) harita.setBearing(k.bearing+6*Math.sin((t-bas)/11000));
      yorunge=requestAnimationFrame(don);
    }
    yorunge=requestAnimationFrame(don);
  }
  if (ad === "isinma") {
    let son = 0;
    function akis(t) {
      if (t-son>50 && yaylar.length) {
        son=t;
        harita.getSource("akim").setData(fc(yaylar.map((yay,i)=>{
          const u=((t/4000+i*.37)%1)*24, j=Math.floor(u);
          const coordinates=yay[j].map((x,d)=>x+(yay[j+1][d]-x)*(u-j));
          return {type:"Feature",properties:{},geometry:{type:"Point",coordinates}};
        })));
      }
      akim=requestAnimationFrame(akis);
    }
    akim=requestAnimationFrame(akis);
  }
}

let dalgaZaman = null;
function dalgaBaslat() {             // TEMSİLİ deprem dalgası: tek sefer, hız/şiddet iddiası yok
  const merkez = durum.merkez, bas = performance.now();
  cancelAnimationFrame(dalgaZaman);
  const ciz = (t) => {
    const g = (t - bas) / 4200;
    if (g > 1) { harita.getSource("dalga")?.setData(fc([])); return; }
    const halkalar = [0, 0.22, 0.44].map((ofs) => {
      const p = Math.max(0, Math.min(1, (g - ofs) / 0.56));
      return { type: "Feature", properties: { op: 0.75 * (1 - p) }, geometry: { type: "LineString", coordinates: daire(merkez[0], merkez[1], 150 + p * 2600, 96).coordinates[0] } };
    });
    harita.getSource("dalga")?.setData(fc(halkalar));
    dalgaZaman = requestAnimationFrame(ciz);
  };
  dalgaZaman = requestAnimationFrame(ciz);
}

/* ---------- veri -> harita ---------- */
function enYakinAyakIzi(lon, lat) {
  let en = null, enD = Infinity;
  for (const a of durum.ayakIzleri) {
    const d = (a.lon - lon) ** 2 + ((a.lat - lat) * 1.3) ** 2;
    if (d < enD) { enD = d; en = a; }
  }
  return enD < 4e-8 ? en : null;      // ~20 m
}

function binaRenk(b) {
  if (b.durum === "yikik") return RENK.kritik;
  if (b.verisiz) return RENK.veriYok;
  if (b.veri_durumu === "eski") return "#d98a2b";
  return RENK.sicak;
}

function binalariCiz() {
  const { binalar, verisiz_binalar } = durum.binalar;
  if (!durum.binalar.acik) {
    popup?.remove();
    harita.getSource("ayaz-bina").setData(fc([]));
    return;
  }
  const ozellik = [...binalar, ...verisiz_binalar.map((b) => ({ ...b, verisiz: true }))].map((b) => {
    const ai = enYakinAyakIzi(b.lon, b.lat);
    const geometri = ai ? ai.geometri : daire(b.lon, b.lat, 9, 6);
    const taban = ai ? ai.kat*3.2+1 : 12;
    const h = taban + (b.kisi_max || 0) * 1.4;
    const min = taban + (b.kisi_min || 0) * 1.4;
    return { type: "Feature", geometry: geometri, properties: { bina_id: b.bina_id, h, min, renk: binaRenk(b) } };
  });
  harita.getSource("ayaz-bina")?.setData(fc(ozellik));
}

function ozetiCiz() {
  const o = durum.ozet;
  const mah = o.mahalleler.filter((m) => m.lat);
  for (const m of mah) {
    const el = etiketler.get(m.mahalle);
    if (!el) continue;
    const etiket = document.createElement("small");
    etiket.textContent = m.risk_kademesi + " · " + (m.zemin_agirligi?.toLocaleString("tr-TR") ?? "—");
    etiket.style.color = KADEME_RENK[m.risk_kademesi];
    el.replaceChildren(m.mahalle,etiket);
  }
  harita.getSource("risk")?.setData(fc(mah.map((m) => ({ type: "Feature", geometry: daire(m.lon, m.lat, 360), properties: { renk: KADEME_RENK[m.risk_kademesi] || RENK.orta } }))));
  harita.getSource("kesinti")?.setData(fc(mah.filter((m) => m.gaz_var === false).map((m) => ({ type: "Feature", geometry: { type: "LineString", coordinates: daire(m.lon, m.lat, 420).coordinates[0] }, properties: {} }))));
  const dol = Object.fromEntries(o.doluluk.map((d) => [d.merkez_id, d]));
  harita.getSource("merkez")?.setData(fc(o.merkezler.map((m) => {
    const sayi = dol[m.merkez_id]?.iceride;
    const oran = m.kapasite && Number.isFinite(sayi) ? sayi / m.kapasite : null;
    return { type: "Feature", geometry: daire(m.lon, m.lat, 26, 32), properties: { h: 12 + Math.min(oran, 1.2) * 160, renk: oran === null ? RENK.veriYok : oran >= o.senaryo.doluluk_esigi ? RENK.sicak : RENK.mavi } };
  })));
  const mk = Object.fromEntries(mah.map((m) => [m.mahalle, [m.lon, m.lat]]));
  const mz = Object.fromEntries(o.merkezler.map((m) => [m.merkez_id, [m.lon, m.lat]]));
  yaylar = [];
  harita.getSource("atama")?.setData(fc(o.atamalar.filter((a) => mk[a.mahalle] && mz[a.merkez_id]).map((a) => {
    const [x1, y1] = mk[a.mahalle], [x2, y2] = mz[a.merkez_id];
    const yay = Array.from({ length: 25 }, (_, i) => { const t = i / 24; return [x1 + (x2 - x1) * t, y1 + (y2 - y1) * t + Math.sin(Math.PI * t) * 0.0016]; });
    yaylar.push(yay);
    return { type: "Feature", geometry: { type: "LineString", coordinates: yay }, properties: { renk: KADEME_RENK[a.risk_kademesi] || RENK.orta } };
  })));
  merkezEtiketleri(o);
}

let merkezIsaretleri = [];
function merkezEtiketleri(o) {
  merkezIsaretleri.forEach((m) => m.remove());
  const dol = Object.fromEntries(o.doluluk.map((d) => [d.merkez_id, d]));
  merkezIsaretleri = o.merkezler.map((m) => {
    const el = document.createElement("div"); el.className = "etiket-merkez";
    const sayi = dol[m.merkez_id]?.iceride;
    const oran = m.kapasite ? sayi/m.kapasite : NaN;
    el.style.setProperty("--oran", Number.isFinite(oran) ? Math.min(100,100*oran)+"%" : "0%");
    el.style.setProperty("--oran-renk", oran >= o.senaryo.doluluk_esigi ? RENK.sicak : RENK.mavi);
    el.textContent = m.merkez_id+" · "+(Number.isFinite(oran) ? "%"+Math.round(100*oran) : "Veri yok");
    if (m.erisim_var === false) el.textContent += " · Erişim yok";
    return new maplibregl.Marker({ element: el, offset:[0,m.erisim_var === false ? 22 : -30] }).setLngLat([m.lon, m.lat]).addTo(harita);
  });

}


/* ---------- dışa açık arayüz ---------- */
window.AyazHarita = {
  /** Haritayı kurar, OSM altlığını çizer. Promise döner (yüklenince). */
  baslat(kap, { altlik, binaSec, onizleme } = {}) {
    geriCagri.binaSec = binaSec;
    haritaKur(kap);
    return new Promise((coz) => harita.on("load", () => {
      altlikKatmanlari(altlik || {});
      veriKatmanlari();
      gorunurluk();
      onizleme?.(harita, () => { ucus?.kill(); cancelAnimationFrame(yorunge); });   // yalnız ön izleme kullanır
      coz();
    }));
  },
  /** /api/ozet ve /api/binalar yanıtlarıyla katmanları günceller (kamera yerinde kalır). */
  veriGuncelle({ ozet, binalar }) {
    if (ozet) {
      durum.ozet = ozet;
      const m = ozet.mahalleler.filter((x) => x.lat);
      if (m.length) durum.merkez = [m.reduce((t, x) => t + x.lon, 0) / m.length, m.reduce((t, x) => t + x.lat, 0) / m.length];
    }
    const acik = (binalar?.acik ?? durum.binalar.acik) && durum.ozet?.kilit?.acik !== false && durum.ozet?.kilit?.kalan_sn !== 0;
    if (ozet?.kilit) {
      clearTimeout(kilitSaat);
      if (ozet.kilit.acik && Number.isFinite(ozet.kilit.kalan_sn)) {
        kilitSaat = setTimeout(() => {
          durum.ozet = {...durum.ozet, kilit:{acik:false}};
          window.AyazHarita.veriGuncelle({binalar:{acik:false}});
        }, Math.max(0,ozet.kilit.kalan_sn)*1000);
      }
    }
    const once = durum.binalar;
    durum.binalar = acik ? (binalar || once) : {acik:false,binalar:[],verisiz_binalar:[]};
    if (!harita?.getSource("akim")) return;
    if (ozet) {
      const imza = JSON.stringify([ozet.mahalleler,ozet.merkezler,ozet.atamalar,ozet.doluluk,ozet.senaryo.doluluk_esigi]);
      if (imza !== durum.imza) ozetiCiz();
      durum.imza = imza;
    }
    if (JSON.stringify(once) !== JSON.stringify(durum.binalar)) binalariCiz();
    gorunurluk();
  },
  /** "giris" | "zemin" | "kilit" | "kim" | "isinma" | "kanit" | "denetim" | "yol" */
  bolumeGec,
  /** Bir binaya sinematik yaklaşma. */
  binayaOdaklan(b) {
    if (durum.binalar.acik) ucur([b.lon,b.lat],17.2,68,harita.getBearing()+20,1900);
  },
  /** İçerik DOM düğümü olarak gelir (innerHTML yok, sözleşme §3). */
  popupGoster(lngLat, dugum) {
    if (!durum.binalar.acik) return;
    popup?.remove();
    popup = new maplibregl.Popup({closeButton:false,offset:12}).setLngLat(lngLat).setDOMContent(dugum).addTo(harita);
  },
};
})();

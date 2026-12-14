"""AYAZ komuta merkezi arayüzü.

Çalıştırma (repo kökünden): streamlit run app/streamlit_app.py
Veri her zaman önce data/shared/'dan, yoksa data/mock/'tan okunur.

- #16 DEPREM düğmesi afet ilanını tetikler (onay penceresi, kim / gerekçe); "Normal gün" kilidi kapatır.
- #17 Kartlar, harita işaretleri ve panel config.ARAYUZ_YENILEME_SN saniyede bir kendiliğinden
  yenilenir; harita baştan çizilmez (yakınlaştırma ve konum korunur).
- #19 Komuta merkezi yerleşimi: üst şerit, 4 özet kart, büyük harita + yan panel, sunum modu.
- #20 İnternetsiz: sokak haritası yok (altlık data/*/harita.geojson), Leaflet app/static/'ten gelir.

Gizlilik (CLAUDE.md 5.1): bina verisi sadece DEPREM + afet ilanı + açık kilitte gösterilir;
ekranda göstermek oturum ve kilit açılışı başına bir okuma kaydı düşer.
"""
from __future__ import annotations

import base64
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import config
from modules.ortak.harita import altlik_ekle
from modules.ortak.io import DOSYALAR, oku_json

# --- Görünüm sabitleri (taslak/ayaz_komuta_merkezi.html) ---------------------------------
RISK_RENK = {"Kritik": "#ff4d4d", "Yüksek": "#ff9f43", "Orta": "#ffd166"}
VERI_YOK_RENK = "#9ca3af"
ESKI_VERI_RENK = "#d97706"          # turuncu kenar: eski sayaç verisi (#26)
BINA_RENK = "#0a2540"
# Merkez doluluğu: renk körlerine uygun mavi / turuncu (kırmızı-yeşil değil) + metin etiketi
MERKEZ_UYGUN_RENK, MERKEZ_DOLU_RENK = "#2563eb", "#f59e0b"
VERI_YOK_METNI = "Veri yok, insan olmadığı anlamına gelmez"
NEDEN_METNI = {
    "sayac_verisi_yok": "sayaç verisi yok",
    "sayac_arizali": "sayaç arızalı",
    "abonelik_yok": "abonelik kaydı yok",
}
KATMANLAR = ["Mahalle riski", "Binalar", "Merkezler", "Atamalar"]
PANELLER = ["Kim nerede?", "Risk", "Merkezler", "Denetim kaydı", "Kamera"]
ODAK = (39.7475, 39.4900)
VARSAYILAN_KIM, VARSAYILAN_GEREKCE = "AFAD-Koordinasyon", "Afet ilanı"
ARAYUZ_KIM = "Koordinasyon arayüzü"

# Sunum modu: taslaktaki 6 adım
ADIMLAR = [
    {"metin": "Normal bir kış gecesi. Akıllı sayaç verisi kilitli: kimse kimin evde olduğunu göremez.",
     "deprem": False, "katmanlar": KATMANLAR, "panel": "Kim nerede?", "odak": (ODAK, 15)},
    {"metin": "03:00, deprem. Afet ilanıyla kilit açılır ve bu okuma denetim kaydına düşer.",
     "deprem": True, "katmanlar": ["Merkezler"], "panel": "Denetim kaydı"},
    {"metin": "Zemin duyarlılığına göre mahalle riski. Rüzgâr soğuğunda kritik mahalleler öne çıkar.",
     "katmanlar": ["Mahalle riski", "Merkezler"], "panel": "Risk"},
    {"metin": "Kim nerede? Her binada kişi sayısı aralık olarak. Gri binalarda veri yok, ama bu boş "
              "oldukları anlamına gelmez.",
     "katmanlar": ["Mahalle riski", "Binalar", "Merkezler"], "panel": "Kim nerede?",
     "odak": ((39.7455, 39.4890), 16)},
    {"metin": "Isınma merkezlerine yönlendirme. Önce kritik mahalleler; %90 dolan merkezden sonrakine geçilir.",
     "katmanlar": KATMANLAR, "panel": "Merkezler", "odak": (ODAK, 15)},
    {"metin": "Merkez kapısındaki kamera kimseyi kaydetmeden sayar. Sunucuya sadece sayılar gider.",
     "panel": "Kamera"},
]

st.set_page_config(page_title="AYAZ", layout="wide")
st.markdown("""
<style>
.block-container{padding-top:3.2rem}
.serit{border-radius:10px;padding:10px 18px;margin-bottom:8px;display:flex;justify-content:space-between;
       align-items:center;flex-wrap:wrap;gap:6px 18px}
.serit b{font-size:22px;letter-spacing:.04em}
.serit span{font-size:15px}
.serit.normal{background:#12355c;border:1px solid #24496f;color:#f4f8fc}
.serit.deprem{background:#7f1d1d;border:1px solid #ff4d4d;color:#fff}
.kartlar{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:4px 0 10px}
.kart{border:1px solid #24496f;border-radius:10px;padding:10px 16px}
.kart span{display:block;opacity:.75;font-size:13px}
.kart strong{display:block;font-size:28px;font-weight:300;line-height:1.2}
.kart small{opacity:.75;font-size:12px}
.kart.vurgu strong{color:#ff5c8a}
@media (max-width:900px){.kartlar{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
""", unsafe_allow_html=True)


# --- Veri ve kilit ----------------------------------------------------------------------
def veriyi_yukle() -> tuple[dict, dict]:
    veri, kaynak = {}, {}
    for ad in DOSYALAR:
        veri[ad], kaynak[ad] = oku_json(ad)
    return veri, kaynak


def kilit_suresi_doldu(bina_meta: dict) -> bool:
    """binalar.json'daki meta.kilit_bitis geçtiyse True (5.1.5: kilit kendiliğinden kapanır)."""
    bitis = bina_meta.get("kilit_bitis")
    if not bitis:
        return False
    try:
        return datetime.now() >= datetime.fromisoformat(bitis)
    except ValueError:
        return True  # okunamayan bitiş saati: gizlilik için kapalı say


def sayac_modulleri():
    """Rol 2'nin kilit (denetim kaydına yazan tek kapı) ve yayın modülleri. Yoksa (None, None)."""
    try:
        from modules.sayac import kilit
        from modules.sayac import run as sayac_run
    except ImportError:
        return None, None
    return kilit, sayac_run


KILIT, SAYAC_RUN = sayac_modulleri()


def bina_okumasini_kaydet(kilit_bitis: str | None) -> None:
    """Bina verisi ekranda gösterildiğinde denetim kaydına bir okuma düşer (5.1.4).

    Arayüz birkaç saniyede bir yenilendiği için her yenilemede değil, oturum ve kilit
    açılışı başına bir kez kaydedilir.
    """
    anahtar = f"bina_okuma_kaydi_{kilit_bitis}"
    if st.session_state.get(anahtar):
        return
    KILIT.binalari_oku(kim=ARAYUZ_KIM, gerekce="Kim nerede? görüntüleme")
    st.session_state[anahtar] = True


def veri_yasi_metni(bina: dict, html: bool = False) -> str:
    """#26: "x dk önceki veri" (verinin yaşı; hayatta kalma süresi değil). Alan yoksa boş."""
    dk = bina.get("veri_yasi_dk")
    if dk is None:
        return ""
    metin = f"{dk} dk önceki veri" + (" (eski)" if bina.get("veri_durumu") == "eski" else "")
    return f"<br>{metin}" if html else f" · {metin}"


def kalan_metni(kalan: timedelta) -> str:
    dk = int(kalan.total_seconds() // 60)
    return f"{dk // 60} sa {dk % 60} dk" if dk >= 60 else f"{dk} dk"


# --- Afet ilanı / normal gün (#16) --------------------------------------------------------
def toplanmayi_yeniden_calistir() -> tuple[bool, str]:
    """Nüfus sayaçtan geldiği için afet ilanından sonra toplanma yeniden çalışır."""
    try:
        sonuc = subprocess.run([sys.executable, "-m", "modules.toplanma.run", "--cevrimdisi"],
                               cwd=KOK, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return sonuc.returncode == 0, (sonuc.stderr or sonuc.stdout)[-300:]


def afet_ilan_et(kim: str, gerekce: str) -> None:
    KILIT.afet_ilan_et(kim, gerekce)
    SAYAC_RUN.yayinla()                       # modeli çalıştırır, kayıtlı okumayla binaları yayınlar
    SAYAC_RUN.arka_planda_izle()              # arayüz kapansa da süre dolunca binalar.json boşalır
    ok, mesaj = toplanmayi_yeniden_calistir()
    if not ok:
        st.session_state["_uyari"] = f"Toplanma yeniden çalıştırılamadı: {mesaj}"


def normal_gune_don() -> None:
    if KILIT.acik_mi():
        KILIT.kilidi_kapat(ARAYUZ_KIM, "Normal güne dönüş")
        toplanmayi_yeniden_calistir()


def _ayarla(anahtar: str, deger) -> None:
    """Widget değerini bir sonraki çalıştırmada, widget oluşturulmadan önce ayarlar."""
    st.session_state[f"_ayarla_{anahtar}"] = deger


def _ayarlananlari_uygula() -> None:
    for anahtar in ("deprem", "katmanlar", "panel"):
        if f"_ayarla_{anahtar}" in st.session_state:
            st.session_state[anahtar] = st.session_state.pop(f"_ayarla_{anahtar}")


def _deprem_degisti() -> None:
    if KILIT is None:
        return                                # sadece mock: anahtar yalnızca görünümü değiştirir
    if st.session_state["deprem"]:
        if not KILIT.acik_mi():
            st.session_state["deprem"] = False   # onaylanana kadar Normal gün kalsın
            st.session_state["afet_onayi"] = True
    else:
        normal_gune_don()


def _onay_iptal() -> None:
    st.session_state["afet_onayi"] = False


@st.dialog("Afet ilanı", on_dismiss=_onay_iptal)
def afet_onayi() -> None:
    st.write("DEPREM moduna geçmek **acil durum kilidini açar**: bina düzeyinde doluluk tahmini "
             f"{config.KILIT_SURESI_DK} dakikalığına paylaşılır, süre dolunca kendiliğinden kapanır. "
             "Bu işlem ve her okuma denetim kaydına yazılır.")
    kim = st.text_input("Kim", VARSAYILAN_KIM)
    gerekce = st.text_input("Gerekçe", VARSAYILAN_GEREKCE)
    sol, sag = st.columns(2)
    if sol.button("Afet ilan et", type="primary", disabled=not (kim.strip() and gerekce.strip())):
        with st.spinner("Kilit açılıyor, tahmin üretiliyor..."):
            afet_ilan_et(kim.strip(), gerekce.strip())
        st.session_state["afet_onayi"] = False
        _ayarla("deprem", True)
        st.rerun()
    if sag.button("Vazgeç"):
        st.session_state["afet_onayi"] = False
        st.rerun()


# --- Sunum modu (#19) ---------------------------------------------------------------------
def adima_git(n: int) -> None:
    adim = ADIMLAR[n]
    st.session_state["sunum_adim"] = n
    if "deprem" in adim:
        if KILIT is not None:
            if adim["deprem"] and not KILIT.acik_mi():
                with st.spinner("Afet ilanı: kilit açılıyor..."):
                    afet_ilan_et(VARSAYILAN_KIM, "Afet ilanı (sunum)")
            elif not adim["deprem"]:
                normal_gune_don()
        _ayarla("deprem", adim["deprem"])
    if "katmanlar" in adim:
        _ayarla("katmanlar", list(adim["katmanlar"]))
    _ayarla("panel", adim["panel"])
    if "odak" in adim:
        st.session_state["harita_odak"] = adim["odak"]


# --- Üst şerit ------------------------------------------------------------------------------
_ayarlananlari_uygula()
if "deprem" not in st.session_state:
    st.session_state["deprem"] = KILIT.acik_mi() if KILIT is not None else True
st.session_state.setdefault("katmanlar", ["Mahalle riski", "Merkezler", "Atamalar", "Binalar"])
st.session_state.setdefault("panel", PANELLER[0])


def ust_serit(deprem: bool) -> None:
    durum = "Kilit kapalı"
    if KILIT is not None:
        kalan = KILIT.kalan_sure()
        if kalan.total_seconds() > 0:
            durum = f"Kilit açık · {kalan_metni(kalan)} sonra kendiliğinden kapanır"
    elif deprem:
        durum = "Sahte veri (sayaç modülü yok)"
    mod = "DEPREM" if deprem else "NORMAL GÜN"
    saat = config.DEPREM_ZAMANI.replace("T", " ")[:-3]
    st.markdown(
        f'<div class="serit {"deprem" if deprem else "normal"}"><b>AYAZ · {mod}</b>'
        f"<span>Senaryo {saat} · {config.HAVA_SICAKLIK_C} °C, rüzgâr {config.HAVA_RUZGAR_KMH} km/sa</span>"
        f"<span>{durum}</span></div>", unsafe_allow_html=True)


ust_serit(st.session_state["deprem"])
k1, k2, k3 = st.columns([2, 3, 2])
with k1:
    st.toggle("DEPREM", key="deprem", on_change=_deprem_degisti,
              help="Açınca afet ilanı istenir ve acil durum kilidi açılır; kapatınca kilit kapanır.")
with k3:
    if st.button("Sunum modu", icon=":material/slideshow:", use_container_width=True):
        adima_git(0)
        st.rerun()

if st.session_state.get("afet_onayi"):
    afet_onayi()
if uyari := st.session_state.pop("_uyari", None):
    st.warning(uyari)

if (n := st.session_state.get("sunum_adim")) is not None:
    with st.container(border=True):
        st.caption(f"Sunum · Adım {n + 1} / {len(ADIMLAR)}")
        st.markdown(f"**{ADIMLAR[n]['metin']}**")
        g, i, kapat = st.columns([1, 1, 1])
        if g.button("Geri", disabled=n == 0, use_container_width=True):
            adima_git(n - 1)
            st.rerun()
        if i.button("Bitir" if n == len(ADIMLAR) - 1 else "İleri", type="primary", use_container_width=True):
            if n == len(ADIMLAR) - 1:
                st.session_state["sunum_adim"] = None
            else:
                adima_git(n + 1)
            st.rerun()
        if kapat.button("Kapat", use_container_width=True):
            st.session_state["sunum_adim"] = None
            st.rerun()


# --- Harita (#20: internetsiz Leaflet) ------------------------------------------------------
def _yerel_leaflet() -> tuple[str, str]:
    """Leaflet'in yerel kopyası. Statik sunum açıksa /app/static/, değilse gömülü (data: URL)."""
    if st.get_option("server.enableStaticServing"):
        return "/app/static/leaflet.min.js", "/app/static/leaflet.min.css"
    klasor = KOK / "app" / "static"
    js = base64.b64encode((klasor / "leaflet.min.js").read_bytes()).decode()
    css = base64.b64encode((klasor / "leaflet.min.css").read_bytes()).decode()
    return f"data:text/javascript;base64,{js}", f"data:text/css;base64,{css}"


def temel_harita(katmanlar, mahalleler, binalar, verisiz_binalar, deprem, kilit_mesaji):
    """Sık değişmeyen katmanlar. Değişmedikçe st_folium haritayı yeniden kurmaz."""
    js, css = _yerel_leaflet()
    # Leaflet'in kendi atıf kutusu kapalı: OSM atfı (ODbL) altlik_ekle() ile aynı köşede çiziliyor
    harita = folium.Map(location=ODAK, zoom_start=15, tiles=None, control_scale=True,
                        attribution_control=False)
    harita.default_js = [("leaflet", js)]           # jQuery, Bootstrap, Font Awesome gerekmez
    harita.default_css = [("leaflet_css", css)]
    altlik_ekle(harita)
    mahalle_konum = {m["mahalle"]: (m["lat"], m["lon"]) for m in mahalleler if "lat" in m}

    if "Mahalle riski" in katmanlar and deprem:
        for m in mahalleler:
            if m["mahalle"] in mahalle_konum:
                folium.Circle(
                    mahalle_konum[m["mahalle"]], radius=350, color=RISK_RENK[m["risk_kademesi"]],
                    fill=True, fill_opacity=0.25,
                    tooltip=(f"{m['mahalle']}: {m['risk_kademesi']} · zemin duyarlılığı ağırlığı "
                             f"{m['zemin_agirligi']} · rüzgâr soğuğu {m['ruzgar_sogugu_c']} °C"),
                ).add_to(harita)
    if "Binalar" in katmanlar:
        for b in binalar:
            eski = b.get("veri_durumu") == "eski"
            folium.CircleMarker(
                (b["lat"], b["lon"]), radius=5 if eski else 4,
                color=ESKI_VERI_RENK if eski else BINA_RENK, weight=3 if eski else 1, fill=True,
                fill_color=BINA_RENK, fill_opacity=0.9,
                tooltip=(f"{b['bina_id']}: {b['kisi_min']}–{b['kisi_max']} kişi (%{int(b['guven'] * 100)} güven)"
                         + veri_yasi_metni(b, html=True)),
            ).add_to(harita)
        durumlar = KILIT.bina_durumlari() if KILIT is not None else {}
        for b in [*binalar, *verisiz_binalar]:
            if durumlar.get(b["bina_id"], {}).get("durum") == "yikik":     # #49: sahadan bildirildi
                folium.Marker(
                    (b["lat"], b["lon"]), tooltip=f"{b['bina_id']}: YIKIK bildirildi",
                    icon=folium.DivIcon(html='<div style="color:#E5484D;font:900 22px sans-serif;'
                                             'transform:translate(-50%,-55%);text-shadow:0 0 3px #000">✕</div>'),
                ).add_to(harita)
        for b in verisiz_binalar:
            neden = NEDEN_METNI.get(b.get("neden"), b.get("neden", "veri yok"))
            folium.CircleMarker(
                (b["lat"], b["lon"]), radius=6, color=VERI_YOK_RENK, weight=2, dash_array="3",
                fill=True, fill_color=VERI_YOK_RENK, fill_opacity=0.5,
                tooltip=f"{b['bina_id']} · {b['daire_sayisi']} daire · {neden}<br><b>{VERI_YOK_METNI}</b>",
            ).add_to(harita)
    if kilit_mesaji:
        baslik, aciklama = kilit_mesaji
        harita.get_root().html.add_child(folium.Element(
            '<div style="position:absolute;inset:0;z-index:550;display:flex;align-items:center;'
            'justify-content:center;pointer-events:none"><div style="background:rgba(10,37,64,.93);'
            'color:#f4f8fc;border:1px solid #24496f;border-radius:12px;padding:14px 18px;max-width:300px;'
            f'text-align:center;font:15px sans-serif"><b style="display:block;font-size:19px">{baslik}</b>'
            f"{aciklama}</div></div>"))
    return harita, mahalle_konum


def canli_katman(katmanlar, merkezler, doluluk, atamalar, mahalle_konum, deprem) -> folium.FeatureGroup:
    """Sık değişen katmanlar (merkez doluluğu, atamalar): harita yeniden kurulmadan güncellenir."""
    grup = folium.FeatureGroup(name="canli")
    merkez_konum = {m["merkez_id"]: (m["lat"], m["lon"]) for m in merkezler}
    if "Merkezler" in katmanlar:
        for m in merkezler:
            d = doluluk.get(m["merkez_id"], {})
            oran = d.get("iceride", 0) / m["kapasite"] if m["kapasite"] else 0
            dolu = oran >= config.MERKEZ_DOLULUK_ESIGI
            folium.CircleMarker(
                (m["lat"], m["lon"]), radius=9, color="#ffffff", weight=2, fill=True,
                fill_color=MERKEZ_DOLU_RENK if dolu else MERKEZ_UYGUN_RENK, fill_opacity=0.95,
                tooltip=(f"{m['ad']} ({m['merkez_id']}): {d.get('iceride', '?')}/{m['kapasite']}"
                         + (" · DOLMAK ÜZERE" if dolu else "")),
            ).add_to(grup)
    if "Atamalar" in katmanlar and deprem:
        for a in atamalar.get("atamalar", []):
            if a["mahalle"] in mahalle_konum and a["merkez_id"] in merkez_konum:
                folium.PolyLine(
                    [mahalle_konum[a["mahalle"]], merkez_konum[a["merkez_id"]]],
                    color=RISK_RENK[a["risk_kademesi"]], weight=2, dash_array="6",
                    tooltip=f"{a['mahalle']} → {a['merkez_id']}: {a['kisi']} kişi",
                ).add_to(grup)
    return grup


def kart(baslik: str, deger: str, alt: str = "", vurgu: bool = False) -> str:
    return (f'<div class="kart{" vurgu" if vurgu else ""}"><span>{baslik}</span>'
            f"<strong>{deger}</strong><small>{alt or '&nbsp;'}</small></div>")


# --- Canlı bölüm (#17): kartlar, harita işaretleri ve panel birkaç saniyede bir ---------------
@st.fragment(run_every=config.ARAYUZ_YENILEME_SN)
def canli_bolum() -> None:
    _ayarlananlari_uygula()
    deprem = st.session_state["deprem"]
    veri, kaynak = veriyi_yukle()

    binalar_dosyasi = veri["binalar.json"]
    bina_meta = binalar_dosyasi.get("meta", {})
    afet_ilani = bool(bina_meta.get("afet_ilani"))
    kilit_doldu = kilit_suresi_doldu(bina_meta)
    # Gizlilik: normal günde, afet ilanı yokken ya da kilit süresi dolduysa bina verisi gösterilmez.
    bina_goster = deprem and afet_ilani and not kilit_doldu
    gercek_sayac = KILIT is not None and kaynak["binalar.json"] == "shared"
    if bina_goster and gercek_sayac:
        bina_goster = KILIT.acik_mi()       # süresi dolduysa binalar.json'ı da boşaltır (#10)
    binalar = binalar_dosyasi.get("binalar", []) if bina_goster else []
    # "Veri yoksa gri" (5.2.6): verisi olmayan bina gizlenmez, gri gösterilir.
    verisiz_binalar = binalar_dosyasi.get("verisiz_binalar", []) if bina_goster else []
    if (binalar or verisiz_binalar) and gercek_sayac:
        bina_okumasini_kaydet(bina_meta.get("kilit_bitis"))
    mahalleler = veri["mahalleler.json"].get("mahalleler", [])
    merkezler = veri["merkezler.json"].get("merkezler", [])
    doluluk = {m["merkez_id"]: m for m in veri["merkez_doluluk.json"].get("merkezler", [])}
    atamalar = veri["atamalar.json"]

    # Etiketler
    etiketler = []
    if any(d.get("meta", {}).get("sentetik") for d in veri.values()):
        etiketler.append("⚠️ **Sentetik veri**")
    mock_olanlar = [ad for ad, k in kaynak.items() if k == "mock"]
    if mock_olanlar:
        etiketler.append("Sahte dosyadan okunanlar: " + ", ".join(mock_olanlar))
    etiketler.append(f"Son yenileme {datetime.now():%H:%M:%S}")
    st.caption(" · ".join(etiketler))

    # Özet kartlar (süre kartı yok, kişi her zaman aralık)
    kritik = sum(m.get("risk_kademesi") == "Kritik" for m in mahalleler)
    iceride = sum(doluluk.get(m["merkez_id"], {}).get("iceride", 0) for m in merkezler)
    kapasite = sum(m["kapasite"] for m in merkezler) or 1
    dolan = sum(doluluk.get(m["merkez_id"], {}).get("iceride", 0) >= config.MERKEZ_DOLULUK_ESIGI * m["kapasite"]
                for m in merkezler if m["kapasite"])
    kisi = (f"{sum(b['kisi_min'] for b in binalar)}–{sum(b['kisi_max'] for b in binalar)}" if binalar else "–")
    st.markdown('<div class="kartlar">' + "".join([
        kart("Kritik mahalle", f"{kritik} / {len(mahalleler)}" if deprem else "–",
             "rüzgâr soğuğu, yaşlı oranı, zemin" if deprem else "deprem senaryosunda", vurgu=deprem and kritik > 0),
        kart(f"Tahmini kişi (%{int(config.GUVEN_DUZEYI * 100)} aralık)", kisi,
             f"{len(binalar)} binanın aralıkları toplamı" if binalar else "kilit kapalı: paylaşılmıyor"),
        kart("Isınma merkezleri", f"%{round(100 * iceride / kapasite)} dolu",
             f"{iceride} / {kapasite} kişi · {dolan} merkez dolmak üzere"),
        kart("Verisi olmayan bina", str(len(verisiz_binalar)) if bina_goster else "–",
             "insan olmadığı anlamına gelmez"),
    ]) + "</div>", unsafe_allow_html=True)

    kilit_mesaji = None
    if not bina_goster:
        if deprem and afet_ilani and kilit_doldu:
            kilit_mesaji = ("Kilit kapandı", "Süre doldu. Bina düzeyinde doluluk verisi artık paylaşılmıyor.")
        elif not deprem:
            kilit_mesaji = ("Kilit kapalı", "Afet ilanı yok. Bina düzeyinde doluluk verisi paylaşılmıyor.")

    harita_kol, panel_kol = st.columns([3, 2])
    with harita_kol:
        katmanlar = st.multiselect("Katmanlar", KATMANLAR, key="katmanlar", label_visibility="collapsed")
        harita, mahalle_konum = temel_harita(katmanlar, mahalleler, binalar, verisiz_binalar, deprem, kilit_mesaji)
        odak = st.session_state.get("harita_odak")
        st_folium(harita, key="harita", height=560, use_container_width=True, returned_objects=[],
                  feature_group_to_add=canli_katman(katmanlar, merkezler, doluluk, atamalar, mahalle_konum, deprem),
                  center=odak[0] if odak else None, zoom=odak[1] if odak else None)
        if "Binalar" in katmanlar and (binalar or verisiz_binalar):
            st.markdown(
                "● <b>Koyu nokta</b>: kişi tahmini var (aralık) &nbsp;&nbsp; "
                f"<span style='color:{ESKI_VERI_RENK}'>◉ <b>Turuncu kenarlı</b></span>: tahmin "
                f"{config.VERI_ESKI_ESIK_DK} dk'dan eski sayaç verisine dayanıyor &nbsp;&nbsp; "
                f"<span style='color:{VERI_YOK_RENK}'>◌ <b>Gri nokta</b></span>: {VERI_YOK_METNI}",
                unsafe_allow_html=True)
        if "Merkezler" in katmanlar:
            st.markdown(
                f"<span style='color:{MERKEZ_UYGUN_RENK}'>●</span> Merkez: yer var &nbsp;&nbsp; "
                f"<span style='color:{MERKEZ_DOLU_RENK}'>●</span> Merkez: %{int(config.MERKEZ_DOLULUK_ESIGI * 100)}"
                " ve üstü dolu", unsafe_allow_html=True)

    with panel_kol:
        panel = st.radio("Panel", PANELLER, key="panel", horizontal=True, label_visibility="collapsed")
        panel_ciz(panel, deprem, afet_ilani, bina_goster, binalar, verisiz_binalar, mahalleler, merkezler,
                  doluluk, atamalar, veri)


DURUM_METNI = {"yikik": "✕ Yıkık bildirildi", "saglam": "Sağlam bildirildi"}


def bina_durumu_formu(bina_idleri: list[str]) -> None:
    """#49: bina durumu sahadan bildirilir (sistem hasar tahmin etmez). Kilit kapalıyken de yapılabilir."""
    with st.expander("Bina durumu bildir (sahadan)"):
        st.caption("Sistem binanın yıkılıp yıkılmadığını tahmin etmez; bu bilgi sahadaki ekipten gelir. "
                   "Her bildirim denetim kaydına yazılır.")
        if bina_idleri:
            bina_id = st.selectbox("Bina", sorted(bina_idleri), key="bd_bina")
        else:
            bina_id = st.text_input("Bina kimliği (ör. B012)", key="bd_bina_metin").strip().upper()
        kim = st.text_input("Kim", "AKUT ekip 3", key="bd_kim")
        gerekce = st.text_input("Gerekçe / kaynak", "Telsiz bildirimi", key="bd_gerekce")
        sol, sag = st.columns(2)
        for kol, durum, etiket in ((sol, "yikik", "Yıkık bildir"), (sag, "saglam", "Sağlam bildir")):
            if kol.button(etiket, key=f"bd_{durum}", use_container_width=True,
                          disabled=not (bina_id and kim.strip() and gerekce.strip())):
                KILIT.bina_durumu_bildir(bina_id, durum, kim.strip(), gerekce.strip())
                st.toast(f"{bina_id}: {DURUM_METNI[durum]}")


def panel_ciz(panel, deprem, afet_ilani, bina_goster, binalar, verisiz_binalar, mahalleler, merkezler,
              doluluk, atamalar, veri) -> None:
    if panel == "Kim nerede?":
        if KILIT is not None:
            bina_durumu_formu([b["bina_id"] for b in [*binalar, *verisiz_binalar]])
        if deprem and afet_ilani and not bina_goster:
            st.info("Kilit kapandı: bina düzeyinde doluluk tahmini artık paylaşılmıyor.")
        elif not (binalar or verisiz_binalar):
            st.info("Afet ilanı yok: bina düzeyinde doluluk tahmini paylaşılmıyor.")
        else:
            st.write(f"**{len(binalar)}** binada tahmin var, **{len(verisiz_binalar)}** binada veri yok.")
            if verisiz_binalar:
                st.warning(f"{VERI_YOK_METNI}. Bu binalar arama kurtarmada ayrıca kontrol edilmeli.")
                dv = pd.DataFrame(verisiz_binalar)
                dv["neden"] = dv["neden"].map(lambda n: NEDEN_METNI.get(n, n))
                st.dataframe(dv[["bina_id", "mahalle", "daire_sayisi", "neden"]], hide_index=True)
            if binalar:
                if KILIT is not None:
                    binalar = KILIT.oncelik_sirala(binalar)        # #49: yıkık en üstte, sağlam en altta
                df = pd.DataFrame(binalar)
                df["kişi aralığı"] = df["kisi_min"].astype(str) + "–" + df["kisi_max"].astype(str)
                df["durum"] = [DURUM_METNI.get(b.get("durum"), "—") for b in binalar]
                df["aktif hane"] = [f"{b['aktif_hane_min']}–{b['aktif_hane_max']} / {b['daire_sayisi']}"
                                    if b.get("aktif_hane_min") is not None else "—" for b in binalar]
                df["verinin yaşı"] = [veri_yasi_metni(b).strip(" ·") for b in binalar]
                st.caption(f"Tahminler %{int(config.GUVEN_DUZEYI * 100)} güven aralığıdır. "
                           "\"Verinin yaşı\" tahminin dayandığı son sayaç okumasının deprem anından kaç dakika "
                           "önce geldiğidir; süre tahmini değildir.")
                eski_sayi = sum(b.get("veri_durumu") == "eski" for b in binalar)
                if eski_sayi:
                    st.caption(f"⚠️ {eski_sayi} binada tahmin {config.VERI_ESKI_ESIK_DK} dk'dan eski veriye dayanıyor.")
                st.dataframe(df[["durum", "bina_id", "mahalle", "aktif hane", "kişi aralığı", "verinin yaşı"]],
                             hide_index=True)
    elif panel == "Risk":
        st.caption("Zemin katmanı bina hasar tahmini değil, zemin duyarlılığı ağırlığıdır.")
        st.dataframe(pd.DataFrame(mahalleler).drop(columns=["lat", "lon"], errors="ignore"), hide_index=True)
    elif panel == "Merkezler":
        for m in merkezler:
            d = doluluk.get(m["merkez_id"], {})
            iceride = d.get("iceride", 0)
            oran = iceride / m["kapasite"] if m["kapasite"] else 0
            etiket = " · **dolmak üzere**" if oran >= config.MERKEZ_DOLULUK_ESIGI else ""
            st.write(f"**{m['ad']}** ({m['merkez_id']}) — {iceride}/{m['kapasite']}{etiket}")
            st.progress(min(oran, 1.0))
        for u in atamalar.get("uyarilar", []):
            st.warning(u)
    elif panel == "Denetim kaydı":
        st.caption("Kayıtlara sadece ekleme yapılır. Bina verisini ekranda görmek de bir okuma olarak kaydedilir.")
        if KILIT is not None:
            r = KILIT.dogrulama_raporu()
            if r["kurcalama"]:
                st.error(f"Denetim kaydında {r['kurcalama']} kez kurcalama tespit edildi.")
        kayitlar = pd.DataFrame(veri["denetim_kaydi.json"].get("kayitlar", []))
        if "ozet" in kayitlar:
            # Zincir özeti uzun bir sha256; ekranda ilk 8 karakteri yeter.
            kayitlar["ozet"] = kayitlar["ozet"].map(lambda o: f"{o[:8]}…" if isinstance(o, str) else o)
        st.dataframe(kayitlar, hide_index=True)
    else:
        st.caption("Kamera görüntüsü cihazda işlenir; sunucuya yalnızca bu sayılar gelir.")
        st.json(veri["merkez_doluluk.json"])


canli_bolum()

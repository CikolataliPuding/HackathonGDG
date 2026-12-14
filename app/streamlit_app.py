"""AYAZ arayüzü (Rol 4).

Çalıştırma: streamlit run app/streamlit_app.py
Veri her zaman önce data/shared/'dan, yoksa data/mock/'tan okunur.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import config
from modules.ortak.harita import altlik_ekle
from modules.ortak.io import DOSYALAR, oku_json

RISK_RENK = {"Kritik": "#b91c1c", "Yüksek": "#ea580c", "Orta": "#ca8a04"}
VERI_YOK_RENK = "#9ca3af"
VERI_YOK_METNI = "Veri yok, insan olmadığı anlamına gelmez"
NEDEN_METNI = {
    "sayac_verisi_yok": "sayaç verisi yok",
    "sayac_arizali": "sayaç arızalı",
    "abonelik_yok": "abonelik kaydı yok",
}

st.set_page_config(page_title="AYAZ", layout="wide")


def veriyi_yukle() -> tuple[dict, dict]:
    veri, kaynak = {}, {}
    for ad in DOSYALAR:
        veri[ad], kaynak[ad] = oku_json(ad)
    return veri, kaynak


veri, kaynak = veriyi_yukle()

# --- Üst şerit ---------------------------------------------------------------
sol, orta, sag = st.columns([2, 3, 2])
with sol:
    st.title("AYAZ")
    deprem = st.toggle("DEPREM", value=True, help="Kapalıyken 'Normal gün': bina düzeyinde veri gösterilmez.")
with orta:
    st.metric("Senaryo saati", config.DEPREM_ZAMANI.replace("T", " "))
    st.caption(f"Hava: {config.HAVA_SICAKLIK_C} °C, rüzgâr {config.HAVA_RUZGAR_KMH} km/sa")
with sag:
    sentetik = any(d.get("meta", {}).get("sentetik") for d in veri.values())
    if sentetik:
        st.warning("Sentetik veri", icon="⚠️")
    mock_olanlar = [ad for ad, k in kaynak.items() if k == "mock"]
    if mock_olanlar:
        st.caption("Sahte dosyadan okunanlar: " + ", ".join(mock_olanlar))
    if st.button("Yenile"):
        st.rerun()

ESKI_VERI_RENK = "#d97706"   # turuncu: eski sayaç verisi (#26)


def veri_yasi_metni(bina: dict, html: bool = False) -> str:
    """#26: "x dk önceki veri" (verinin yaşı; hayatta kalma süresi değil). Alan yoksa boş."""
    dk = bina.get("veri_yasi_dk")
    if dk is None:
        return ""
    metin = f"{dk} dk önceki veri" + (" (eski)" if bina.get("veri_durumu") == "eski" else "")
    return f"<br>{metin}" if html else f" · {metin}"


def kilit_suresi_doldu(bina_meta: dict) -> bool:
    """binalar.json'daki meta.kilit_bitis geçtiyse True (5.1.5: kilit kendiliğinden kapanır)."""
    bitis = bina_meta.get("kilit_bitis")
    if not bitis:
        return False
    try:
        return datetime.now() >= datetime.fromisoformat(bitis)
    except ValueError:
        return True  # okunamayan bitiş saati: gizlilik için kapalı say


def sayac_kilidi():
    """Rol 2'nin kilit modülü (denetim kaydına yazan tek kapı). Yoksa None."""
    try:
        from modules.sayac import kilit
    except ImportError:
        return None
    return kilit


def bina_okumasini_kaydet(kilit, kilit_bitis: str | None) -> None:
    """Bina verisi ekranda gösterildiğinde denetim kaydına bir okuma düşer (5.1.4).

    Arayüz birkaç saniyede bir yenilendiği için her yenilemede değil, oturum ve kilit
    açılışı başına bir kez kaydedilir.
    """
    anahtar = f"bina_okuma_kaydi_{kilit_bitis}"
    if st.session_state.get(anahtar):
        return
    kilit.binalari_oku(kim="Koordinasyon arayüzü", gerekce="Kim nerede? görüntüleme")
    st.session_state[anahtar] = True


binalar_dosyasi = veri["binalar.json"]
bina_meta = binalar_dosyasi.get("meta", {})
afet_ilani = bool(bina_meta.get("afet_ilani"))
kilit_doldu = kilit_suresi_doldu(bina_meta)
# Gizlilik: normal günde, afet ilanı yokken ya da kilit süresi dolduysa bina verisi gösterilmez.
bina_goster = deprem and afet_ilani and not kilit_doldu
kilit = sayac_kilidi() if kaynak["binalar.json"] == "shared" else None
if bina_goster and kilit is not None:
    # Gerçek sayaç çıktısı varsa kilidin güncel durumu esas alınır.
    bina_goster = kilit.acik_mi()
binalar = binalar_dosyasi.get("binalar", []) if bina_goster else []
# "Veri yoksa gri" (5.2.6): verisi olmayan bina gizlenmez, gri gösterilir.
verisiz_binalar = binalar_dosyasi.get("verisiz_binalar", []) if bina_goster else []
if (binalar or verisiz_binalar) and kilit is not None:
    bina_okumasini_kaydet(kilit, bina_meta.get("kilit_bitis"))
mahalleler = veri["mahalleler.json"].get("mahalleler", [])
merkezler = veri["merkezler.json"].get("merkezler", [])
doluluk = {m["merkez_id"]: m for m in veri["merkez_doluluk.json"].get("merkezler", [])}
atamalar = veri["atamalar.json"]

# --- Harita ------------------------------------------------------------------
harita_kol, panel_kol = st.columns([3, 2])
with harita_kol:
    katmanlar = st.multiselect(
        "Katmanlar",
        ["Mahalle riski", "Binalar", "Merkezler", "Atamalar"],
        default=["Mahalle riski", "Merkezler", "Atamalar"] + (["Binalar"] if (binalar or verisiz_binalar) else []),
    )
    # Altlık internetten değil, data/mock/harita.geojson'dan çizilir (salonda internet olmayabilir).
    harita = folium.Map(location=[config.MERKEZ_LAT, config.MERKEZ_LON], zoom_start=15, tiles=None)
    altlik_ekle(harita)
    mahalle_konum = {m["mahalle"]: (m["lat"], m["lon"]) for m in mahalleler if "lat" in m}
    merkez_konum = {m["merkez_id"]: (m["lat"], m["lon"]) for m in merkezler}

    if "Mahalle riski" in katmanlar and deprem:
        for m in mahalleler:
            if m["mahalle"] not in mahalle_konum:
                continue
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
                color=ESKI_VERI_RENK if eski else "#1f2937", weight=3 if eski else 1, fill=True,
                fill_color="#1f2937",
                tooltip=(f"{b['bina_id']}: {b['kisi_min']}–{b['kisi_max']} kişi (%{int(b['guven'] * 100)} güven)"
                         + veri_yasi_metni(b, html=True)),
            ).add_to(harita)
        for b in verisiz_binalar:
            neden = NEDEN_METNI.get(b.get("neden"), b.get("neden", "veri yok"))
            folium.CircleMarker(
                (b["lat"], b["lon"]), radius=6, color=VERI_YOK_RENK, weight=2, dash_array="3",
                fill=True, fill_color=VERI_YOK_RENK, fill_opacity=0.5,
                tooltip=f"{b['bina_id']} · {b['daire_sayisi']} daire · {neden}<br><b>{VERI_YOK_METNI}</b>",
            ).add_to(harita)
    if "Merkezler" in katmanlar:
        for m in merkezler:
            d = doluluk.get(m["merkez_id"], {})
            oran = d.get("iceride", 0) / m["kapasite"] if m["kapasite"] else 0
            renk = "red" if oran >= config.MERKEZ_DOLULUK_ESIGI else "green"
            folium.Marker(
                (m["lat"], m["lon"]), icon=folium.Icon(color=renk, icon="home"),
                tooltip=f"{m['ad']} ({m['merkez_id']}): {d.get('iceride', '?')}/{m['kapasite']}",
            ).add_to(harita)
    if "Atamalar" in katmanlar and deprem:
        for a in atamalar.get("atamalar", []):
            if a["mahalle"] in mahalle_konum and a["merkez_id"] in merkez_konum:
                folium.PolyLine(
                    [mahalle_konum[a["mahalle"]], merkez_konum[a["merkez_id"]]],
                    color=RISK_RENK[a["risk_kademesi"]], weight=2, dash_array="6",
                    tooltip=f"{a['mahalle']} → {a['merkez_id']}: {a['kisi']} kişi",
                ).add_to(harita)
    st_folium(harita, height=560, use_container_width=True, returned_objects=[])
    if "Binalar" in katmanlar and (binalar or verisiz_binalar):
        st.markdown(
            "● <b>Koyu nokta</b>: kişi tahmini var (aralık) &nbsp;&nbsp; "
            f"<span style='color:{ESKI_VERI_RENK}'>◉ <b>Turuncu kenarlı</b></span>: tahmin "
            f"{config.VERI_ESKI_ESIK_DK} dk'dan eski sayaç verisine dayanıyor &nbsp;&nbsp; "
            f"<span style='color:{VERI_YOK_RENK}'>◌ <b>Gri nokta</b></span>: {VERI_YOK_METNI}",
            unsafe_allow_html=True,
        )

# --- Yan panel ---------------------------------------------------------------
with panel_kol:
    t1, t2, t3, t4, t5 = st.tabs(["Kim nerede?", "Risk", "Merkezler", "Denetim kaydı", "Kamera"])
    with t1:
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
                df = pd.DataFrame(binalar)
                df["kişi aralığı"] = df["kisi_min"].astype(str) + "–" + df["kisi_max"].astype(str)
                df["verinin yaşı"] = [veri_yasi_metni(b).strip(" ·") for b in binalar]
                st.caption(f"Tahminler %{int(config.GUVEN_DUZEYI * 100)} güven aralığıdır. "
                           "\"Verinin yaşı\" tahminin dayandığı son sayaç okumasının deprem anından kaç dakika "
                           "önce geldiğidir; süre tahmini değildir.")
                eski_sayi = sum(b.get("veri_durumu") == "eski" for b in binalar)
                if eski_sayi:
                    st.caption(f"⚠️ {eski_sayi} binada tahmin {config.VERI_ESKI_ESIK_DK} dk'dan eski veriye dayanıyor.")
                st.dataframe(df[["bina_id", "mahalle", "daire_sayisi", "kişi aralığı", "verinin yaşı"]],
                             hide_index=True)
    with t2:
        st.caption("Zemin katmanı bina hasar tahmini değil, zemin duyarlılığı ağırlığıdır.")
        st.dataframe(pd.DataFrame(mahalleler).drop(columns=["lat", "lon"], errors="ignore"), hide_index=True)
    with t3:
        for m in merkezler:
            d = doluluk.get(m["merkez_id"], {})
            iceride = d.get("iceride", 0)
            st.write(f"**{m['ad']}** ({m['merkez_id']}) — {iceride}/{m['kapasite']}")
            st.progress(min(iceride / m["kapasite"], 1.0) if m["kapasite"] else 0.0)
        for u in atamalar.get("uyarilar", []):
            st.warning(u)
    with t4:
        st.caption("Kayıtlara sadece ekleme yapılır. Bina verisini ekranda görmek de bir okuma olarak kaydedilir.")
        kayitlar = pd.DataFrame(veri["denetim_kaydi.json"].get("kayitlar", []))
        if "ozet" in kayitlar:
            # Zincir özeti uzun bir sha256; ekranda ilk 8 karakteri yeter.
            kayitlar["ozet"] = kayitlar["ozet"].map(lambda o: f"{o[:8]}…" if isinstance(o, str) else o)
        st.dataframe(kayitlar, hide_index=True)
    with t5:
        st.caption("Kamera görüntüsü cihazda işlenir; sunucuya yalnızca bu sayılar gelir.")
        st.json(veri["merkez_doluluk.json"])

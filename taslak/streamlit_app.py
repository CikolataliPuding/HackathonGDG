"""AYAZ 3B arayüzü, Streamlit Community Cloud için.

Streamlit Cloud sadece Streamlit uygulaması çalıştırır; taslak/sunucu.py'nin kendi HTTP sunucusunu açamaz.
Bu dosya aynı sayfayı (taslak/ayaz_deprem_simulasyonu.html) Streamlit'in içine gömer:

- MapLibre (taslak/vendor/) sayfanın içine konur; iframe göreli dosya yolu çözemez.
- Canlı Kandilli verisini Python tarafında çeker (modules.toplanma.kandilli, dakikada en fazla bir kez) ve
  sayfaya verir. Sayfa dosyası değişmez: sadece çalışma anında 'api/deprem' isteği bu veriye bağlanır.
- Kandilli'ye ulaşılamazsa mock olaya DÜŞMEZ; otomatik afet ilanı sadece gerçek Kandilli olayıyla (CLAUDE.md 5.1.9).
- Kişi, sayaç, kamera ve saha verileri yine tarayıcıda tohumlu simülasyondur ("Simülasyon" etiketi görünür).

Yerel: streamlit run taslak/streamlit_app.py      Streamlit Cloud: ana dosya taslak/streamlit_app.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import streamlit as st

KOK = Path(__file__).resolve().parents[1]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

import config  # noqa: E402

TASLAK = KOK / "taslak"
SAYFA = TASLAK / "ayaz_deprem_simulasyonu.html"
YUKSEKLIK = 880

# Sayfada değiştirilen yerler (sayfa dosyası değişirse burada kontrol edilir; bulunamazsa canlı Kandilli kapalı kalır)
CSS_ETIKETI = '<link rel="stylesheet" href="vendor/maplibre-gl.css">'
JS_ETIKETI = '<script src="vendor/maplibre-gl.js"></script>'
YEREL_KONTROL = "if (!location.protocol.startsWith('http')) {"
API_CAGRISI = "await (await fetch('api/deprem', { cache: 'no-store' })).json()"


@st.cache_data(ttl=60, show_spinner=False)
def deprem_verisi() -> dict:
    """taslak/sunucu.py'deki /api/deprem ile aynı yanıt; Kandilli yoksa 'ulasilamadi'."""
    try:
        from modules.toplanma import kandilli

        olaylar = kandilli.son_depremler()
        olay = kandilli.en_ilgili_olay(olaylar) if olaylar else None
        veri = {"durum": "tamam", **kandilli.deprem_dosyasi(olay, "kandilli")} if olay else {"durum": "ulasilamadi"}
    except Exception:  # noqa: BLE001 - Kandilli isteğe bağlı; sayfa simülasyonla yine açılır
        veri = {"durum": "ulasilamadi"}
    veri["esik"] = config.DEPREM_ALARM_ESIGI
    veri["sorgu_zamani"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    return veri


@st.cache_data(show_spinner=False)
def sayfa_sablonu(degisim: float) -> tuple[str, bool]:
    """Vendor dosyaları içine konmuş sayfa; ikinci değer canlı Kandilli bağlanabildi mi."""
    html = SAYFA.read_text(encoding="utf-8")
    css = (TASLAK / "vendor" / "maplibre-gl.css").read_text(encoding="utf-8")
    js = (TASLAK / "vendor" / "maplibre-gl.js").read_text(encoding="utf-8")
    html = html.replace(CSS_ETIKETI, f"<style>{css}</style>", 1)
    html = html.replace(JS_ETIKETI, f"<script>{js}</script>", 1)
    canli = YEREL_KONTROL in html and API_CAGRISI in html
    if canli:
        html = html.replace(YEREL_KONTROL, "if (!window.AYAZ_DEPREM && !location.protocol.startsWith('http')) {", 1)
        html = html.replace(API_CAGRISI, f"(window.AYAZ_DEPREM || {API_CAGRISI})", 1)
    return html, canli


def main() -> None:
    st.set_page_config(page_title="AYAZ · Kış depremi", page_icon="❄️", layout="wide")
    st.markdown(
        "<style>.block-container{padding:0.6rem 0.8rem 0 0.8rem;max-width:100%}"
        "header[data-testid='stHeader']{display:none}</style>",
        unsafe_allow_html=True,
    )
    html, canli = sayfa_sablonu(SAYFA.stat().st_mtime)
    if canli:
        veri = json.dumps(deprem_verisi(), ensure_ascii=False).replace("<", "\\u003c")
        html = html.replace("<head>", f"<head><script>window.AYAZ_DEPREM = {veri};</script>", 1)
    # Kendi dosyamız (güvenilir HTML). st.iframe yeni sürümlerde; eskilerde components.html.
    if hasattr(st, "iframe"):
        st.iframe(html, height=YUKSEKLIK)
    else:
        import streamlit.components.v1 as components

        components.html(html, height=YUKSEKLIK, scrolling=False)
    st.caption(
        "Simülasyon · sentetik veri. Kandilli verisi sayfa yüklendiğinde alınır (en fazla dakikada bir); "
        "yenilemek için sayfayı yeniden yükleyin. Uydu: Esri World Imagery · Harita © OpenStreetMap katkıcıları."
    )


main()

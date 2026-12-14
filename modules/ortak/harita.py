"""Arayüz için harita altlığı: internetten sokak haritası çekmeden yol, bina ve mahalle adlarını çizer.

Kullanım (app/streamlit_app.py):
    harita = folium.Map(location=..., zoom_start=15, tiles=None)
    altlik_ekle(harita)

Önce data/raw/cache/harita.geojson (güncel), yoksa data/mock/harita.geojson okunur.
Veri © OpenStreetMap katkıcıları; atıf haritanın köşesinde görünür.
"""
from __future__ import annotations

import json

from modules.ortak.io import CACHE_DIR, MOCK_DIR

GEOJSON_ADI = "harita.geojson"
YOL_RENK, ANA_YOL_RENK = "#c9d1da", "#a9b4c0"
BINA_RENK, BINA_KENAR = "#e6e9ed", "#ccd3da"
ETIKET_RENK = "#5b6673"


def altlik_verisi() -> dict | None:
    """Harita GeoJSON'u; ikisi de yoksa ya da okunamıyorsa None (arayüz yine açılır)."""
    for yol in (CACHE_DIR / GEOJSON_ADI, MOCK_DIR / GEOJSON_ADI):
        if yol.exists():
            try:
                return json.loads(yol.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
    return None


def altlik_ekle(harita, veri: dict | None = None) -> bool:
    """Yolları, binaları ve mahalle adlarını haritanın en altına ekler. Veri yoksa False."""
    import folium  # ağır değil ama CI'da kurulu değil; sadece arayüzde gerekir

    veri = veri if veri is not None else altlik_verisi()
    if not veri:
        return False
    ozellikler = veri.get("features", [])

    def katman(tur: str) -> dict:
        return {"type": "FeatureCollection", "features": [f for f in ozellikler if f["properties"]["tur"] == tur]}

    folium.GeoJson(
        katman("bina"), name="Binalar (OSM)", interactive=False, control=False,
        style_function=lambda _: {"color": BINA_KENAR, "weight": 0.6, "fillColor": BINA_RENK, "fillOpacity": 1},
    ).add_to(harita)
    folium.GeoJson(
        katman("yol"), name="Yollar (OSM)", interactive=False, control=False,
        style_function=lambda f: {"color": ANA_YOL_RENK if f["properties"].get("ana") else YOL_RENK,
                                  "weight": 4 if f["properties"].get("ana") else 2},
    ).add_to(harita)
    for f in katman("mahalle")["features"]:
        boylam, enlem = f["geometry"]["coordinates"]
        folium.Marker(
            (enlem, boylam), interactive=False,
            icon=folium.DivIcon(html=(
                f'<div style="font:600 12px sans-serif;color:{ETIKET_RENK};white-space:nowrap;'
                f'transform:translate(-50%,-50%);text-shadow:0 0 3px #fff">{f["properties"]["ad"]}</div>'
            )),
        ).add_to(harita)
    atif = veri.get("meta", {}).get("atif", "© OpenStreetMap katkıcıları")
    harita.get_root().html.add_child(folium.Element(
        f'<div style="position:absolute;right:6px;bottom:4px;z-index:800;font:11px sans-serif;'
        f'background:rgba(255,255,255,.85);color:#1f2937;padding:1px 4px">{atif}</div>'
    ))
    return True

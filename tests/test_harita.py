"""Harita altlığı (data/mock/harita.geojson) internetsiz demonun yedeği; bozulmamalı."""
import json

import pytest

import config
from modules.ortak import harita_verisi
from modules.ortak.harita import altlik_verisi
from modules.ortak.io import MOCK_DIR


@pytest.fixture(scope="module")
def geo():
    return json.loads((MOCK_DIR / "harita.geojson").read_text(encoding="utf-8"))


def _noktalar(f):
    g = f["geometry"]
    if g["type"] == "Point":
        return [g["coordinates"]]
    if g["type"] == "LineString":
        return g["coordinates"]
    return [p for halka in g["coordinates"] for p in halka]


def test_mock_harita_gecerli_ve_dolu(geo):
    assert geo["type"] == "FeatureCollection"
    sayi = {t: sum(f["properties"]["tur"] == t for f in geo["features"]) for t in ("yol", "bina", "mahalle")}
    assert sayi["yol"] > 100 and sayi["bina"] > 100 and sayi["mahalle"] >= 5
    assert "OpenStreetMap" in geo["meta"]["atif"]  # ODbL atfı


def test_koordinatlar_demo_bolgesinde(geo):
    guney, bati, kuzey, dogu = config.HARITA_SINIRI
    pay = 0.01  # yollar sınırın biraz dışına kadar çizilir, sınırı kesen binalar da taşabilir
    for f in geo["features"]:
        for boylam, enlem in _noktalar(f):
            assert guney - pay <= enlem <= kuzey + pay and bati - pay <= boylam <= dogu + pay


def test_bina_poligonlari_kapali(geo):
    for f in geo["features"]:
        if f["properties"]["tur"] == "bina":
            halka = f["geometry"]["coordinates"][0]
            assert halka[0] == halka[-1] and len(halka) >= 4


def test_mock_mahalleler_haritadaki_adlarla_eslesir(geo):
    """Sahte mahalleler haritadaki gerçek mahalle adlarına ve konumlarına oturmalı."""
    yerler = {f["properties"]["ad"]: f["geometry"]["coordinates"] for f in geo["features"]
              if f["properties"]["tur"] == "mahalle"}
    mahalleler = json.loads((MOCK_DIR / "mahalleler.json").read_text(encoding="utf-8"))["mahalleler"]
    for m in mahalleler:
        assert m["mahalle"] in yerler, m["mahalle"]
        boylam, enlem = yerler[m["mahalle"]]
        assert abs(m["lat"] - enlem) < 1e-4 and abs(m["lon"] - boylam) < 1e-4


def test_yuksek_duyarli_mahalleler_haritada(geo):
    adlar = {f["properties"]["ad"] for f in geo["features"] if f["properties"]["tur"] == "mahalle"}
    assert set(config.YUKSEK_DUYARLI_MAHALLELER) <= adlar


def test_geojson_uret_ham_osm_cevabindan():
    ham = {"elements": [
        {"type": "node", "lat": 39.75, "lon": 39.49, "tags": {"place": "neighbourhood", "name": "Kızılay"}},
        {"type": "way", "tags": {"building": "yes"},
         "geometry": [{"lat": 39.75, "lon": 39.49}, {"lat": 39.7501, "lon": 39.49},
                      {"lat": 39.7501, "lon": 39.4901}, {"lat": 39.75, "lon": 39.4901}]},
        {"type": "way", "tags": {"highway": "primary"},
         "geometry": [{"lat": 39.75, "lon": 39.48}, {"lat": 39.76, "lon": 39.48}]},
        {"type": "way", "tags": {"building": "yes"}, "geometry": [{"lat": 39.75, "lon": 39.49}]},  # bozuk
    ]}
    veri = harita_verisi.geojson_uret(ham)
    turler = [f["properties"]["tur"] for f in veri["features"]]
    assert sorted(turler) == ["bina", "mahalle", "yol"]
    bina = next(f for f in veri["features"] if f["properties"]["tur"] == "bina")
    assert bina["geometry"]["coordinates"][0][0] == bina["geometry"]["coordinates"][0][-1]  # kapatıldı
    yol = next(f for f in veri["features"] if f["properties"]["tur"] == "yol")
    assert yol["properties"]["ana"] is True


def test_altlik_verisi_bulunur():
    assert altlik_verisi() is not None


def test_altlik_internetsiz_cizilir():
    folium = pytest.importorskip("folium")
    from modules.ortak.harita import altlik_ekle

    harita = folium.Map(location=[config.MERKEZ_LAT, config.MERKEZ_LON], zoom_start=15, tiles=None)
    assert altlik_ekle(harita)
    html = harita.get_root().render()
    assert "tile.openstreetmap.org" not in html  # sokak haritası internetten çekilmiyor
    assert "K\\u0131z\\u0131lay" in html or "Kızılay" in html  # folium Türkçe harfleri kaçışlı yazar
    assert "OpenStreetMap" in html

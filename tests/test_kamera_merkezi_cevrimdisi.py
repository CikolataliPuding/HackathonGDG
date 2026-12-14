"""#41: çevrimdışı demoda (toplanma --cevrimdisi, sahte merkezler) kamera, ekibin seçtiği 27 Mayıs İlkokulu'nu sayar.

Ağ, numpy ya da cv2 gerektirmez; CI'da çalışır.
"""
from __future__ import annotations

import json

import pytest

import config
from modules.ortak.io import MOCK_DIR
from modules.ortak.schemas import dogrula
from modules.toplanma import merkezler as merkez_mod
from modules.toplanma import sabitler
from modules.toplanma.mesafe import haversine_m


def _mock(ad: str) -> dict:
    return json.loads((MOCK_DIR / ad).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _izole(monkeypatch, tmp_path):
    from modules.ortak import io

    monkeypatch.setattr(io, "SHARED_DIR", tmp_path / "shared")


def _m01(merkezler: list[dict]) -> dict:
    return next(m for m in merkezler if m["merkez_id"] == config.KAMERA_MERKEZ_ID)


def test_sahte_merkezlerde_kamera_okulu():
    veri = _mock("merkezler.json")
    dogrula("merkezler.json", veri)
    m01 = _m01(veri["merkezler"])
    assert sabitler.KAMERA_MERKEZI_ADI in m01["ad"]
    assert m01["kamera"] is True and m01["tur"] == "okul" and m01["kapasite"] == 300
    assert [m["merkez_id"] for m in veri["merkezler"] if m.get("kamera")] == ["M01"]  # tek kamera


def test_konum_harita_altliginin_icinde_ve_osmdeki_yerinde():
    m01 = _m01(_mock("merkezler.json")["merkezler"])
    guney, bati, kuzey, dogu = config.HARITA_SINIRI
    assert guney <= m01["lat"] <= kuzey and bati <= m01["lon"] <= dogu
    # OSM düğüm 5049780021 (Nominatim, 14 Aralık 2026): 39.7551823, 39.4896642
    assert haversine_m(m01["lat"], m01["lon"], 39.7551823, 39.4896642) < 30


def test_cevrimdisi_toplanma_m01_kamera_okulu():
    merkezler, kaynak = merkez_mod.merkezleri_hazirla(cevrimdisi=True)
    m01 = _m01(merkezler)
    assert kaynak == "mock" and m01["kamera"] is True and sabitler.KAMERA_MERKEZI_ADI in m01["ad"]


def test_kamera_cevrimdiside_m01i_secer():
    from modules.kamera import run

    merkez_id, nereden = run.kamera_merkezi()
    assert merkez_id == "M01" and '"kamera": true' in nereden


def test_sahte_atama_mesafeleri_yeni_konuma_gore():
    m01 = _m01(_mock("merkezler.json")["merkezler"])
    mahalle = {m["mahalle"]: m for m in _mock("mahalleler.json")["mahalleler"]}
    for a in _mock("atamalar.json")["atamalar"]:
        if a["merkez_id"] == "M01":
            mm = mahalle[a["mahalle"]]
            assert abs(a["mesafe_m"] - haversine_m(mm["lat"], mm["lon"], m01["lat"], m01["lon"])) < 2


def test_sahte_ihtiyacta_ayni_ad():
    m01 = _m01(_mock("merkezler.json")["merkezler"])
    assert _m01(_mock("ihtiyac.json")["merkezler"])["ad"] == m01["ad"]

"""Isınma merkezleri: OSM adaylarından merkeze en yakın N tanesi, M01.. kimlikleriyle.

İnternet ya da OSM yoksa data/mock/merkezler.json kullanılır.
"""
from __future__ import annotations

import config
from modules.ortak.io import oku_json
from modules.toplanma import osm, sabitler
from modules.toplanma.mesafe import haversine_m


def merkezleri_hazirla(cevrimdisi: bool = False) -> tuple[list[dict], str]:
    """(merkezler, kaynak) döner; kaynak "osm" ya da "mock"."""
    adaylar = None if cevrimdisi else osm.merkezleri_cek()
    if not adaylar:
        veri, _ = oku_json("merkezler.json")
        return veri["merkezler"], "mock"

    adaylar = sorted(adaylar, key=lambda m: haversine_m(config.MERKEZ_LAT, config.MERKEZ_LON, m["lat"], m["lon"]))
    secilen = adaylar[: sabitler.EN_FAZLA_MERKEZ]
    return [{"merkez_id": f"M{i:02d}", **m} for i, m in enumerate(secilen, 1)], "osm"

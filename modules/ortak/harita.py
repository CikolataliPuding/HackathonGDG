"""Harita altlığı verisi: internetten sokak haritası çekmeden yol, bina ve mahalle adları (CLAUDE.md 4.7).

Kullanım: sayaç simülatörü binaları gerçek OSM bina şekillerine oturtmak için okur (modules/sayac/veri.py).

Önce data/raw/cache/harita.geojson (güncel), yoksa data/mock/harita.geojson okunur.
Veri © OpenStreetMap katkıcıları; atıf haritanın köşesinde görünür.
"""
from __future__ import annotations

import json

from modules.ortak.io import CACHE_DIR, MOCK_DIR

GEOJSON_ADI = "harita.geojson"


def altlik_verisi() -> dict | None:
    """Harita GeoJSON'u; ikisi de yoksa ya da okunamıyorsa None (arayüz yine açılır)."""
    for yol in (CACHE_DIR / GEOJSON_ADI, MOCK_DIR / GEOJSON_ADI):
        if yol.exists():
            try:
                return json.loads(yol.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
    return None


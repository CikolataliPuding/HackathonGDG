"""Isınma merkezleri: OSM adaylarından merkeze en yakın N tanesi, M01.. kimlikleriyle.

İnternet ya da OSM yoksa data/mock/merkezler.json kullanılır.
"""
from __future__ import annotations

import config
from modules.ortak.io import oku_json
from modules.toplanma import osm, sabitler
from modules.toplanma.mesafe import haversine_m
from modules.toplanma.zemin import normalize_ad


def merkezleri_hazirla(cevrimdisi: bool = False) -> tuple[list[dict], str]:
    """(merkezler, kaynak) döner; kaynak "osm" ya da "mock"."""
    adaylar = None if cevrimdisi else osm.merkezleri_cek()
    if not adaylar:
        veri, _ = oku_json("merkezler.json")
        return veri["merkezler"], "mock"

    adaylar = sorted(adaylar, key=lambda m: haversine_m(config.MERKEZ_LAT, config.MERKEZ_LON, m["lat"], m["lon"]))
    kamera = kamera_merkezini_bul(adaylar)
    if kamera is None:
        secilen = adaylar[: sabitler.EN_FAZLA_MERKEZ]
        return [{"merkez_id": f"M{i:02d}", **m} for i, m in enumerate(secilen, 1)], "osm"

    # Kameranın binası sabit kimliği alır; diğerleri uzaklık sırasıyla, o kimliği atlayarak numaralanır.
    digerleri = [m for m in adaylar if m is not kamera][: sabitler.EN_FAZLA_MERKEZ - 1]
    kimlikler = (f"M{i:02d}" for i in range(1, len(adaylar) + 2) if f"M{i:02d}" != sabitler.KAMERA_MERKEZ_ID)
    return [{"merkez_id": sabitler.KAMERA_MERKEZ_ID, "kamera": True, **kamera}] + [
        {"merkez_id": mid, **m} for mid, m in zip(kimlikler, digerleri, strict=False)
    ], "osm"


_SADE = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _sade(ad: str) -> str:
    """Arama için: Türkçe küçük harf + şapkasız/aksansız ("Atatürk İlkokulu" -> "ataturk ilkokulu")."""
    return normalize_ad(ad).translate(_SADE)


def kamera_merkezini_bul(adaylar: list[dict]) -> dict | None:
    """sabitler.KAMERA_MERKEZI_ADI ile eşleşen ilk aday (büyük/küçük harf ve ü/u farkı önemsiz, ad parçası yeter)."""
    if not sabitler.KAMERA_MERKEZI_ADI:
        return None
    aranan = _sade(sabitler.KAMERA_MERKEZI_ADI)
    for m in adaylar:
        if aranan in _sade(m["ad"]):
            return m
    print(f"[toplanma] UYARI: kamera merkezi '{sabitler.KAMERA_MERKEZI_ADI}' OSM adaylarında bulunamadı; "
          f"{sabitler.KAMERA_MERKEZ_ID} en yakın merkeze verildi")
    return None

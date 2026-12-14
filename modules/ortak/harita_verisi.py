"""Demo bölgesinin harita altlığı: OSM'den yollar, bina şekilleri ve mahalle adları.

Arayüz sokak haritasını internetten çekmek yerine bu geometriyi çizer; böylece salonda
internet olmasa da harita görünür.

Çalıştırma:
    python -m modules.ortak.harita_verisi            # önbellekten (yoksa OSM'den) üretir
    python -m modules.ortak.harita_verisi --yenile   # OSM'den yeniden çeker
    python -m modules.ortak.harita_verisi --mock     # sonucu data/mock/harita.geojson'a da yazar

Üretir: data/raw/cache/harita.geojson (repoya girmez)
        --mock ile data/mock/harita.geojson (repoya girer; internetsiz demonun yedeği)

Veri © OpenStreetMap katkıcıları, ODbL lisansı. Haritada bu atıf görünmeli.
"""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request

import config
from modules.ortak.io import CACHE_DIR, MOCK_DIR, simdi_iso

OVERPASS_ADRESI = "https://overpass-api.de/api/interpreter"
HAM_ONBELLEK = CACHE_DIR / "osm_harita_ham.json"
GEOJSON_ADI = "harita.geojson"
ATIF = "© OpenStreetMap katkıcıları (ODbL)"
ANA_YOLLAR = {"trunk", "primary", "secondary"}
ONDALIK = 5  # ~1 m; dosya boyutunu küçük tutar
KIRPMA_PAYI = 0.002  # derece (~200 m); yollar bölge sınırının bu kadar dışına kadar çizilir


def _sorgu() -> str:
    g, b, k, d = config.HARITA_SINIRI
    kutu = f"{g},{b},{k},{d}"
    return f"""[out:json][timeout:60];
(way[highway~"^(trunk|primary|secondary|tertiary|residential|unclassified)$"]({kutu});
 way[building]({kutu});
 node[place~"^(neighbourhood|suburb|quarter)$"]({kutu});
);
out geom qt;"""


def osm_cek(yenile: bool = False) -> dict | None:
    """Ham Overpass cevabı; önbellekte varsa oradan. Hata olursa None."""
    if not yenile and HAM_ONBELLEK.exists():
        return json.loads(HAM_ONBELLEK.read_text(encoding="utf-8"))
    print("[harita] OSM'den yollar, binalar ve mahalleler çekiliyor (Overpass)...")
    adres = OVERPASS_ADRESI + "?" + urllib.parse.urlencode({"data": _sorgu()})
    istek = urllib.request.Request(adres, headers={"User-Agent": "ayaz-hackathon"})
    try:
        with urllib.request.urlopen(istek, timeout=120) as cevap:
            ham = json.loads(cevap.read())
    except Exception as hata:  # ağ yok, 502, zaman aşımı...
        print(f"[harita] OSM çekimi başarısız: {hata}")
        return None
    HAM_ONBELLEK.parent.mkdir(parents=True, exist_ok=True)
    HAM_ONBELLEK.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
    return ham


def _nokta(p: dict) -> list[float]:
    return [round(p["lon"], ONDALIK), round(p["lat"], ONDALIK)]  # GeoJSON: [boylam, enlem]


def _kutuda(nokta: list[float]) -> bool:
    g, b, k, d = config.HARITA_SINIRI
    return g - KIRPMA_PAYI <= nokta[1] <= k + KIRPMA_PAYI and b - KIRPMA_PAYI <= nokta[0] <= d + KIRPMA_PAYI


def _yolu_kirp(noktalar: list[list[float]]) -> list[list[list[float]]]:
    """Overpass bölgeyi kesen yolun tamamını verir; sadece bölge içindeki parçaları tut."""
    parcalar, parca = [], []
    for n in noktalar:
        if _kutuda(n):
            parca.append(n)
        elif parca:
            parca.append(n)  # sınırı geçen ilk noktayı tut, yol kenarda kesik durmasın
            parcalar.append(parca)
            parca = []
    if parca:
        parcalar.append(parca)
    return [p for p in parcalar if len(p) >= 2]


def geojson_uret(ham: dict) -> dict:
    """Ham OSM cevabını sade bir GeoJSON'a çevirir: yol, bina ve mahalle (ad noktası)."""
    ozellikler = []
    for e in ham.get("elements", []):
        t = e.get("tags", {})
        if e["type"] == "node" and "place" in t and t.get("name"):
            ozellikler.append({"type": "Feature", "properties": {"tur": "mahalle", "ad": t["name"]},
                               "geometry": {"type": "Point", "coordinates": _nokta(e)}})
            continue
        g = [_nokta(p) for p in e.get("geometry", [])]
        if "building" in t and len(g) >= 4:
            if g[0] != g[-1]:
                g.append(g[0])
            ozellikler.append({"type": "Feature", "properties": {"tur": "bina", "bina_turu": t["building"]},
                               "geometry": {"type": "Polygon", "coordinates": [g]}})
        elif "highway" in t and len(g) >= 2:
            for parca in _yolu_kirp(g):
                ozellikler.append({"type": "Feature",
                                   "properties": {"tur": "yol", "ana": t["highway"] in ANA_YOLLAR},
                                   "geometry": {"type": "LineString", "coordinates": parca}})
    return {
        "type": "FeatureCollection",
        "meta": {"uretici": "rol4", "zaman": simdi_iso(), "kaynak": "OpenStreetMap (Overpass)",
                 "atif": ATIF, "sinir": list(config.HARITA_SINIRI)},
        "features": ozellikler,
    }


def yaz(veri: dict, mock: bool = False) -> list:
    yollar = [CACHE_DIR / GEOJSON_ADI] + ([MOCK_DIR / GEOJSON_ADI] if mock else [])
    metin = json.dumps(veri, ensure_ascii=False, separators=(",", ":"))
    for yol in yollar:
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text(metin, encoding="utf-8")
    return yollar


def main() -> None:
    p = argparse.ArgumentParser(description="Demo bölgesinin harita altlığı (OSM)")
    p.add_argument("--yenile", action="store_true", help="OSM'den yeniden çek")
    p.add_argument("--mock", action="store_true", help="data/mock/harita.geojson'a da yaz")
    a = p.parse_args()
    ham = osm_cek(a.yenile)
    if ham is None:
        raise SystemExit("[harita] OSM verisi yok; arayüz data/mock/harita.geojson ile çalışmaya devam eder.")
    veri = geojson_uret(ham)
    sayi = {t: sum(f["properties"]["tur"] == t for f in veri["features"]) for t in ("yol", "bina", "mahalle")}
    for yol in yaz(veri, a.mock):
        print(f"[harita] {yol} ({yol.stat().st_size // 1024} KB) · {sayi}")


if __name__ == "__main__":
    main()

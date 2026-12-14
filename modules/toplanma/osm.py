"""OpenStreetMap'ten mahalle konumları ve ısınma merkezi adayları.

- osmnx yalnızca fonksiyon içinde import edilir (CI ağır paketleri kurmuyor).
- Sonuçlar data/raw/cache/ altına önbelleğe yazılır; ikinci çalıştırma internetsiz çalışır.
- Her hata durumunda None döner; çağıran taraf data/mock/'a düşer.
"""
from __future__ import annotations

import json
import math

import config
from modules.ortak.io import CACHE_DIR
from modules.toplanma import sabitler

# OSM çekiminde beklenen hatalar: ağ/zaman aşımı (requests -> OSError), boş sonuç (osmnx ->
# ValueError türevi), paket yok (ImportError), beklenmeyen kolon (KeyError).
OSM_HATALARI = (OSError, ValueError, RuntimeError, ImportError, KeyError)

MAHALLE_CACHE = CACHE_DIR / "osm_mahalleler.json"
MERKEZ_CACHE = CACHE_DIR / "osm_merkezler.json"
SINIR_CACHE = CACHE_DIR / "osm_mahalle_sinirlari.json"

# Türkiye'de mahalle sınırları OSM'de genelde admin_level 8–10 arasında; il/ilçe (4, 6) alınmaz.
MAHALLE_ADMIN_SEVIYELERI = {"8", "9", "10"}
# Poligon sadeleştirme toleransı (derece, ~20 m). JSON'u küçük tutar, haritada fark edilmez.
SADELESTIRME_DERECE = 0.0002


def _cache_oku(yol):
    if yol.exists():
        try:
            return json.loads(yol.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
    return None


def _cache_yaz(yol, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")


def _deger(satir, kolon):
    """GeoDataFrame satırından değer; yoksa ya da NaN ise None."""
    v = satir.get(kolon) if hasattr(satir, "get") else None
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return v


def _ozellikleri_cek(etiketler: dict):
    import osmnx as ox  # ağır paket, sadece burada

    ox.settings.use_cache = True
    ox.settings.cache_folder = str(CACHE_DIR / "osmnx")
    ox.settings.requests_timeout = 60
    return ox.features.features_from_point(
        (config.MERKEZ_LAT, config.MERKEZ_LON), etiketler, dist=sabitler.ARAMA_YARICAPI_M
    )


def mahalleleri_cek(yenile: bool = False) -> list[dict] | None:
    """[{"mahalle": "Kızılay", "lat": .., "lon": ..}] ya da None."""
    if not yenile and (onbellek := _cache_oku(MAHALLE_CACHE)) is not None:
        return onbellek
    try:
        print("[toplanma] OSM'den mahalleler çekiliyor...")
        gdf = _ozellikleri_cek({"place": ["neighbourhood", "quarter", "suburb"]})
    except OSM_HATALARI as hata:
        print(f"[toplanma] OSM mahalle çekimi başarısız: {hata}")
        return None

    sonuc, gorulen = [], set()
    for _, satir in gdf.iterrows():
        ad = _deger(satir, "name")
        if not ad:
            continue
        ad = str(ad).replace(" Mahallesi", "").strip()
        if ad in gorulen:
            continue
        gorulen.add(ad)
        nokta = satir.geometry.representative_point()
        sonuc.append({"mahalle": ad, "lat": round(nokta.y, 6), "lon": round(nokta.x, 6)})

    if not sonuc:
        print("[toplanma] OSM'de mahalle bulunamadı")
        return None
    _cache_yaz(MAHALLE_CACHE, sonuc)
    print(f"[toplanma] {len(sonuc)} mahalle bulundu, önbelleğe yazıldı")
    return sonuc


def _tur(satir) -> str | None:
    amenity, leisure = _deger(satir, "amenity"), _deger(satir, "leisure")
    if amenity == "school":
        return "okul"
    if amenity == "place_of_worship":
        din = _deger(satir, "religion")
        # Türkiye'de etiketsiz ibadethanelerin çoğu cami; din etiketi varsa ve muslim değilse ele.
        return "cami" if din in (None, "muslim") else None
    if leisure == "sports_hall":
        return "spor_salonu"
    # sports_centre açık saha olabilir; açık sahada kimse ısınamaz (issue #13). Sadece bina etiketliyse.
    if leisure == "sports_centre" and _deger(satir, "building") not in (None, "no"):
        return "spor_salonu"
    return None


def kapasite(tur: str, alan_m2: float) -> int:
    """Alan varsa alan/KISI_BASINA_M2, yoksa tür bazlı sabit; her durumda tür üst sınırıyla kırpılır."""
    ust = sabitler.KAPASITE_UST[tur]
    if alan_m2 > 0:
        return max(sabitler.KAPASITE_ALT, min(int(alan_m2 / sabitler.KISI_BASINA_M2), ust))
    return min(sabitler.VARSAYILAN_KAPASITE[tur], ust)


def merkezleri_cek(yenile: bool = False) -> list[dict] | None:
    """merkezler.json şemasındaki liste (merkez_id hariç) ya da None."""
    if not yenile and (onbellek := _cache_oku(MERKEZ_CACHE)) is not None:
        # Eski önbellek eski kapasite kuralıyla yazılmış olabilir: kapasite her okumada yeniden hesaplanır.
        return [{**m, "kapasite": kapasite(m["tur"], m.get("alan_m2", 0))} for m in onbellek]
    try:
        import osmnx as ox

        print("[toplanma] OSM'den okul, cami ve spor salonları çekiliyor...")
        gdf = _ozellikleri_cek({
            "amenity": ["school", "place_of_worship"],
            "leisure": ["sports_centre", "sports_hall"],
        })
        projeksiyonlu = ox.projection.project_gdf(gdf)  # alan için metre cinsinden koordinat
    except OSM_HATALARI as hata:
        print(f"[toplanma] OSM merkez çekimi başarısız: {hata}")
        return None

    adaylar = []
    for (_, satir), alan_geom in zip(gdf.iterrows(), projeksiyonlu.geometry, strict=True):
        tur = _tur(satir)
        if tur is None:
            continue
        alan = alan_geom.area if alan_geom.geom_type in ("Polygon", "MultiPolygon") else 0.0
        nokta = satir.geometry.representative_point()
        ad = _deger(satir, "name") or f"İsimsiz {tur.replace('_', ' ')}"
        adaylar.append({
            "ad": str(ad), "tur": tur, "lat": round(nokta.y, 6), "lon": round(nokta.x, 6),
            "kapasite": kapasite(tur, alan), "alan_m2": round(alan),
        })

    if not adaylar:
        print("[toplanma] OSM'de uygun merkez bulunamadı")
        return None
    _cache_yaz(MERKEZ_CACHE, adaylar)
    print(f"[toplanma] {len(adaylar)} merkez adayı bulundu, önbelleğe yazıldı")
    return adaylar


def _mahalle_poligonu_mu(satir) -> bool:
    if satir.geometry.geom_type not in ("Polygon", "MultiPolygon"):
        return False
    if _deger(satir, "boundary") == "administrative":
        return str(_deger(satir, "admin_level")) in MAHALLE_ADMIN_SEVIYELERI
    return _deger(satir, "place") in ("neighbourhood", "quarter", "suburb")


def mahalle_sinirlarini_cek(yenile: bool = False) -> dict[str, dict] | None:
    """{"Kızılay": <GeoJSON geometri>} ya da None. OSM'de mahalle poligonu yoksa None."""
    if not yenile and (onbellek := _cache_oku(SINIR_CACHE)) is not None:
        return onbellek
    try:
        from shapely.geometry import mapping

        print("[toplanma] OSM'den mahalle sınırları çekiliyor...")
        gdf = _ozellikleri_cek({"boundary": "administrative", "place": ["neighbourhood", "quarter", "suburb"]})
    except OSM_HATALARI as hata:
        print(f"[toplanma] OSM sınır çekimi başarısız: {hata}")
        return None

    sinirlar: dict[str, dict] = {}
    for _, satir in gdf.iterrows():
        ad = _deger(satir, "name")
        if not ad or not _mahalle_poligonu_mu(satir):
            continue
        ad = str(ad).replace(" Mahallesi", "").strip()
        geom = satir.geometry.simplify(SADELESTIRME_DERECE, preserve_topology=True)
        sinirlar.setdefault(ad, mapping(geom))

    if not sinirlar:
        print("[toplanma] OSM'de mahalle poligonu bulunamadı; harita nokta/daire ile çizilir")
        return None
    _cache_yaz(SINIR_CACHE, sinirlar)
    print(f"[toplanma] {len(sinirlar)} mahalle sınırı bulundu, önbelleğe yazıldı")
    return sinirlar

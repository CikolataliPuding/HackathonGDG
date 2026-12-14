"""Bağımlılık grafı: gaz, elektrik ve yol kesintilerinin zincirleme etkisi (issue #27, AfetMesh uyarlaması).

Düğümler                      Kenarlar (etki yönü)
  elektrik:<mahalle>  ──▶  merkez:<id>     mahalledeki merkezin elektriği
  gaz:<mahalle>       ──▶  mahalle:<ad>    mahalledeki binaların ısınması
  yol:<merkez id>     ──▶  merkez:<id>     merkeze erişim

Kesilen kaynaktan başlayıp kenarlar boyunca yayılır:
  - elektrik kesik  → merkez elektrik_var=False; ısıtması elektriğe bağlıysa jenerator_gerekli=True
  - gaz kesik       → mahalle gaz_var=False (risk puanına ısınma yok etkisi)
  - yol kapalı      → merkez erisim_var=False (atama oraya kimseyi göndermez)

DÜRÜSTLÜK: Kesintiler gerçek bir kaynaktan gelmiyor; config.py'deki senaryo varsayımıdır.
Çıktıda meta.senaryo_kesintileri ile işaretlenir ve sunumda "senaryo" diye anılır.

CI'da networkx/shapely olmadığı için graf ve poligon testi bağımlılıksız yazıldı.
"""
from __future__ import annotations

from collections import defaultdict, deque

import config
from modules.toplanma.mesafe import haversine_m
from modules.toplanma.zemin import normalize_ad


# --- merkez hangi mahallede? ----------------------------------------------------
def _halka_icinde(lon: float, lat: float, halka: list) -> bool:
    """Işın atma (ray casting): nokta kapalı halkanın içinde mi? Koordinatlar GeoJSON sırası [boylam, enlem]."""
    icinde = False
    j = len(halka) - 1
    for i, (xi, yi) in enumerate(halka):
        xj, yj = halka[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            icinde = not icinde
        j = i
    return icinde


def poligon_icinde(lat: float, lon: float, geometri: dict) -> bool:
    """GeoJSON Polygon / MultiPolygon içinde mi (delikler hesaba katılır)."""
    if geometri.get("type") == "Polygon":
        parcalar = [geometri["coordinates"]]
    elif geometri.get("type") == "MultiPolygon":
        parcalar = geometri["coordinates"]
    else:
        return False
    for halkalar in parcalar:
        if halkalar and _halka_icinde(lon, lat, halkalar[0]) and not any(
            _halka_icinde(lon, lat, delik) for delik in halkalar[1:]
        ):
            return True
    return False


def merkezin_mahallesi(merkez: dict, mahalleler: list[dict]) -> str | None:
    """Önce mahalle sınırı (poligon), yoksa en yakın mahalle merkez noktası."""
    for m in mahalleler:
        if "sinir" in m and poligon_icinde(merkez["lat"], merkez["lon"], m["sinir"]):
            return m["mahalle"]
    konumlu = [m for m in mahalleler if "lat" in m and "lon" in m]
    if not konumlu:
        return None
    return min(konumlu, key=lambda m: haversine_m(merkez["lat"], merkez["lon"], m["lat"], m["lon"]))["mahalle"]


# --- graf ----------------------------------------------------------------------
class BagimlilikGrafi:
    """Yönlü graf: kaynak → etkilenen. Kesintiler BFS ile yayılır."""

    def __init__(self) -> None:
        self.kenarlar: dict[str, set[str]] = defaultdict(set)

    def ekle(self, kaynak: str, hedef: str) -> None:
        self.kenarlar[kaynak].add(hedef)

    def etkilenenler(self, kesilenler: set[str]) -> set[str]:
        """Kesilen kaynaklardan ulaşılabilen bütün düğümler (kaynaklar hariç)."""
        gorulen, kuyruk = set(kesilenler), deque(kesilenler)
        while kuyruk:
            for hedef in self.kenarlar.get(kuyruk.popleft(), ()):
                if hedef not in gorulen:
                    gorulen.add(hedef)
                    kuyruk.append(hedef)
        return gorulen - set(kesilenler)


def graf_kur(mahalleler: list[dict], merkezler: list[dict]) -> tuple[BagimlilikGrafi, dict[str, str | None]]:
    """(graf, {merkez_id: mahalle})."""
    g = BagimlilikGrafi()
    konum = {m["merkez_id"]: merkezin_mahallesi(m, mahalleler) for m in merkezler}
    for mah in mahalleler:
        g.ekle(f"gaz:{normalize_ad(mah['mahalle'])}", f"mahalle:{mah['mahalle']}")
    for m in merkezler:
        if (mah_adi := konum[m["merkez_id"]]) is not None:
            g.ekle(f"elektrik:{normalize_ad(mah_adi)}", f"merkez:{m['merkez_id']}")
        g.ekle(f"yol:{m['merkez_id']}", f"merkez:{m['merkez_id']}")
    return g, konum


def senaryo_kesintileri() -> set[str]:
    """config'teki senaryodan kesilen kaynak düğümleri."""
    return (
        {f"gaz:{normalize_ad(a)}" for a in config.GAZ_KESIK_MAHALLELER}
        | {f"elektrik:{normalize_ad(a)}" for a in config.ELEKTRIK_KESIK_MAHALLELER}
        | {f"yol:{mid}" for mid in config.ERISIMI_KAPALI_MERKEZLER}
    )


def kesintileri_uygula(mahalleler: list[dict], merkezler: list[dict]) -> list[str]:
    """Senaryodaki kesintileri yayar; mahalle ve merkez kayıtlarına alanları yazar, uyarıları döner.

    mahalle: gaz_var · merkez: elektrik_var, jenerator_gerekli, erisim_var, mahalle
    """
    g, konum = graf_kur(mahalleler, merkezler)
    kesilen = senaryo_kesintileri()
    etkilenen = g.etkilenenler(kesilen)

    for mah in mahalleler:
        mah["gaz_var"] = f"gaz:{normalize_ad(mah['mahalle'])}" not in kesilen

    uyarilar = []
    for m in merkezler:
        mid = m["merkez_id"]
        m["mahalle"] = konum[mid]
        elektrik_kesik = konum[mid] is not None and f"elektrik:{normalize_ad(konum[mid])}" in kesilen
        m["elektrik_var"] = not elektrik_kesik
        m["jenerator_gerekli"] = elektrik_kesik and m["tur"] in config.ELEKTRIGE_BAGIMLI_ISITMA
        m["erisim_var"] = f"yol:{mid}" not in kesilen
        if f"merkez:{mid}" not in etkilenen:
            continue
        if not m["erisim_var"]:
            uyarilar.append(f"{mid}: yol kapalı, merkeze kimse yönlendirilmiyor (senaryo)")
        if m["jenerator_gerekli"]:
            uyarilar.append(f"{mid}: elektrik yok, ısıtma için jeneratör gerekli (senaryo)")
    return uyarilar

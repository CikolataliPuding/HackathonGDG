"""Deprem simülasyonu taslağının harita verisini günceller -> taslak/ayaz_deprem_simulasyonu.html

Çalıştırma: py taslak/uret_sim.py            (önbellekteki OSM verisiyle)
            py taslak/uret_sim.py --yenile   (OSM'den yeniden çeker: binalar, adlı yollar, adresler)

Sayfa tek dosyadır: bu betik sadece içindeki `const VERI = ...;` satırını yeniden yazar,
HTML ve JavaScript'e dokunmaz. Sayfayı düzenlemek için doğrudan HTML dosyasını düzenleyin.

Kaynaklar: OSM (Overpass, ODbL) -> data/raw/cache/taslak_osm.json; yoksa harita altlığı
(data/raw/cache/harita.geojson ya da data/mock/harita.geojson, adsız). Mahalle zemin duyarlılığı
(mahalleler.json), ısınma merkezleri (merkezler.json), simüle deprem (data/mock/deprem.json).
Kişi, kamera ve saha bildirimi verisi sayfada tohumlu simülasyonla üretilir (CLAUDE.md 7.5, 5.2.7);
bu betik kişi verisi yazmaz.

Adres: OSM'de kapı numarası çok az. Bina adres etiketi ya da adres noktası varsa o yazılır (kaynak "osm"),
yoksa en yakın adlı yol "yakın" olarak yazılır (kaynak "yakin_yol"). Kapı numarası uydurulmaz.
"""
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
import config  # noqa: E402

GUNEY, BATI, KUZEY, DOGU = config.HARITA_SINIRI
LAT0, LON0 = (GUNEY + KUZEY) / 2, (BATI + DOGU) / 2
MX = 111320 * math.cos(math.radians(LAT0))  # boylam derecesi -> metre
MY = 110540                                   # enlem derecesi -> metre
OSM_ONBELLEK = KOK / "data/raw/cache/taslak_osm.json"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
ANA_YOL = {"trunk", "primary", "secondary"}
YOL_TURU = "trunk|primary|secondary|tertiary|residential|unclassified|living_street|pedestrian"
KONUT_DISI = {"mosque": "cami", "school": "okul", "hospital": "hastane", "retail": "ticari",
              "commercial": "ticari", "roof": "sundurma", "university": "okul", "kindergarten": "okul",
              "public": "kamu", "government": "kamu", "industrial": "sanayi", "warehouse": "sanayi"}
YAKIN_YOL_ESIK_M = 120


def oku(ad):
    for klasor in ("shared", "mock"):
        yol = KOK / "data" / klasor / f"{ad}.json"
        if yol.exists():
            return json.loads(yol.read_text(encoding="utf-8"))
    raise SystemExit(f"{ad}.json bulunamadı")


def osm_cek():
    kutu = f"{GUNEY},{BATI},{KUZEY},{DOGU}"
    sorgu = f"""[out:json][timeout:90];
(way[highway~"^({YOL_TURU})$"]({kutu});
 way[building]({kutu});
 node["addr:street"]({kutu});
 node[place~"^(neighbourhood|suburb|quarter)$"]({kutu});
);
out geom qt;"""
    for adres in OVERPASS:
        try:
            print(f"OSM çekiliyor: {adres}")
            istek = urllib.request.Request(adres, data=urllib.parse.urlencode({"data": sorgu}).encode(),
                                           headers={"User-Agent": "ayaz-hackathon-taslak"})
            ham = json.loads(urllib.request.urlopen(istek, timeout=150).read())
            OSM_ONBELLEK.parent.mkdir(parents=True, exist_ok=True)
            OSM_ONBELLEK.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
            return ham
        except Exception as hata:  # 502, zaman aşımı, ağ yok
            print(f"  başarısız: {hata}")
            time.sleep(2)
    return None


def xy(lon, lat):
    return (lon - LON0) * MX, (lat - LAT0) * MY


def r5(v):
    return round(v, 5)


def alan_merkez(halka):
    """halka: [(x,y)...] metre; işaretli alan ve ağırlık merkezi."""
    a = cx = cy = 0.0
    for i in range(len(halka)):
        x0, y0 = halka[i]
        x1, y1 = halka[(i + 1) % len(halka)]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    a /= 2
    if abs(a) < 1e-6:
        return 0.0, sum(p[0] for p in halka) / len(halka), sum(p[1] for p in halka) / len(halka)
    return a, cx / (6 * a), cy / (6 * a)


def icinde(x, y, halka):
    ic = False
    j = len(halka) - 1
    for i in range(len(halka)):
        xi, yi = halka[i]
        xj, yj = halka[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ic = not ic
        j = i
    return ic


def nokta_dogru(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def kaynaktan_oku():
    """(binalar, yollar, yerler, adres_noktalari, kaynak) -> lon/lat halkalar."""
    ham = None
    if "--yenile" in sys.argv or not OSM_ONBELLEK.exists():
        ham = osm_cek()
    if ham is None and OSM_ONBELLEK.exists():
        ham = json.loads(OSM_ONBELLEK.read_text(encoding="utf-8"))
    if ham is not None:
        binalar, yollar, yerler, adresler = [], [], [], []
        for e in ham["elements"]:
            t = e.get("tags", {})
            if e["type"] == "node":
                if "place" in t and "name" in t:
                    yerler.append({"ad": t["name"], "lon": e["lon"], "lat": e["lat"]})
                elif "addr:street" in t:
                    adresler.append({"lon": e["lon"], "lat": e["lat"], "sokak": t["addr:street"],
                                     "no": t.get("addr:housenumber")})
                continue
            g = [(p["lon"], p["lat"]) for p in e.get("geometry", [])]
            if "building" in t and len(g) >= 4:
                binalar.append({"g": g, "tur": t["building"], "kat": t.get("building:levels"), "ad": t.get("name"),
                                "sokak": t.get("addr:street"), "no": t.get("addr:housenumber")})
            elif "highway" in t and len(g) >= 2:
                yollar.append({"g": g, "ana": t["highway"] in ANA_YOL, "ad": t.get("name")})
        return binalar, yollar, yerler, adresler, "OpenStreetMap (Overpass), " + OSM_ONBELLEK.name
    altlik_yolu = KOK / "data/raw/cache/harita.geojson"
    if not altlik_yolu.exists():
        altlik_yolu = KOK / "data/mock/harita.geojson"
    altlik = json.loads(altlik_yolu.read_text(encoding="utf-8"))
    binalar, yollar, yerler = [], [], []
    for f in altlik["features"]:
        p, g = f["properties"], f["geometry"]
        if p["tur"] == "bina" and g["type"] == "Polygon":
            binalar.append({"g": [tuple(c) for c in g["coordinates"][0]], "tur": p.get("bina_turu", "yes")})
        elif p["tur"] == "yol" and g["type"] == "LineString":
            yollar.append({"g": [tuple(c) for c in g["coordinates"]], "ana": bool(p.get("ana")), "ad": None})
        elif p["tur"] == "mahalle":
            yerler.append({"ad": p["ad"], "lon": g["coordinates"][0], "lat": g["coordinates"][1]})
    return binalar, yollar, yerler, [], altlik_yolu.relative_to(KOK).as_posix() + " (adsız)"


ham_binalar, ham_yollar, ham_yerler, adres_noktalari, kaynak = kaynaktan_oku()

# mahalleler ve zemin duyarlılığı
duyarlilik = {m["mahalle"]: m["zemin_duyarliligi"] for m in oku("mahalleler")["mahalleler"]}
yerler = []
for y in ham_yerler:
    zemin = "yuksek" if y["ad"] in config.YUKSEK_DUYARLI_MAHALLELER else duyarlilik.get(y["ad"], "orta")
    x, yy = xy(y["lon"], y["lat"])
    yerler.append({"ad": y["ad"], "lon": r5(y["lon"]), "lat": r5(y["lat"]), "x": round(x), "y": round(yy),
                   "zemin": zemin, "hasar": round(config.TABAN_HASAR_OLASILIGI * config.ZEMIN_AGIRLIGI[zemin], 3)})

# adlı yol parçaları (metre) en yakın yol için
adli = []
for y in ham_yollar:
    if y["ad"]:
        pts = [xy(*p) for p in y["g"]]
        adli += [(y["ad"], pts[i], pts[i + 1]) for i in range(len(pts) - 1)]

binalar = []
adresli = yakin = 0
for b in ham_binalar:
    halka = list(b["g"])
    if len(halka) > 1 and halka[0] == halka[-1]:
        halka.pop()
    if len(halka) < 3:
        continue
    m = [xy(*p) for p in halka]
    a, cx, cy = alan_merkez(m)
    if a < 0:
        halka.reverse()
    lon, lat = cx / MX + LON0, cy / MY + LAT0
    mahalle = (min(range(len(yerler)), key=lambda k: (yerler[k]["x"] - cx) ** 2 + (yerler[k]["y"] - cy) ** 2)
               if yerler else None)
    adres, adres_kaynak = None, None
    if b.get("sokak"):
        adres, adres_kaynak = b["sokak"] + (f" No: {b['no']}" if b.get("no") else ""), "osm"
    else:
        for n in adres_noktalari:
            if icinde(*xy(n["lon"], n["lat"]), m):
                adres, adres_kaynak = n["sokak"] + (f" No: {n['no']}" if n.get("no") else ""), "osm"
                break
    if adres is None and adli:
        en = min(adli, key=lambda s: nokta_dogru(cx, cy, *s[1], *s[2]))
        if nokta_dogru(cx, cy, *en[1], *en[2]) <= YAKIN_YOL_ESIK_M:
            adres, adres_kaynak = en[0], "yakin_yol"
    adresli += adres_kaynak == "osm"
    yakin += adres_kaynak == "yakin_yol"
    kat = None
    try:
        kat = max(1, min(40, round(float(b.get("kat")))))
    except (TypeError, ValueError):
        pass
    binalar.append({
        "type": "Feature", "id": len(binalar),
        "geometry": {"type": "Polygon", "coordinates": [[[r5(p[0]), r5(p[1])] for p in halka + [halka[0]]]]},
        "properties": {"t": KONUT_DISI.get(b["tur"], "konut"), "A": round(abs(a)), "x": round(cx), "y": round(cy),
                       "lon": r5(lon), "lat": r5(lat), "m": mahalle, "kat": kat, "ad": b.get("ad"),
                       "adres": adres, "ak": adres_kaynak},
    })

yollar = [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[r5(p[0]), r5(p[1])] for p in y["g"]]},
           "properties": {"ana": 1 if y["ana"] else 0, **({"ad": y["ad"]} if y["ad"] else {})}} for y in ham_yollar]

merkezler = []
for m in oku("merkezler")["merkezler"]:
    merkezler.append({"id": m["merkez_id"], "ad": m["ad"], "tur": m["tur"], "kapasite": m["kapasite"],
                      "lon": r5(m["lon"]), "lat": r5(m["lat"]), "erisim": m.get("erisim_var", True)})

deprem = json.loads((KOK / "data/mock/deprem.json").read_text(encoding="utf-8"))
olay = deprem["olay"]

veri = {
    "meta": {"atif": "© OpenStreetMap katkıcıları (ODbL)", "kaynak": kaynak,
             "lat0": LAT0, "lon0": LON0, "mx": MX, "my": MY,
             "sinir": [BATI, GUNEY, DOGU, KUZEY]},
    "senaryo": {"deprem_zamani": config.DEPREM_ZAMANI, "sicaklik": config.HAVA_SICAKLIK_C,
                "ruzgar": config.HAVA_RUZGAR_KMH, "kilit_dk": config.KILIT_SURESI_DK,
                "kucuk_bina": config.KUCUK_BINA_DAIRE_ESIGI, "sigma0": config.KAMERA_HATA_SIGMA0,
                "birikme_k": config.KAMERA_BIRIKME_K, "tutarsiz_esik": config.KAYNAK_TUTARSIZ_ESIGI,
                "tohum": config.SIM_TOHUM, "kamerali_oran": config.SIM_KAMERALI_BINA_ORANI,
                "duyarlilik": config.SIM_KAMERA_DUYARLILIK, "kesinlik": config.SIM_KAMERA_KESINLIK,
                "veri_eski_dk": config.VERI_ESKI_ESIK_DK, "alarm_esigi": config.DEPREM_ALARM_ESIGI},
    "simule_deprem": {"olay": olay, "etki_yaricapi_km": deprem.get("etki_yaricapi_km"),
                      "afet_ilani_onerisi": deprem.get("afet_ilani_onerisi", True),
                      "demo_bolgesinde": deprem.get("demo_bolgesinde", True), "kaynak": "mock"},
    "binalar": {"type": "FeatureCollection", "features": binalar},
    "yollar": {"type": "FeatureCollection", "features": yollar},
    "yerler": yerler, "merkezler": merkezler,
}

sayfa_yolu = KOK / "taslak/ayaz_deprem_simulasyonu.html"
sayfa = sayfa_yolu.read_text(encoding="utf-8")
satir = "const VERI = " + json.dumps(veri, ensure_ascii=False, separators=(",", ":")) + ";"
cikti, adet = re.subn(r"^const VERI = .*;$", lambda _: satir, sayfa, count=1, flags=re.M)
if adet != 1:
    raise SystemExit("Sayfada 'const VERI = ...;' satırı bulunamadı")
sayfa_yolu.write_text(cikti, encoding="utf-8")
print(f"{len(cikti) // 1024} KB, {len(binalar)} bina ({adresli} OSM adresli, {yakin} en yakın adlı yol), "
      f"{len(yollar)} yol ({sum('ad' in y['properties'] for y in yollar)} adlı), {len(yerler)} mahalle "
      f"· kaynak: {kaynak}")

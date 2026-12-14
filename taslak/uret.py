"""Taslak sayfanın verisini günceller: data/mock + OSM önbelleği (data/raw/cache) -> taslak/ayaz_komuta_merkezi.html

Çalıştırma: py taslak/uret.py
Sayfa tek dosyadır: bu betik sadece içindeki `const VERI = ...;` satırını yeniden yazar,
HTML ve JavaScript'e dokunmaz. Sayfayı düzenlemek için doğrudan HTML dosyasını düzenleyin.
Not: Sadece taslak içindir. Konumlar gerçek OSM verisi, sayılar sahte (data/mock).
"""
import copy
import json
import math
import re
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GUNEY, BATI, KUZEY, DOGU = 39.738, 39.476, 39.762, 39.508
KX = math.cos(math.radians(39.75))  # boylamı metreye yakın ölçeğe çekmek için
TASLAK_AD = {"Örnek Mahalle A": "Cumhuriyet", "Örnek Mahalle B": "Hocabey"}
KONUT = {"yes", "residential", "apartments", "house"}


def oku(ad):
    return json.load(open(KOK / "data" / "mock" / f"{ad}.json", encoding="utf-8"))


osm = json.load(open(KOK / "data/raw/cache/osm_erzincan_merkez.json", encoding="utf-8"))["elements"]
yerler = {e["tags"]["name"]: (e["lat"], e["lon"]) for e in osm if "place" in e.get("tags", {})}


def yuvarla(p):
    return [round(p[0], 5), round(p[1], 5)]


def kirp(poli, a, b, c):
    """a*x + b*y <= c yarı düzlemine göre kırp (x=lon*KX, y=lat)."""
    cikti = []
    for i in range(len(poli)):
        p, q = poli[i], poli[(i + 1) % len(poli)]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            cikti.append(p)
        if fp * fq < 0:
            t = fp / (fp - fq)
            cikti.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return cikti


def voronoi():
    noktalar = {ad: (lon * KX, lat) for ad, (lat, lon) in yerler.items()}
    kutu = [(BATI * KX, GUNEY), (DOGU * KX, GUNEY), (DOGU * KX, KUZEY), (BATI * KX, KUZEY)]
    hucre = {}
    for ad, (x, y) in noktalar.items():
        poli = kutu
        for diger, (x2, y2) in noktalar.items():
            if diger != ad:
                poli = kirp(poli, x2 - x, y2 - y, (x2 * x2 + y2 * y2 - x * x - y * y) / 2)
        hucre[ad] = [yuvarla((py, px / KX)) for px, py in poli]
    return hucre


def en_yakin_mahalle(lat, lon):
    return min(yerler, key=lambda ad: ((yerler[ad][0] - lat) ** 2 + ((yerler[ad][1] - lon) * KX) ** 2))


binalar_osm = []
yollar = []
for e in osm:
    t = e.get("tags", {})
    g = [(p["lat"], p["lon"]) for p in e.get("geometry", [])]
    if not g:
        continue
    if "building" in t:
        lat = sum(p[0] for p in g) / len(g)
        lon = sum(p[1] for p in g) / len(g)
        binalar_osm.append({"g": [yuvarla(p) for p in g], "lat": lat, "lon": lon, "tur": t.get("building"),
                            "mahalle": en_yakin_mahalle(lat, lon), "kullanildi": False})
    elif "highway" in t:
        yollar.append([0 if t["highway"] in ("trunk", "primary", "secondary") else 1, [yuvarla(p) for p in g]])


def bina_sec(mahalle, kosul):
    lat0, lon0 = yerler[mahalle]
    adaylar = [b for b in binalar_osm if not b["kullanildi"] and kosul(b)]
    adaylar.sort(key=lambda b: (b["mahalle"] != mahalle, (b["lat"] - lat0) ** 2 + ((b["lon"] - lon0) * KX) ** 2))
    b = adaylar[0]
    b["kullanildi"] = True
    return b


mahalleler = oku("mahalleler")["mahalleler"]
for m in mahalleler:
    m["mahalle"] = TASLAK_AD.get(m["mahalle"], m["mahalle"])
    m["lat"], m["lon"] = yerler[m["mahalle"]]

bf = oku("binalar")


def binaya_oturt(liste):
    cikti = []
    for b in copy.deepcopy(liste):
        b["mahalle"] = TASLAK_AD.get(b["mahalle"], b["mahalle"])
        o = bina_sec(b["mahalle"], lambda x: x["tur"] in KONUT and len(x["g"]) >= 4)
        b["lat"], b["lon"], b["g"] = round(o["lat"], 5), round(o["lon"], 5), o["g"]
        cikti.append(b)
    return cikti


binalar = binaya_oturt(bf["binalar"])
verisiz = binaya_oturt(bf["verisiz_binalar"])

TUR_OSM = {"okul": {"school"}, "cami": {"mosque"}, "spor_salonu": {"sports_hall", "yes"}}
YAKIN = {"M01": "Kızılay", "M02": "Karaağaç", "M03": "Yenimahalle", "M04": "İnönü"}
merkezler = oku("merkezler")["merkezler"]
spor = [e for e in osm if e.get("tags", {}).get("leisure") == "sports_hall"]
for m in merkezler:
    if m["tur"] == "spor_salonu" and spor:
        g = spor[0]["geometry"]
        m["lat"], m["lon"] = sum(p["lat"] for p in g) / len(g), sum(p["lon"] for p in g) / len(g)
    else:
        o = bina_sec(YAKIN[m["merkez_id"]], lambda x, t=m["tur"]: x["tur"] in TUR_OSM.get(t, {"school"}))
        m["lat"], m["lon"] = o["lat"], o["lon"]
    m["lat"], m["lon"] = round(m["lat"], 5), round(m["lon"], 5)

at = oku("atamalar")
for a in at["atamalar"]:
    a["mahalle"] = TASLAK_AD.get(a["mahalle"], a["mahalle"])

veri = {
    "mahalleler": mahalleler, "binalar": binalar, "verisiz": verisiz, "merkezler": merkezler,
    "doluluk": oku("merkez_doluluk")["merkezler"], "atamalar": at["atamalar"], "uyarilar": at["uyarilar"],
    "geo": {
        "hucre": voronoi(),
        "yerler": {ad: yuvarla(p) for ad, p in yerler.items()},
        "yollar": yollar,
        "binalar": [b["g"] for b in binalar_osm if not b["kullanildi"]],
        "sinir": [[GUNEY, BATI], [KUZEY, DOGU]],
    },
}
sayfa_yolu = KOK / "taslak/ayaz_komuta_merkezi.html"
sayfa = sayfa_yolu.read_text(encoding="utf-8")
satir = "const VERI = " + json.dumps(veri, ensure_ascii=False, separators=(",", ":")) + ";"
cikti, adet = re.subn(r"^const VERI = .*;$", lambda _: satir, sayfa, count=1, flags=re.M)
if adet != 1:
    raise SystemExit("Sayfada 'const VERI = ...;' satırı bulunamadı")
sayfa_yolu.write_text(cikti, encoding="utf-8")
print(f"{len(cikti) // 1024} KB · {len(binalar_osm)} bina · {len(yollar)} yol · {len(yerler)} mahalle")

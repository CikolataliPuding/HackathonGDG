"""Kandilli Rasathanesi'nden (KRDAE) deprem verisi: olay, etkilenen bölge ve afet ilanı ÖNERİSİ (issue #48).

Akış: son depremler -> demo bölgesini etkileyen en büyük olay -> etki yarıçapı -> içinde kalan mahalleler
-> eşik aşıldıysa afet_ilani_onerisi = true. İlan kararı yine görevlide (Rol 2'nin kilidi ve denetim kaydı).

ÖNEMLİ: Kandilli verisi depremden ÖNCE uyarı vermez; deprem çözüldükten sonra yayınlanır. Bu bir müdahale
tetikleyicisidir, erken uyarı değil.

Kaynak biçimi (14 Aralık 2026'da sayfa açılıp kontrol edildi; config.KANDILLI_URL):
    <pre> içinde sabit sütunlu metin tablo, kodlama windows-1254:
    Tarih      Saat      Enlem(N)  Boylam(E) Derinlik(km)  MD   ML   Mw    Yer      Çözüm Niteliği
    2026.12.12 08:50:30  39.8333   39.0043        5.0      -.-  2.0  -.-   KEDEK-KEMAH (ERZINCAN)   İlksel
    Boş büyüklük "-.-". Çözüm niteliği "İlksel" ya da "REVIZE01   (2026.12.09 14:48:57)".
    Büyüklük olarak sırayla Mw, ML, MD'nin ilk dolu olanı alınır.

İnternetsiz yedek (zorunlu, #45): çekim ya da ayrıştırma başarısızsa data/mock/deprem.json (Erzincan'da simüle
olay); ya da --elle ile büyüklük ve konum girilir. İkisinde de meta.sentetik = true.

Çalıştırma:
    python -m modules.toplanma.kandilli                     # Kandilli'yi dene, olmazsa mock
    python -m modules.toplanma.kandilli --cevrimdisi        # doğrudan mock (demo)
    python -m modules.toplanma.kandilli --elle --buyukluk 6.8 --lat 39.75 --lon 39.50
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime

import config
from modules.ortak.io import MOCK_DIR, meta, oku_json, yaz_json
from modules.ortak.schemas import dogrula
from modules.toplanma.mesafe import haversine_m

BOS = "-.-"
_SATIR = re.compile(
    r"^(?P<tarih>\d{4}\.\d{2}\.\d{2})\s+(?P<saat>\d{2}:\d{2}:\d{2})\s+(?P<lat>-?\d+\.\d+)\s+(?P<lon>-?\d+\.\d+)\s+"
    r"(?P<derinlik>\d+(?:\.\d+)?)\s+(?P<md>\S+)\s+(?P<ml>\S+)\s+(?P<mw>\S+)\s+(?P<kalan>.+?)\s*$"
)
_PRE = re.compile(r"<pre[^>]*>(.*?)</pre>", re.S | re.I)


# --- ayrıştırma -------------------------------------------------------------------------
def _buyukluk(mw: str, ml: str, md: str) -> tuple[float, str] | None:
    """Mw > ML > MD sırasıyla ilk dolu büyüklük ve türü."""
    for deger, tur in ((mw, "Mw"), (ml, "ML"), (md, "MD")):
        if deger != BOS:
            try:
                return float(deger), tur
            except ValueError:
                continue
    return None


def satiri_ayristir(satir: str) -> dict | None:
    """Kandilli tablosunun bir veri satırı -> olay sözlüğü; veri satırı değilse None."""
    m = _SATIR.match(satir.strip())
    if not m:
        return None
    b = _buyukluk(m["mw"], m["ml"], m["md"])
    if b is None:
        return None
    # "Yer" ile "Çözüm Niteliği" arasında 2+ boşluk var; yer adının içinde tek boşluk olabilir ("GIRIT ADASI").
    parcalar = re.split(r"\s{2,}", m["kalan"].strip(), maxsplit=1)
    yer = parcalar[0].strip()
    nitelik = parcalar[1].strip() if len(parcalar) > 1 else ""
    zaman = datetime.strptime(f"{m['tarih']} {m['saat']}", "%Y.%m.%d %H:%M:%S").isoformat()
    return {
        "zaman": zaman, "buyukluk": b[0], "buyukluk_turu": b[1], "derinlik_km": float(m["derinlik"]),
        "lat": float(m["lat"]), "lon": float(m["lon"]), "yer": yer,
        "cozum_niteligi": nitelik, "kaynak_kimligi": f"KRDAE {m['tarih']} {m['saat']}",
    }


def ayristir(metin: str) -> list[dict]:
    """Sayfanın HTML'i ya da <pre> içeriği -> olaylar (başlık ve ayırıcı satırlar atlanır)."""
    pre = _PRE.search(metin)
    govde = pre.group(1) if pre else metin
    return [o for o in (satiri_ayristir(s) for s in govde.splitlines()) if o is not None]


def son_depremler() -> list[dict] | None:
    """Kandilli'den çeker; ağ ya da ayrıştırma hatasında None (çağıran yedeğe düşer)."""
    try:
        import requests  # CI'da yok; sadece burada

        yanit = requests.get(config.KANDILLI_URL, timeout=config.KANDILLI_ZAMAN_ASIMI_SN)
        yanit.raise_for_status()
        metin = yanit.content.decode("windows-1254", errors="replace")
    except Exception as hata:  # noqa: BLE001 - her ağ hatasında yedeğe düşmek istenen davranış
        print(f"[kandilli] çekim başarısız: {hata}")
        return None
    olaylar = ayristir(metin)
    if not olaylar:
        print("[kandilli] sayfada olay satırı bulunamadı (biçim değişmiş olabilir)")
        return None
    print(f"[kandilli] {len(olaylar)} olay okundu")
    return olaylar


# --- etki alanı ---------------------------------------------------------------------------
def etki_yaricapi_km(buyukluk: float) -> float:
    """YAKLAŞIK, VARSAYIM: log10(km) = A + B·M, alt sınırlı (config)."""
    return max(config.ETKI_YARICAPI_MIN_KM, 10 ** (config.ETKI_YARICAPI_A + config.ETKI_YARICAPI_B * buyukluk))


def demo_merkezine_uzaklik_km(olay: dict) -> float:
    return haversine_m(olay["lat"], olay["lon"], config.MERKEZ_LAT, config.MERKEZ_LON) / 1000


def demo_bolgesinde(olay: dict) -> bool:
    """Demo bölgesinin merkezi, olayın etki yarıçapı içinde mi?"""
    return demo_merkezine_uzaklik_km(olay) <= etki_yaricapi_km(olay["buyukluk"])


def en_ilgili_olay(olaylar: list[dict]) -> dict | None:
    """Demo bölgesini etkileyen en büyük olay; hiçbiri etkilemiyorsa listedeki en büyük olay."""
    if not olaylar:
        return None
    etkileyen = [o for o in olaylar if demo_bolgesinde(o)]
    return max(etkileyen or olaylar, key=lambda o: (o["buyukluk"], o["zaman"]))


def etkilenen_mahalleler(olay: dict, yaricap_km: float) -> list[str]:
    """Konumu bilinen ve etki yarıçapında kalan mahalleler (mahalleler.json; yoksa mock)."""
    veri, _ = oku_json("mahalleler.json")
    return [
        m["mahalle"] for m in veri.get("mahalleler", [])
        if "lat" in m and "lon" in m and haversine_m(olay["lat"], olay["lon"], m["lat"], m["lon"]) / 1000 <= yaricap_km
    ]


def deprem_dosyasi(olay: dict, kaynak: str) -> dict:
    """deprem.json içeriği (CLAUDE.md 4.8)."""
    yaricap = etki_yaricapi_km(olay["buyukluk"])
    bolgede = demo_bolgesinde(olay)
    mahalleler = etkilenen_mahalleler(olay, yaricap) if bolgede else []
    oneri = bolgede and olay["buyukluk"] >= config.DEPREM_ALARM_ESIGI
    if not bolgede:
        aciklama = f"{olay['yer']} demo bölgesi dışında; sistem her il için çalışır, demo Erzincan"
    elif oneri:
        aciklama = f"M{olay['buyukluk']:.1f} demo bölgesini etkiliyor: afet ilanı ÖNERİLİR, karar görevlide"
    else:
        aciklama = f"M{olay['buyukluk']:.1f} eşiğin ({config.DEPREM_ALARM_ESIGI}) altında; izleniyor"
    return {
        "meta": meta("rol3", kaynak=kaynak, sentetik=kaynak != "kandilli",
                     **{"not": "Kandilli erken uyarı değildir; etki yarıçapı yaklaşık bir varsayımdır"}),
        "olay": olay,
        "etkilenen_mahalleler": mahalleler,
        "etki_yaricapi_km": round(yaricap, 1),
        "demo_bolgesinde": bolgede,
        "demo_merkezine_uzaklik_km": round(demo_merkezine_uzaklik_km(olay), 1),
        "afet_ilani_onerisi": oneri,
        "aciklama": aciklama,
    }


# --- yedekler ve giriş ----------------------------------------------------------------------
def mock_olay() -> dict:
    """data/mock/deprem.json'daki simüle olay (data/shared'deki eski çıktı değil, her zaman mock)."""
    with open(MOCK_DIR / "deprem.json", encoding="utf-8") as f:
        return json.load(f)["olay"]


def elle_olay(buyukluk: float, lat: float, lon: float, derinlik_km: float = 10.0, zaman: str | None = None) -> dict:
    return {
        "zaman": zaman or config.DEPREM_ZAMANI, "buyukluk": buyukluk, "buyukluk_turu": "elle",
        "derinlik_km": derinlik_km, "lat": lat, "lon": lon, "yer": "ELLE GİRİLDİ",
        "cozum_niteligi": "elle", "kaynak_kimligi": "elle",
    }


def main(cevrimdisi: bool = False, elle: dict | None = None) -> dict:
    if elle is not None:
        olay, kaynak = elle_olay(**elle), "elle"
    else:
        olaylar = None if cevrimdisi else son_depremler()
        olay = en_ilgili_olay(olaylar) if olaylar else None
        olay, kaynak = (olay, "kandilli") if olay else (mock_olay(), "mock")
    veri = deprem_dosyasi(olay, kaynak)
    dogrula("deprem.json", veri)
    print(f"[kandilli] deprem.json -> {yaz_json('deprem.json', veri)}")
    print(f"[kandilli] {olay['zaman']} M{olay['buyukluk']} {olay['yer']} · kaynak: {kaynak} · {veri['aciklama']}")
    return veri


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="AYAZ: Kandilli deprem verisi ve afet ilanı önerisi (#48)")
    p.add_argument("--cevrimdisi", action="store_true", help="Kandilli'ye gitme, data/mock/deprem.json kullan")
    p.add_argument("--elle", action="store_true", help="olayı elle gir (--buyukluk --lat --lon)")
    p.add_argument("--buyukluk", type=float)
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--derinlik", type=float, default=10.0)
    a = p.parse_args()
    if a.elle and None in (a.buyukluk, a.lat, a.lon):
        p.error("--elle için --buyukluk, --lat ve --lon gerekli")
    main(cevrimdisi=a.cevrimdisi,
         elle={"buyukluk": a.buyukluk, "lat": a.lat, "lon": a.lon, "derinlik_km": a.derinlik} if a.elle else None)

"""Zemin katmanı: mahalle başına zemin duyarlılığı ağırlığı ve hasar olasılığı.

Kaynak: Özşahin ve Eroğlu (2019) en duyarlı mahalleleri belirledi (config.YUKSEK_DUYARLI_MAHALLELER).
Listede olmayanlar varsayılan olarak "orta" kabul edilir.

DÜRÜSTLÜK (CLAUDE.md 5.2.4): Bu bir "zemin duyarlılığı ağırlığı"dır, bina hasar tahmini değildir.
"""
from __future__ import annotations

import config


def normalize_ad(ad: str) -> str:
    """Mahalle adını karşılaştırma için sadeleştirir: "Kızılay Mahallesi" -> "kızılay".

    Türkçe büyük/küçük harf: İ->i, I->ı (str.lower() İ'yi "i̇" yapar, eşleşme bozulur).
    """
    ad = ad.replace("İ", "i").replace("I", "ı").lower().strip()
    for ek in (" mahallesi", " mah.", " mah"):
        if ad.endswith(ek):
            ad = ad[: -len(ek)].strip()
    return ad


_YUKSEK = {normalize_ad(m) for m in config.YUKSEK_DUYARLI_MAHALLELER}


def duyarlilik(mahalle: str) -> str:
    """"yuksek" | "orta" (literatürde ayrıca "dusuk" sınıflandırılmış mahalle yok)."""
    return "yuksek" if normalize_ad(mahalle) in _YUKSEK else "orta"


def zemin_bilgisi(mahalle: str) -> dict:
    d = duyarlilik(mahalle)
    agirlik = config.ZEMIN_AGIRLIGI[d]
    return {
        "zemin_duyarliligi": d,
        "zemin_agirligi": agirlik,
        "hasar_olasiligi": round(config.TABAN_HASAR_OLASILIGI * agirlik, 3),
    }


def merkezlere_zemin_ekle(merkezler: list[dict]) -> None:
    """Merkezin bulunduğu mahallenin zemin duyarlılığını merkeze yazar (issue #38).

    Merkezin mahallesini bağımlılık grafı bulur (merkez["mahalle"]); bulunamazsa ya da listede yoksa
    zemin katmanının genel kuralı geçerli: "orta". bina_kontrolu_gerekli = duyarlılık yüksek.
    DÜRÜSTLÜK (5.2.4): bu bir bina dayanıklılığı bilgisi değildir; sadece bölgenin zemin duyarlılığıdır.
    """
    for m in merkezler:
        d = duyarlilik(m.get("mahalle") or "")
        m["zemin_duyarliligi"] = d
        m["bina_kontrolu_gerekli"] = d == "yuksek"

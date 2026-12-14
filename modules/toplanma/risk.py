"""Mahalle soğuk riski: rüzgâr soğuğu + yaşlı oranı + zemin kaynaklı hasar olasılığı -> kademe.

DÜRÜSTLÜK (CLAUDE.md 5.2.1): Hayatta kalma süresi (dakika) üretilmez, sadece kademe.
"""
from __future__ import annotations

import config
from modules.toplanma import sabitler

# Formülün geçerlilik sınırları (Kanada/ABD 2001 rüzgâr soğuğu indeksi)
RS_MAKS_SICAKLIK_C = 10.0
RS_MIN_RUZGAR_KMH = 4.8


def ruzgar_sogugu_c(sicaklik_c: float, ruzgar_kmh: float) -> float:
    """Rüzgâr soğuğu indeksi (Kanada/ABD 2001 ortak formülü, °C ve km/sa).

    Formül yalnızca T <= 10 °C ve V > 4.8 km/sa için tanımlı; dışında hava sıcaklığı döner.
    """
    if sicaklik_c > RS_MAKS_SICAKLIK_C or ruzgar_kmh <= RS_MIN_RUZGAR_KMH:
        return float(sicaklik_c)
    v = ruzgar_kmh**0.16
    return 13.12 + 0.6215 * sicaklik_c - 11.37 * v + 0.3965 * sicaklik_c * v


def yasli_orani(mahalle: str) -> float:
    return sabitler.YASLI_ORANI.get(mahalle, sabitler.VARSAYILAN_YASLI_ORANI)


def yasli_bileseni_dahil() -> bool:
    """Issue #14: mahalle bazında yaş verisi yoksa herkese aynı Türkiye ortalaması düşer ve bileşen
    mahalleleri ayırmaz, sadece gürültü ekler. O durumda puandan çıkarılır."""
    return bool(sabitler.YASLI_ORANI)


def _sinirla(x: float) -> float:
    return max(0.0, min(1.0, x))


def risk_puani(ruzgar_sogugu: float, yasli: float, hasar_olasiligi: float, taban_hasar: float,
               yasli_dahil: bool = True, gaz_var: bool = True) -> float:
    """0–1 arası ağırlıklı puan. Her bileşen kendi tavanına göre 0–1'e normalize edilir.

    yasli_dahil=False ise yaşlı bileşeninin ağırlığı sıfırlanır, kalanlar toplamı 1 olacak şekilde ölçeklenir.
    gaz_var=False ise (bağımlılık grafı, #27) binalarda ısınma yoktur: puana config.GAZ_KESIK_RISK_EK eklenir.
    """
    w = dict(sabitler.RISK_AGIRLIK)
    if not yasli_dahil:
        w["yasli"] = 0.0
    toplam = sum(w.values())
    soguk = _sinirla(ruzgar_sogugu / sabitler.SOGUK_TAVAN_C)  # ikisi de negatif -> pozitif oran
    yasli_n = _sinirla(yasli / sabitler.YASLI_TAVAN)
    hasar_n = _sinirla(hasar_olasiligi / taban_hasar) if taban_hasar else 0.0
    puan = (w["soguk"] * soguk + w["yasli"] * yasli_n + w["hasar"] * hasar_n) / toplam
    if not gaz_var:
        puan += config.GAZ_KESIK_RISK_EK
    return _sinirla(puan)


def kademe(puan: float) -> str:
    if puan >= sabitler.KRITIK_ESIK:
        return "Kritik"
    if puan >= sabitler.YUKSEK_ESIK:
        return "Yüksek"
    return "Orta"

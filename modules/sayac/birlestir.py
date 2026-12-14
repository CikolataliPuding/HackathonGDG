"""Sayaç tahmini ile apartman kamera sayımının olasılıksal birleştirmesi (CLAUDE.md 7.2.1, #62).

Önsel   : sayaç modelinin bina için ürettiği simülasyon örnekleri N₁…N₂₀₀₀ (olası kişi sayıları).
Gözlem  : kamera sayımı C, hatası σ:  σ² = σ₀² + k × gecis_sifirlamadan_beri
          (σ₀ = config.KAMERA_HATA_SIGMA0, k = config.KAMERA_BIRIKME_K; ikisi de VARSAYIM).
          Ölçülmüş duyarlılık varsa kaçırma eğilimi düzeltilir: C / duyarlılık.
Ağırlık : wᵢ ∝ exp(−(Nᵢ − C)² / 2σ²). Ağırlıklı %10–%90 yüzdelikleri -> birlesik_min / birlesik_max.
Uyuşmazlık: etkin ağırlık oranı (Σw)² / (n·Σw²) config.KAYNAK_TUTARSIZ_ESIGI'nin altındaysa iki kaynak
          uyuşmuyor demektir; birleştirme yapılmaz, birleşik aralık iki aralığın BİRLEŞİMİ olur.

Birleşik aralık sadece bilgi verir: hiçbir bina sadece kameraya dayanarak aramadan çıkarılmaz.
4 daireden küçük binada kamera sayısı ayrı yazılmaz (5.1.8).
"""
from __future__ import annotations

import math

import numpy as np

import config

Z_80 = 1.2816   # standart normalin %90 yüzdeliği: kamera aralığı ±1,28σ (%80)


def _agirlikli_yuzdelik(x: np.ndarray, w: np.ndarray, q: float) -> float:
    sira = np.argsort(x)
    x, w = x[sira], w[sira]
    birikimli = np.cumsum(w) / w.sum()
    return float(x[min(np.searchsorted(birikimli, q), len(x) - 1)])


def kamera_sigma(kayit: dict) -> float:
    gecis = max(0, int(kayit.get("gecis_sifirlamadan_beri") or 0))
    return math.sqrt(config.KAMERA_HATA_SIGMA0 ** 2 + config.KAMERA_BIRIKME_K * gecis)


def kamera_tahmini(kayit: dict) -> float:
    """Sayım, ölçülmüş duyarlılıkla (kaçırılan geçişler) düzeltilir; ölçüm yoksa olduğu gibi."""
    c = float(kayit["iceride"])
    duy = (kayit.get("hata") or {}).get("duyarlilik")
    return c / duy if duy and 0 < duy <= 1 else c


def birlestir(ornekler: np.ndarray | None, kisi_min: int, kisi_max: int, daire_sayisi: int,
              kamera: dict | None) -> dict:
    """Bir binanın birleşik alanlarını döner (binalar.json 4.1'e eklenecek)."""
    if kamera is None or ornekler is None or len(ornekler) == 0:
        return {"kaynak_uyumu": "kamera_yok"}

    n = np.asarray(ornekler, dtype=float)
    c, s = kamera_tahmini(kamera), kamera_sigma(kamera)
    w = np.exp(-((n - c) ** 2) / (2 * s * s))
    toplam = w.sum()
    etkin_oran = float(toplam ** 2 / (len(n) * (w ** 2).sum())) if toplam > 0 else 0.0

    alt_q = (1 - config.GUVEN_DUZEYI) / 2
    if etkin_oran < config.KAYNAK_TUTARSIZ_ESIGI:
        uyum = "tutarsiz"
        b_min = min(kisi_min, math.floor(c - Z_80 * s))
        b_max = max(kisi_max, math.ceil(c + Z_80 * s))
    else:
        uyum = "uyumlu"
        b_min = math.floor(_agirlikli_yuzdelik(n, w, alt_q))
        b_max = math.ceil(_agirlikli_yuzdelik(n, w, 1 - alt_q))

    sonuc = {"birlesik_min": max(0, int(b_min)), "birlesik_max": max(0, int(b_max)), "kaynak_uyumu": uyum}
    if sonuc["birlesik_min"] > sonuc["birlesik_max"]:
        sonuc["birlesik_min"] = sonuc["birlesik_max"]
    if kamera.get("guncelleme"):
        sonuc["kamera_guncelleme"] = kamera["guncelleme"]
    if daire_sayisi >= config.KUCUK_BINA_DAIRE_ESIGI:   # küçük binada sayı ayrı gösterilmez (5.1.8)
        sonuc["kamera_iceride"] = int(kamera["iceride"])
    return sonuc


def binalara_uygula(binalar: list[dict], ornekler: dict, kameralar: dict[str, dict]) -> dict:
    """Her tahminli binaya birleşik alanları ekler (yerinde). Döner: uyum sayıları."""
    sayim = {"uyumlu": 0, "tutarsiz": 0, "kamera_yok": 0}
    for b in binalar:
        ek = birlestir(ornekler.get(b["bina_id"]), b["kisi_min"], b["kisi_max"], b["daire_sayisi"],
                       kameralar.get(b["bina_id"]))
        b.update(ek)
        sayim[ek["kaynak_uyumu"]] += 1
    return sayim

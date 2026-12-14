"""Sayaç simülatörü (CLAUDE.md 7.5, adım 2).

Donanım olmadığı için depremden önceki saatlerin akıllı sayaç okumalarını tohumlu rastgele üretir.
Üretici, Rol 2'nin etiketli sentetik veri üreticisidir (modules/sayac/veri.py): aynı biçim, farklı
tohum. Böylece model simüle veriyi gerçek sayaç verisi gibi okur.

Çıktılar SADECE data/raw/sim/ altında kalır (repoya ve data/shared'a girmez):
- sayac/binalar.csv, haneler.csv, tuketim.csv : modelin okuyacağı tüketim (daire düzeyi, kilitli)
- gercek_kisi.json : bina başına deprem anındaki "gerçek" kişi sayısı. Sadece kamera simülatörü ve
  test raporu okur; arayüze ve paylaşılan dosyalara gitmez (5.1.3, 5.2.7).
"""
from __future__ import annotations

import argparse
from datetime import datetime

import config
from modules.ortak.io import RAW_DIR, yaz_json

SIM_DIR = RAW_DIR / "sim"
SAYAC_DIR = SIM_DIR / "sayac"


def gercek_kisi(t: dict) -> list[dict]:
    """Deprem anında (son saat) dolu hanelerin kişi toplamı, bina başına."""
    tuk, haneler = t["tuketim"], t["haneler"]
    son = tuk[tuk["zaman"] == tuk["zaman"].max()][["hane_id", "dolu"]]
    h = haneler.merge(son, on="hane_id", how="left").fillna({"dolu": 0})
    h["kisi"] = h["hane_buyuklugu"] * h["dolu"].astype(int)
    toplam = h.groupby("bina_id").agg(kisi=("kisi", "sum"), aktif_hane=("dolu", "sum"),
                                      daire_sayisi=("hane_id", "count"))
    return [{"bina_id": b, "kisi": int(r.kisi), "aktif_hane": int(r.aktif_hane),
             "daire_sayisi": int(r.daire_sayisi)} for b, r in toplam.iterrows()]


def calistir(tohum: int = config.SIM_TOHUM) -> dict:
    from modules.sayac import veri   # pandas/sklearn yükü sadece burada

    print(f"[sim-sayac] tohum={tohum}: {veri.GUN_SAYISI} günlük sayaç okuması üretiliyor...")
    t = veri.uret(tohum)
    SAYAC_DIR.mkdir(parents=True, exist_ok=True)
    for ad, df in t.items():
        df.to_csv(SAYAC_DIR / f"{ad}.csv", index=False)
    binalar = gercek_kisi(t)
    yaz_json("gercek_kisi.json", {
        "meta": {"uretici": "rol4", "zaman": datetime.now().isoformat(timespec="seconds"),
                 "sentetik": True, "kaynak": "simulasyon", "tohum": tohum,
                 "deprem_zamani": config.DEPREM_ZAMANI,
                 "not": "Simülasyonun 'gerçek' değeri; paylaşılmaz, sadece kamera simülatörü ve test raporu okur."},
        "binalar": binalar}, klasor=SIM_DIR)
    print(f"[sim-sayac] {len(binalar)} bina, {len(t['haneler'])} hane -> {SIM_DIR}")
    return {"bina": len(binalar), "hane": len(t["haneler"]), "kisi": sum(b["kisi"] for b in binalar)}


def main() -> None:
    p = argparse.ArgumentParser(description="Sayaç simülatörü (Rol 4)")
    p.add_argument("--tohum", type=int, default=config.SIM_TOHUM)
    calistir(p.parse_args().tohum)


if __name__ == "__main__":
    main()

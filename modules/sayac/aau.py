"""Rol 2 — İkinci gerçek etiketli sınama: Aalborg Üniversitesi (AAU) konut veri seti.

Kaynak: Schaffer M., Jensen R.L., Larsen T.S., Marszal-Pomianowska A., Rohde L., Rubak E., Vera-Valdés J.E.
(2025) "Residential Household Dataset: Occupancy, Water, and Electricity Data", Zenodo,
DOI 10.5281/zenodo.15180141, lisans CC BY 4.0; rapor DOI 10.54337/aau780546283.

İçerik (final_data/hourly_data.csv, 0,4 MB): Danimarka'da 8 evde saatlik su ve (7 evde) saatlik elektrik
tüketimi, günlükle toplanmış saatlik doluluk (`occupied`). Modelimizle aynı çözünürlük (saatlik kWh).

Sınırlar (CLAUDE.md 5.2):
- Ev başına sadece 7–31 gün; model bir gece için 8 günlük geçmiş ister, kısa kayıtlar elenir.
- Dönem çoğunlukla bahar–yaz (2023–2024); kış senaryomuzun dışında. ECO (kış) asıl gerçek sınamadır.

    python -m modules.sayac.aau --indir     # 0,4 MB, data/raw/aau/ (repoya girmez)
    python -m modules.sayac.aau             # sınama
"""
from __future__ import annotations

import argparse
import io
import json
import urllib.request
import zipfile

import pandas as pd

from modules.ortak.io import RAW_DIR
from modules.sayac.eco import gercek_veride_sina

AAU_DIR = RAW_DIR / "aau"
ZIP_URL = "https://zenodo.org/api/records/15180141/files/final_data.zip/content"
ZIP_ADI = "final_data.zip"
SAAT_DILIMI = "Europe/Copenhagen"


def indir() -> None:
    AAU_DIR.mkdir(parents=True, exist_ok=True)
    hedef = AAU_DIR / ZIP_ADI
    if not hedef.exists():
        istek = urllib.request.Request(ZIP_URL, headers={"User-Agent": "Mozilla/5.0"})
        hedef.write_bytes(urllib.request.urlopen(istek, timeout=120).read())


def saatlik_veri() -> pd.DataFrame:
    z = zipfile.ZipFile(AAU_DIR / ZIP_ADI)
    h = pd.read_csv(io.BytesIO(z.read("final_data/hourly_data.csv")))
    # Zaman UTC; gece 03:00 yerel saatle anlamlı olduğu için Danimarka saatine çevrilir
    h["zaman"] = pd.to_datetime(h["date_time"], utc=True).dt.tz_convert(SAAT_DILIMI).dt.tz_localize(None)
    h = h.rename(columns={"electrcity_use_kwh": "kwh"})          # kaynak dosyadaki yazım hatası
    return h[h["kwh"].notna()]


def dogrula() -> dict:
    h = saatlik_veri()
    seriler, etiketler = {}, {}
    for bina, g in h.groupby("building"):
        g = g.drop_duplicates("zaman").set_index("zaman").sort_index()   # yaz saati geçişindeki çift saat
        seriler[bina] = g["kwh"]
        gece = g[g.index.hour == 3]["occupied"].astype(bool).astype(int)
        etiketler[bina] = gece
    return gercek_veride_sina(seriler, etiketler,
                              "AAU (Aalborg Üniversitesi), Danimarka 2023-24, saatlik günlük-temelli doluluk",
                              "sayac_aau_dogrulama.json")


def main() -> None:
    a = argparse.ArgumentParser(description="AAU ile gerçek etiketli sınama")
    a.add_argument("--indir", action="store_true")
    if a.parse_args().indir:
        indir()
    print(json.dumps(dogrula(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Rol 2 — Gerçek Londra kış tüketim eğrileri (LCL), demo binaları için.

Kaynak: "SmartMeter Energy Consumption Data in London Households" (Low Carbon London, UK Power
Networks), London Datastore, lisans CC BY 4.0. 5.567 hane, Kasım 2011–Şubat 2014, yarım saatlik.

Ne için kullanılır, ne için kullanılmaz (CLAUDE.md 5.2 dürüstlük):
- Veri setinde doluluk ("evde kimse var mı") etiketi YOK. Bu yüzden model yine etiketli sentetik
  veriyle eğitilir ve doğruluk (F1) sentetik veride ölçülür.
- LCL sadece tahmin tarafında kullanılır: demodaki dairelerin tüketimi gerçek Londra kış
  gecelerinden (Aralık–Şubat) alınmış 28 günlük pencerelerdir. Kurala dayalı yaklaşık etiketle F1
  hesaplanmaz; model o kuralı geri bulacağı için sayı anlamsız olur.
- Bina konumları, daire sayıları, verisiz binalar ve son okuma zamanları sentetik senaryodan gelir.
- Londra evleri sentetik evlerden farklı ölçekte tüketir; her pencere günlük tüketimi sentetik
  medyanına eşitlenecek şekilde ölçeklenir (desen korunur, seviye eşitlenir).

İndirme: tam arşiv 796 MB; HTTP aralık istekleriyle içinden sadece birkaç CSV çekilir (~5 MB).
    python -m modules.sayac.lcl --indir [--dosya 5]
Dosyalar data/raw/lcl/ altına iner (repoya girmez).
"""
from __future__ import annotations

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from modules.ortak.io import CACHE_DIR, RAW_DIR
from modules.sayac import veri

ZIP_URL = ("https://data.london.gov.uk/download/vqm0d/04feba67-f1a3-4563-98d0-f3071e3d56d1/"
           "Partitioned%20LCL%20Data.zip")
ZIP_ICI_AD = "Small LCL Data/LCL-June2015v2_{}.csv"
LCL_DIR = RAW_DIR / "lcl"
ONBELLEK = CACHE_DIR / "lcl_saatlik.csv.gz"   # düz veri; pickle kullanılmaz
VARSAYILAN_DOSYA = 5            # her dosya ~30 hane
KIS_AYLARI = (12, 1, 2)
DOLDURMA_LIMITI_SAAT = 2        # kısa boşluklar doğrusal doldurulur; uzun boşluklu pencere kullanılmaz
TOHUM = 42
_BASLIK = {"User-Agent": "Mozilla/5.0"}
ETIKET = "lcl_tuketim+sentetik_etiket"


class _UzakDosya(io.RawIOBase):
    """Uzak dosyayı HTTP aralık istekleriyle okur (zip'in tamamını indirmeden)."""

    def __init__(self, url: str):
        self.url, self.konum = url, 0
        bas = urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=_BASLIK), timeout=60)
        self.boyut = int(bas.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.konum

    def seek(self, ofset, nereden=0):
        self.konum = {0: ofset, 1: self.konum + ofset, 2: self.boyut + ofset}[nereden]
        return self.konum

    def readinto(self, b):
        if self.konum >= self.boyut or len(b) == 0:
            return 0
        son = min(self.konum + len(b), self.boyut) - 1
        istek = urllib.request.Request(self.url, headers={**_BASLIK, "Range": f"bytes={self.konum}-{son}"})
        veri_ = urllib.request.urlopen(istek, timeout=120).read()
        b[: len(veri_)] = veri_
        self.konum += len(veri_)
        return len(veri_)


def indir(dosya_sayisi: int = VARSAYILAN_DOSYA) -> list[Path]:
    """Eksik CSV parçalarını data/raw/lcl/'e indirir, mevcutları atlar."""
    LCL_DIR.mkdir(parents=True, exist_ok=True)
    hedefler = [LCL_DIR / Path(ZIP_ICI_AD.format(i)).name for i in range(dosya_sayisi)]
    eksik = [(i, h) for i, h in enumerate(hedefler) if not h.exists()]
    if eksik:
        z = zipfile.ZipFile(io.BufferedReader(_UzakDosya(ZIP_URL), buffer_size=1 << 20))
        for i, hedef in eksik:
            print(f"[lcl] indiriliyor: {ZIP_ICI_AD.format(i)}")
            gecici = hedef.with_suffix(".tmp")
            with z.open(ZIP_ICI_AD.format(i)) as kaynak, open(gecici, "wb") as cikti:
                while parca := kaynak.read(1 << 20):
                    cikti.write(parca)
            gecici.replace(hedef)
    return hedefler


def mevcut_mu() -> bool:
    return LCL_DIR.exists() and any(LCL_DIR.glob("LCL-*.csv"))


def _saatlik_seriler() -> dict[str, pd.Series]:
    """Hane başına saatlik kWh (yarım saatlik iki okumanın toplamı). Önbelleğe alınır."""
    dosyalar = sorted(LCL_DIR.glob("LCL-*.csv"))
    iz = ";".join(f"{d.name}:{d.stat().st_size}" for d in dosyalar)
    iz_dosyasi = ONBELLEK.with_suffix(".iz")
    if ONBELLEK.exists() and iz_dosyasi.exists() and iz_dosyasi.read_text(encoding="utf-8") == iz:
        df = pd.read_csv(ONBELLEK, parse_dates=["zaman"])
        return {h: g.set_index("zaman")["kwh"].asfreq("1h") for h, g in df.groupby("hane")}
    parcalar = []
    for d in dosyalar:
        df = pd.read_csv(d)
        df.columns = ["hane", "tarife", "zaman", "kwh"]
        df["kwh"] = pd.to_numeric(df["kwh"].astype(str).str.strip(), errors="coerce")   # "Null" -> NaN
        df["zaman"] = pd.to_datetime(df["zaman"].str[:19])
        parcalar.append(df[df["zaman"].dt.month.isin(KIS_AYLARI + (11, 3))][["hane", "zaman", "kwh"]])
    df = pd.concat(parcalar, ignore_index=True)
    seriler = {}
    for hane, g in df.groupby("hane"):
        s = g.set_index("zaman")["kwh"].sort_index()
        s = s[~s.index.duplicated()]
        seriler[hane] = s.resample("1h").sum(min_count=2)   # iki yarım saat de yoksa NaN
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pd.concat([s.rename("kwh").rename_axis("zaman").reset_index().assign(hane=h) for h, s in seriler.items()]
              ).to_csv(ONBELLEK, index=False)
    iz_dosyasi.write_text(iz, encoding="utf-8")
    return seriler


def _pencereler(seriler: dict[str, pd.Series], uzunluk: int) -> list[tuple[str, np.ndarray]]:
    """Aralık–Şubat'ta 03:00'te biten, boşluksuz (kısa boşluklar doldurulmuş) pencereler."""
    adaylar = []
    for hane, s in seriler.items():
        s = s.interpolate(limit=DOLDURMA_LIMITI_SAAT, limit_area="inside")
        degerler = s.to_numpy()
        for bitis in s.index[(s.index.hour == 3) & s.index.month.isin(KIS_AYLARI)]:
            j = s.index.get_loc(bitis)
            if j + 1 < uzunluk:
                continue
            p = degerler[j + 1 - uzunluk: j + 1]
            # süreklilik: pencere tam olarak `uzunluk` saat kapsamalı ve boşluksuz olmalı
            if (s.index[j] - s.index[j + 1 - uzunluk]) == pd.Timedelta(hours=uzunluk - 1) and not np.isnan(p).any():
                adaylar.append((hane, p))
    return adaylar


def tahmin_tablolari(t_sentetik: dict[str, pd.DataFrame], tohum: int = TOHUM) -> dict:
    """Sentetik senaryonun binaları + LCL'den gerçek tüketim. `dolu` etiketi yoktur (NaN)."""
    zamanlar = veri._zamanlar()
    adaylar = _pencereler(_saatlik_seriler(), len(zamanlar))
    if not adaylar:
        raise RuntimeError("LCL'de uygun kış penceresi bulunamadı")
    rng = np.random.default_rng(tohum)

    tk_s = t_sentetik["tuketim"]
    eksik_maske = tk_s.pivot(index="hane_id", columns="zaman", values="tuketim_kwh").isna()
    sentetik_gunluk = float(tk_s.groupby("hane_id")["tuketim_kwh"].mean().median() * 24)

    haneler = t_sentetik["haneler"][["hane_id", "bina_id"]].copy()
    secim = rng.choice(len(adaylar), size=len(haneler), replace=len(adaylar) < len(haneler))
    kaynak_hane, satirlar = [], []
    for hane_id, k in zip(haneler["hane_id"], secim, strict=True):
        lcl_hane, p = adaylar[k]
        gunluk = p[: len(p) // 24 * 24].reshape(-1, 24).sum(axis=1)
        olcek = sentetik_gunluk / max(float(np.median(gunluk)), 1e-6)
        kwh = np.round(p * olcek, 3)
        kwh[eksik_maske.loc[hane_id].to_numpy()] = np.nan   # verisiz / arızalı binalar aynı kalsın
        kaynak_hane.append(lcl_hane)
        satirlar.append(pd.DataFrame({"hane_id": hane_id, "zaman": zamanlar, "tuketim_kwh": kwh, "dolu": np.nan}))
    haneler["lcl_kaynak"] = kaynak_hane
    return {"kaynak": "lcl", "binalar": t_sentetik["binalar"], "haneler": haneler,
            "tuketim": pd.concat(satirlar, ignore_index=True),
            "ozet": {"lcl_hane": len({h for h, _ in adaylar}), "pencere": len(adaylar),
                     "kullanilan_lcl_hane": len(set(kaynak_hane))}}


def main() -> None:
    p = argparse.ArgumentParser(description="LCL gerçek tüketim eğrileri")
    p.add_argument("--indir", action="store_true")
    p.add_argument("--dosya", type=int, default=VARSAYILAN_DOSYA)
    a = p.parse_args()
    if a.indir:
        indir(a.dosya)
    t = tahmin_tablolari(veri.yukle())
    print(f"[lcl] {t['ozet']}")


if __name__ == "__main__":
    main()

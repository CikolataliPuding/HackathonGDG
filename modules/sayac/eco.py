"""Rol 2 — Gerçek etiketli veriyle doğrulama: ECO (Electricity Consumption & Occupancy).

Kaynak: Kleiminger W., Beckel C., Santini S., ETH Zürich, DOI 10.5905/ethz-1007-35, lisans CC BY 4.0.
Atıf: Kleiminger, Beckel, Santini (2015) "Household Occupancy Monitoring Using Electricity Meters",
UbiComp 2015 ve Beckel ve ark. (2014) "The ECO Data Set and the Performance of Non-Intrusive Load
Monitoring Algorithms", BuildSys 2014.

Ne yapar: Sadece sentetik veriyle eğitilmiş modeli, hiç görmediği 5 gerçek İsviçre hanesinin kış
gecelerinde (Kasım 2012–Ocak 2013) gerçek doluluk etiketiyle sınar. Etiket elle (tablet) ve bazı
evlerde hareket sensörüyle toplanmıştır; uyku ayrıca işaretlenmemiştir.

İndirme: arşiv ETH kütüphanesinde, lisans ekranı tarayıcıda kabul edildikten sonra oluşan oturum
anahtarıyla (dps_dvs) indirilir. Saniyelik sayaç verisi indirilir indirilmez saatlik kWh'ye çevrilir;
ham saniyelik veri diske yazılmaz. Çıktılar data/raw/eco/ altında (repoya girmez).
    python -m modules.sayac.eco --indir --oturum "<dps_dvs>"
    python -m modules.sayac.eco                       # doğrulama
"""
from __future__ import annotations

import argparse
import io
import json
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score

from modules.ortak.io import CACHE_DIR, RAW_DIR
from modules.sayac import model, veri
from modules.sayac.lcl import _UzakDosya

ECO_DIR = RAW_DIR / "eco"
ADRES = "https://app.data-archive.ethz.ch/delivery/StreamGate?is_mobile=false&is_rtl=false&dps_dvs={}&dps_pid={}"
DOLULUK_PID = {"01": "FL594968", "02": "FL594974", "03": "FL594980", "04": "FL594986", "05": "FL594992"}
SAYAC_PID = {"01": "FL594971", "02": "FL594977", "03": "FL594983", "04": "FL594989", "05": "FL594995"}
GECMIS_GUN = 15                 # etiketli ilk geceden önce indirilecek gün (taban yük + özellik penceresi)
GECE_SAATI = 3


def _oturum_dogrula(oturum: str) -> str:
    """ETH arşivinin oturum anahtarı (dps_dvs) "sayı~sayı" biçimindedir. Başka hiçbir şey URL'ye girmez.

    Sabit adres + doğrulanmış ve sayılardan yeniden kurulmuş anahtar: istek başka bir adrese
    yönlendirilemez (SSRF koruması).
    """
    eslesme = re.fullmatch(r"(\d{1,20})~(\d{1,6})", (oturum or "").strip())
    if not eslesme:
        raise ValueError("Geçersiz oturum anahtarı: ETH arşivi URL'sindeki dps_dvs değeri (ör. 1797254225545~332)")
    return f"{int(eslesme.group(1))}~{int(eslesme.group(2))}"


def _etiketler(hane: str) -> pd.Series:
    """Kış dönemi, gece başına 03:00'teki doluluk (0/1). İndeks: o gecenin tarihi 03:00."""
    zf = zipfile.ZipFile(ECO_DIR / f"{hane}_occupancy_csv.zip")
    df = pd.read_csv(io.BytesIO(zf.read(f"{hane}_winter.csv")), index_col=0)
    gunler = pd.to_datetime(df.index, format="%d-%b-%Y")
    return pd.Series(df.iloc[:, GECE_SAATI * 3600].to_numpy(), index=gunler + pd.Timedelta(hours=GECE_SAATI))


def _gun_saatlik(ham: bytes) -> np.ndarray:
    """1 Hz günlük dosya -> 24 saatlik kWh.

    ECO belgesi (01_doc.txt): sütun 0 = powerallphases (tüm fazların gerçek gücü, W), eksik = -1.
    """
    df = pd.read_csv(io.BytesIO(ham), header=None, usecols=[0])
    w = df[0].to_numpy(float, copy=True)   # pandas 3: salt-okunur dönebilir
    w[w < 0] = np.nan
    if len(w) != 86400:
        return np.full(24, np.nan)
    saat = w.reshape(24, 3600)
    gecerli = np.isfinite(saat).mean(axis=1) >= 0.5          # saatin yarısı yoksa saat eksik
    toplam, adet = np.nansum(saat, axis=1), np.isfinite(saat).sum(axis=1)
    return np.where(gecerli, toplam / np.maximum(adet, 1) / 1000.0, np.nan)   # ort. W -> kWh/saat


def _hane_indir(hane: str, oturum: str) -> str:
    hedef = ECO_DIR / f"{hane}_saatlik.csv"
    if hedef.exists():
        return f"{hane}: önbellekte"
    etiket = _etiketler(hane)
    bas = (etiket.index.min() - pd.Timedelta(days=GECMIS_GUN)).date()
    son = etiket.index.max().date()
    z = zipfile.ZipFile(io.BufferedReader(_UzakDosya(ADRES.format(oturum, SAYAC_PID[hane])), buffer_size=1 << 20))
    adlar = {i.filename.rsplit("/", 1)[-1][:10]: i.filename for i in z.infolist() if i.filename.endswith(".csv")}
    satirlar, g = [], bas
    while g <= son:
        ad = adlar.get(g.isoformat())
        degerler = _gun_saatlik(z.read(ad)) if ad else np.full(24, np.nan)
        satirlar += [(pd.Timestamp(g) + pd.Timedelta(hours=s), v) for s, v in enumerate(degerler)]
        g += timedelta(days=1)
    pd.DataFrame(satirlar, columns=["zaman", "kwh"]).to_csv(hedef, index=False)
    return f"{hane}: {bas}..{son} indirildi"


def indir(oturum: str) -> None:
    oturum = _oturum_dogrula(oturum)
    ECO_DIR.mkdir(parents=True, exist_ok=True)
    import urllib.request
    for hane, pid in DOLULUK_PID.items():
        hedef = ECO_DIR / f"{hane}_occupancy_csv.zip"
        if not hedef.exists():
            istek = urllib.request.Request(ADRES.format(oturum, pid), headers={"User-Agent": "Mozilla/5.0"})
            hedef.write_bytes(urllib.request.urlopen(istek, timeout=120).read())
    with ThreadPoolExecutor(max_workers=len(SAYAC_PID)) as havuz:
        for mesaj in havuz.map(lambda h: _hane_indir(h, oturum), SAYAC_PID):
            print(f"[eco] {mesaj}")


def egitilmis_model():
    """Varsayılan sentetik veride eğitilmiş seçili model ve sentetik günlük tüketim medyanı."""
    t = veri.yukle()
    K, L, _, zamanlar = model._matrisler(t)
    ek = model._egitim_kumesi(K, L, model._hedef_indeksler(zamanlar)[:-1])
    secilen = model.egit_ve_tahmin_et(t)["metrikler"]["model"]
    mdl = model._yeni_model(secilen).fit(ek[model.OZELLIKLER], ek["y"])
    return mdl, secilen, float(t["tuketim"].groupby("hane_id")["tuketim_kwh"].mean().median() * 24)


def gercek_veride_sina(seriler: dict[str, pd.Series], etiketler: dict[str, pd.Series], kaynak: str,
                       dosya: str) -> dict:
    """Sentetikte eğitilen modeli gerçek, etiketli saatlik tüketimde sınar (ECO, AAU ...).

    seriler   : hane -> saatlik kWh (DatetimeIndex, saatlik)
    etiketler : hane -> 03:00 anlarında 0/1 doluluk (indeks: o gecenin 03:00'ü)
    Ölçek eşitleme sadece tüketimle yapılır (etiket kullanılmaz).
    """
    mdl, secilen, sentetik_gunluk = egitilmis_model()
    y, p, t03, hane_kodu = [], [], [], []
    for hane, s in seriler.items():
        s = s.asfreq("1h").interpolate(limit=2, limit_area="inside")
        gunluk = s.resample("1D").sum(min_count=20).median()
        kwh = (s * (sentetik_gunluk / gunluk)).to_numpy()[None, :]
        for gece, etiket in etiketler[hane].items():
            if gece not in s.index:
                continue
            i = s.index.get_loc(gece)
            if i < model.OZELLIK_PENCERE_SAAT or np.isnan(kwh[0, i]):
                continue
            X, eksik = model.ozellikler(kwh, i)
            if eksik[0]:
                continue
            y.append(int(etiket))
            p.append(float(mdl.predict_proba(X)[0, 1]))
            t03.append(float(kwh[0, i]))
            hane_kodu.append(hane)
    y, p, t03 = np.array(y), np.array(p), np.array(t03)
    tahmin = (p >= 0.5).astype(int)
    iki_sinif = 0 < y.sum() < len(y)
    sonuc = {
        "kaynak": kaynak, "egitim": "sadece sentetik veri (bu veri hiç görülmedi)", "model": secilen,
        "gece": int(len(y)), "bos_gece": int((y == 0).sum()), "hane": sorted(set(hane_kodu)),
        "dogruluk": round(accuracy_score(y, tahmin), 3) if len(y) else None,
        "f1_dolu": round(f1_score(y, tahmin), 3) if len(y) else None,
        "f1_makro": round(f1_score(y, tahmin, average="macro"), 3) if len(y) else None,
        "auc_model": round(roc_auc_score(y, p), 3) if iki_sinif else None,
        "auc_sadece_0300": round(roc_auc_score(y, t03), 3) if iki_sinif else None,
        "hep_dolu_deseydik_dogruluk": round(float(y.mean()), 3) if len(y) else None,
        "esik": model.esik_raporu(y, p) if len(y) else None,          # #39: config.DOLU_ESIGI'nde
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / dosya).write_text(json.dumps(sonuc, ensure_ascii=False, indent=2), encoding="utf-8")
    return sonuc


def dogrula() -> dict:
    """Sentetikte eğitilmiş modeli ECO kış gecelerinde gerçek etiketle sınar."""
    seriler, etiketler = {}, {}
    for hane in SAYAC_PID:
        yol = ECO_DIR / f"{hane}_saatlik.csv"
        if yol.exists():
            seriler[hane] = pd.read_csv(yol, parse_dates=["zaman"]).set_index("zaman")["kwh"]
            etiketler[hane] = _etiketler(hane)
    return gercek_veride_sina(seriler, etiketler, "ECO (ETH Zürich), kış 2012-13, gerçek doluluk etiketi",
                              "sayac_eco_dogrulama.json")


def main() -> None:
    a = argparse.ArgumentParser(description="ECO ile gerçek etiketli doğrulama")
    a.add_argument("--indir", action="store_true")
    a.add_argument("--oturum", help="ETH arşivinde lisans kabulünden sonra URL'deki dps_dvs değeri")
    a = a.parse_args()
    if a.indir:
        indir(a.oturum)
    print(json.dumps(dogrula(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

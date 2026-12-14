"""Rol 2 — Etiketli sentetik akıllı sayaç verisi (Sprint 1).

Karar ve gerekçe: modules/sayac/VERI_KARARI.md. IDEAL çok büyük ve saatlik doluluk
etiketi yok, ECO erişilemiyor; bu yüzden etiketli sentetik veri üretiyoruz
(çıktıda her zaman meta.sentetik = true).

Üretilen tablolar (data/raw/sentetik/ altında, repoya GİRMEZ):
- binalar.csv : bina_id, mahalle, lat, lon, daire_sayisi, veri_eksik_neden, son_okuma_zamani
- haneler.csv : hane_id, bina_id, profil, hane_buyuklugu, depremde_tatilde
- tuketim.csv : hane_id, zaman, tuketim_kwh, dolu   (saatlik, NaN = sayaç verisi yok)

Hane düzeyindeki tablolar SADECE model eğitimi ve doğrulaması içindir. Paylaşılan
çıktıya (data/shared/) hane/daire düzeyinde hiçbir şey girmez; orada en küçük
birim binadır (CLAUDE.md 5.1.3).

`son_okuma_zamani` sayaç sisteminin bilgisidir (sayaçtan son verinin ne zaman geldiği, #26);
model bunu girdi olarak kullanır: deprem gecesi tahmini sadece o ana kadar gelmiş veriyle yapılır.
Gecikmeli binalarda tuketim.csv yine tam tutulur (yer gerçeği); gelmemiş saatleri model maskeler.

`veri_eksik_neden` ve `dolu` / `hane_buyuklugu` / `profil` sütunları "yer gerçeği"dir:
model bunları girdi olarak KULLANMAZ, sadece etiket ve değerlendirme için okur.
Model verisiz binayı tüketimdeki boşluklardan kendisi tespit etmelidir.

Çalıştırma: python -m modules.sayac.veri [--yeniden]
"""
from __future__ import annotations

import argparse
import hashlib
import json

import numpy as np
import pandas as pd

import config
from modules.ortak.io import RAW_DIR, oku_json

CIKTI_DIR = RAW_DIR / "sentetik"

# --- Üretici parametreleri ----------------------------------------------------
# Bunlar senaryo sabiti değil, sentetik üreticinin iç ayarlarıdır; hepsi kaba
# varsayımdır ve sunumda "sentetik veri" olarak belirtilir.
TOHUM = 42
GUN_SAYISI = 28                      # depremden önceki geçmiş (gün)
BINA_SAYISI_MAHALLE = (5, 7)         # mahalle başına bina sayısı aralığı
DAIRE_SAYISI = (4, 16)               # bina başına daire sayısı aralığı
VERISIZ_BINA_ORANI = 0.10            # "Veri yoksa gri" demosu için (CLAUDE.md 7.2.8)
VERISIZ_NEDENLER = ("sayac_verisi_yok", "sayac_arizali", "abonelik_yok")

# Hane profilleri ve olasılıkları (varsayım)
PROFILLER = {
    "calisan": 0.45,          # hafta içi gündüz dışarıda
    "evde": 0.30,             # emekli / evde çalışan
    "ogrenci": 0.10,          # gündüz okulda, bazı akşamlar dışarıda
    "gece_vardiyasi": 0.07,   # bazı geceler 22:00-07:00 dışarıda
    "bos_daire": 0.08,        # kimse yaşamıyor; sadece taban yük
}
# Hane büyüklüğü dağılımı (kaba varsayım, ortalama ~3 kişi)
HANE_BUYUKLUGU = {1: 0.17, 2: 0.24, 3: 0.22, 4: 0.21, 5: 0.11, 6: 0.05}

# Sayaç okuma gecikmesi (#26): sayacın son verisi deprem anından kaç dakika önce gelmiş
OKUMA_GECIKMESI_GUNCEL_DK = (5, 45)
OKUMA_GECIKMESI_ESKI_DK = (90, 240)
ESKI_BINA_ORANI = 0.15

TATIL_DEPREMDE_ORANI = 0.08          # deprem gecesi tatilde olan hane oranı
TATIL_GECMISTE_ORANI = 0.15          # geçmiş haftalarda tatile çıkmış hane oranı
MISAFIRLIK_OLASILIGI = 0.03          # herhangi bir gece başka yerde kalma olasılığı
GECE_VARDIYASI_OLASILIGI = 0.6       # vardiyalı hanenin bir gece çalışma olasılığı

# Dayanıklılık testi (#40) için kaydırılabilen ayarlar; varsayılanlar eğitim verisidir.
UYKU_KAYMASI_SAAT = 0                # + geç yatma/kalkma, - erken
AKSAM_AKTIVITE_CARPANI = 1.0         # < 1: akşam daha az aktif (ör. yaşlı haneler)
TABAN_GURULTU_KWH = 0.008            # taban yükteki saatlik gürültü (std)


def _zamanlar() -> pd.DatetimeIndex:
    deprem = pd.Timestamp(config.DEPREM_ZAMANI)
    return pd.date_range(deprem - pd.Timedelta(days=GUN_SAYISI), deprem, freq="h")


def _binalari_uret(rng: np.random.Generator) -> pd.DataFrame:
    """Mahalle başına birkaç bina; konum mahalle merkezinin çevresine dağıtılır."""
    mahalleler, _ = oku_json("mahalleler.json")
    satirlar = []
    for m in mahalleler["mahalleler"]:
        lat0 = m.get("lat", config.MERKEZ_LAT)
        lon0 = m.get("lon", config.MERKEZ_LON)
        for _ in range(rng.integers(BINA_SAYISI_MAHALLE[0], BINA_SAYISI_MAHALLE[1] + 1)):
            satirlar.append({
                "bina_id": f"B{len(satirlar) + 1:03d}",
                "mahalle": m["mahalle"],
                "lat": round(lat0 + rng.normal(0, 0.0025), 5),
                "lon": round(lon0 + rng.normal(0, 0.0025), 5),
                "daire_sayisi": int(rng.integers(DAIRE_SAYISI[0], DAIRE_SAYISI[1] + 1)),
            })
    binalar = pd.DataFrame(satirlar)

    # Birkaç binayı bilerek verisiz bırak; üç nedenin hepsi en az bir kez görünsün.
    n_verisiz = max(len(VERISIZ_NEDENLER), round(len(binalar) * VERISIZ_BINA_ORANI))
    secilen = rng.choice(len(binalar), size=n_verisiz, replace=False)
    binalar["veri_eksik_neden"] = None
    for i, idx in enumerate(secilen):
        binalar.loc[idx, "veri_eksik_neden"] = VERISIZ_NEDENLER[i % len(VERISIZ_NEDENLER)]
    binalar["son_okuma_zamani"] = _son_okuma_zamanlari(binalar)
    _gercek_binalara_oturt(binalar, {m["mahalle"]: (m.get("lat"), m.get("lon")) for m in mahalleler["mahalleler"]})
    return binalar


# --- Gerçekçi harita: binalar OSM'deki gerçek bina şekillerine oturur -----------------------
KONUT_TURLERI = {"yes", "residential", "apartments", "house", "detached", "terrace", "semidetached_house"}
TABAN_ALANI_M2 = (60, 2500)        # bundan küçük (kulübe) ya da büyük (fabrika, AVM) şekiller alınmaz
MAHALLE_YARICAPI_M = 600           # mahalle merkezine bu uzaklıktan yakın şekiller o mahalleye aday


def _bina_sekilleri() -> pd.DataFrame:
    """Harita altlığındaki (OSM) konut olabilecek bina şekilleri: merkez noktası ve taban alanı."""
    from modules.ortak.harita import altlik_verisi

    altlik = altlik_verisi()
    if not altlik:
        return pd.DataFrame(columns=["lat", "lon", "alan_m2"])
    satirlar = []
    for f in altlik.get("features", []):
        o = f.get("properties", {})
        if o.get("tur") != "bina" or o.get("bina_turu", "yes") not in KONUT_TURLERI:
            continue
        if f["geometry"]["type"] != "Polygon":
            continue
        halka = np.asarray(f["geometry"]["coordinates"][0], float)     # [boylam, enlem]
        lat0 = np.radians(halka[:, 1].mean())
        x = np.radians(halka[:, 0]) * 6371000 * np.cos(lat0)
        y = np.radians(halka[:, 1]) * 6371000
        alan = 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))   # Gauss alan formülü
        if TABAN_ALANI_M2[0] <= alan <= TABAN_ALANI_M2[1]:
            satirlar.append({"lat": round(float(halka[:-1, 1].mean()), 5),
                             "lon": round(float(halka[:-1, 0].mean()), 5), "alan_m2": round(float(alan))})
    return pd.DataFrame(satirlar)


def _gercek_binalara_oturt(binalar: pd.DataFrame, merkezler: dict) -> None:
    """Her sentetik binayı kendi mahallesindeki gerçek bir OSM bina şekline taşır (yerinde).

    Konum dışında hiçbir şey değişmez (tüketim verisi ve model sonuçları aynı kalır). Eşleştirme
    büyüklüğe göredir: daire sayısı büyük olan bina, taban alanı büyük olan şekle oturur.
    Altlık yoksa ya da mahallede yeterli şekil yoksa eski (merkez çevresine dağıtılmış) konum kalır.
    """
    sekiller = _bina_sekilleri()
    if sekiller.empty:
        return
    kullanilan: set[int] = set()
    for mahalle, grup in binalar.groupby("mahalle", sort=False):
        lat0, lon0 = merkezler.get(mahalle, (None, None))
        if lat0 is None:
            continue
        uzaklik = np.hypot((sekiller["lat"] - lat0) * 111_000,
                           (sekiller["lon"] - lon0) * 111_000 * np.cos(np.radians(lat0)))
        adaylar = sekiller[(uzaklik <= MAHALLE_YARICAPI_M) & ~sekiller.index.isin(kullanilan)]
        if len(adaylar) < len(grup):
            continue
        # merkeze en yakın adaylardan mahalledeki bina sayısı kadarı, sonra büyüklük sırasıyla eşle
        secilen = adaylar.loc[uzaklik[adaylar.index].nsmallest(len(grup) * 3).index]
        secilen = secilen.sample(n=len(grup), random_state=TOHUM + 2).sort_values("alan_m2", kind="stable")
        hedef = grup.sort_values("daire_sayisi", kind="stable").index
        binalar.loc[hedef, "lat"] = secilen["lat"].to_numpy()
        binalar.loc[hedef, "lon"] = secilen["lon"].to_numpy()
        binalar.loc[hedef, "taban_alani_m2"] = secilen["alan_m2"].to_numpy()
        kullanilan.update(secilen.index)


def _son_okuma_zamanlari(binalar: pd.DataFrame) -> list[str | None]:
    """Verili binalara son okuma zamanı; bir kısmı gecikmeli ("eski"). Verisizlere None.

    Ayrı bir rastgele üreteç kullanılır: tüketim verisi ve model sonuçları bundan etkilenmez.
    """
    rng = np.random.default_rng(TOHUM + 1)
    deprem = pd.Timestamp(config.DEPREM_ZAMANI)
    zamanlar = []
    for neden in binalar["veri_eksik_neden"]:
        eski = rng.random() < ESKI_BINA_ORANI
        aralik = OKUMA_GECIKMESI_ESKI_DK if eski else OKUMA_GECIKMESI_GUNCEL_DK
        gecikme = int(rng.integers(aralik[0], aralik[1] + 1))
        zamanlar.append(None if neden else (deprem - pd.Timedelta(minutes=gecikme)).isoformat())
    return zamanlar


def _hane_doluluk(profil: str, zamanlar: pd.DatetimeIndex, rng: np.random.Generator,
                  depremde_tatil: bool, gecmiste_tatil: bool) -> tuple[np.ndarray, np.ndarray]:
    """Saatlik (dolu, uyuyor) maskeleri döner."""
    H = len(zamanlar)
    if profil == "bos_daire":
        return np.zeros(H, bool), np.zeros(H, bool)

    saat = zamanlar.hour.to_numpy()
    gun = (zamanlar.normalize() - zamanlar[0].normalize()).days.to_numpy()
    hafta_ici = zamanlar.dayofweek.to_numpy() < 5
    n_gun = int(gun.max()) + 1

    dolu = np.ones(H, bool)
    yatma = int(rng.integers(22, 26)) + UYKU_KAYMASI_SAAT     # 22..25 (25 = gece 01:00)
    kalkma = int(rng.integers(6, 9)) + UYKU_KAYMASI_SAAT
    if yatma < 24:
        uyku = (saat >= yatma) | (saat < kalkma)
    else:
        uyku = (saat >= yatma - 24) & (saat < kalkma)

    for d in range(n_gun):
        g = gun == d
        hi = bool(hafta_ici[g][0])
        if profil == "calisan" and hi:
            bas, bit = 8 + rng.integers(-1, 2), 18 + rng.integers(-1, 2)
            dolu[g & (saat >= bas) & (saat < bit)] = False
        elif profil in ("calisan", "evde") and rng.random() < 0.5:
            bas = rng.integers(10, 17)
            dolu[g & (saat >= bas) & (saat < bas + rng.integers(2, 5))] = False
        elif profil == "ogrenci":
            if hi:
                dolu[g & (saat >= 9) & (saat < 16)] = False
            if rng.random() < 0.3:
                dolu[g & (saat >= 20)] = False
        elif profil == "gece_vardiyasi" and rng.random() < GECE_VARDIYASI_OLASILIGI:
            # 22:00'de çıkar, ertesi gün 07:00'de döner, 08:00-15:00 uyur
            dolu[g & (saat >= 22)] = False
            ertesi = gun == d + 1
            dolu[ertesi & (saat < 7)] = False
            uyku = np.where(ertesi & (saat >= 0) & (saat < 7), False, uyku)
            uyku = np.where(ertesi & (saat >= 8) & (saat < 15), True, uyku)

        if rng.random() < MISAFIRLIK_OLASILIGI:
            dolu[g & (saat >= 20)] = False
            dolu[(gun == d + 1) & (saat < 10)] = False

    if gecmiste_tatil and n_gun > 14:
        bas = int(rng.integers(0, n_gun - 12))
        dolu[(gun >= bas) & (gun < bas + int(rng.integers(3, 11)))] = False
    if depremde_tatil:
        # Depremden 1-7 gün önce gitmiş, hâlâ dönmemiş
        cikis = zamanlar[-1] - pd.Timedelta(days=int(rng.integers(1, 8)), hours=int(rng.integers(0, 12)))
        dolu[zamanlar >= cikis] = False

    return dolu, uyku & dolu


def _tuketim(dolu: np.ndarray, uyuyor: np.ndarray, saat: np.ndarray, kisi: int,
             rng: np.random.Generator) -> np.ndarray:
    """Saatlik kWh: taban yük + (uyanık ve evdeyse) aktif kullanım + beyaz eşya olayları.

    Gece tuzağı bilerek korunur: uyuyan dolu ev ile boş ev neredeyse aynı tüketir.
    """
    H = len(dolu)
    taban = rng.uniform(0.04, 0.12)                      # buzdolabı, modem, bekleme
    c = taban + rng.normal(0, TABAN_GURULTU_KWH, H)
    uyanik = dolu & ~uyuyor
    ort = np.where((saat >= 18) & (saat < 23), 0.35 * AKSAM_AKTIVITE_CARPANI,     # akşam: ışık, ocak, TV
                   np.where((saat >= 7) & (saat < 9), 0.20, 0.12))
    olcek = (0.5 + 0.2 * kisi) * rng.uniform(0.7, 1.3)
    c += np.where(uyanik, rng.gamma(2.0, ort * olcek / 2.0), 0.0)
    c += np.where(uyanik & (rng.random(H) < 0.03), rng.uniform(0.6, 1.2, H), 0.0)  # çamaşır/bulaşık
    c += np.where(uyuyor & (rng.random(H) < 0.05), 0.03, 0.0)                       # gece lambası, banyo
    return np.round(np.clip(c, 0, None), 3)


def uret(tohum: int = TOHUM) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(tohum)
    zamanlar = _zamanlar()
    saat = zamanlar.hour.to_numpy()
    binalar = _binalari_uret(rng)

    profil_adlari, profil_p = list(PROFILLER), list(PROFILLER.values())
    kisi_deg, kisi_p = list(HANE_BUYUKLUGU), list(HANE_BUYUKLUGU.values())

    haneler, tuketimler = [], []
    for b in binalar.itertuples(index=False):
        for k in range(b.daire_sayisi):
            hane_id = f"{b.bina_id}-{k + 1:02d}"
            profil = str(rng.choice(profil_adlari, p=profil_p))
            kisi = 0 if profil == "bos_daire" else int(rng.choice(kisi_deg, p=kisi_p))
            depremde_tatil = profil != "bos_daire" and rng.random() < TATIL_DEPREMDE_ORANI
            gecmiste_tatil = rng.random() < TATIL_GECMISTE_ORANI

            dolu, uyuyor = _hane_doluluk(profil, zamanlar, rng, depremde_tatil, gecmiste_tatil)
            kwh = _tuketim(dolu, uyuyor, saat, kisi, rng).astype(float)

            if b.veri_eksik_neden in ("sayac_verisi_yok", "abonelik_yok"):
                kwh[:] = np.nan
            elif b.veri_eksik_neden == "sayac_arizali":
                kwh[zamanlar >= zamanlar[-1] - pd.Timedelta(days=int(rng.integers(1, 6)))] = np.nan

            haneler.append({"hane_id": hane_id, "bina_id": b.bina_id, "profil": profil,
                            "hane_buyuklugu": kisi, "depremde_tatilde": depremde_tatil})
            tuketimler.append(pd.DataFrame({"hane_id": hane_id, "zaman": zamanlar,
                                            "tuketim_kwh": kwh, "dolu": dolu.astype(np.int8)}))

    return {"binalar": binalar, "haneler": pd.DataFrame(haneler),
            "tuketim": pd.concat(tuketimler, ignore_index=True)}


def kaydet(tablolar: dict[str, pd.DataFrame]) -> None:
    CIKTI_DIR.mkdir(parents=True, exist_ok=True)
    for ad, df in tablolar.items():
        df.to_csv(CIKTI_DIR / f"{ad}.csv", index=False)


def _parmak_izi() -> str:
    """Üretici ayarları + girdi mahalleler değişince önbellek geçersiz olsun."""
    mahalleler, _ = oku_json("mahalleler.json")
    girdi = {
        "ayarlar": [TOHUM, GUN_SAYISI, BINA_SAYISI_MAHALLE, DAIRE_SAYISI, VERISIZ_BINA_ORANI,
                    PROFILLER, HANE_BUYUKLUGU, TATIL_DEPREMDE_ORANI, TATIL_GECMISTE_ORANI,
                    MISAFIRLIK_OLASILIGI, GECE_VARDIYASI_OLASILIGI, config.DEPREM_ZAMANI,
                    OKUMA_GECIKMESI_GUNCEL_DK, OKUMA_GECIKMESI_ESKI_DK, ESKI_BINA_ORANI,
                    "osm-oturtma-v1", KONUT_TURLERI, TABAN_ALANI_M2, MAHALLE_YARICAPI_M,
                    UYKU_KAYMASI_SAAT, AKSAM_AKTIVITE_CARPANI, TABAN_GURULTU_KWH],
        "mahalleler": [[m["mahalle"], m.get("lat"), m.get("lon")] for m in mahalleler["mahalleler"]],
    }
    return hashlib.sha256(json.dumps(girdi, sort_keys=True, default=str).encode()).hexdigest()[:16]


def yukle(yeniden: bool = False) -> dict[str, pd.DataFrame]:
    """Önbellekteki sentetik veriyi okur; yoksa, eskiyse ya da yeniden=True ise üretip kaydeder."""
    adlar = ("binalar", "haneler", "tuketim")
    iz = _parmak_izi()
    iz_dosyasi = CIKTI_DIR / "parmak_izi.txt"
    gecerli = iz_dosyasi.exists() and iz_dosyasi.read_text(encoding="utf-8").strip() == iz
    if not yeniden and gecerli and all((CIKTI_DIR / f"{a}.csv").exists() for a in adlar):
        t = {a: pd.read_csv(CIKTI_DIR / f"{a}.csv") for a in adlar}
        t["tuketim"]["zaman"] = pd.to_datetime(t["tuketim"]["zaman"])
        for sutun in ("veri_eksik_neden", "son_okuma_zamani"):
            t["binalar"][sutun] = t["binalar"][sutun].astype(object).where(t["binalar"][sutun].notna(), None)
        return t
    print(f"[sayac] sentetik veri üretiliyor (tohum={TOHUM}, {GUN_SAYISI} gün)...")
    t = uret()
    kaydet(t)
    iz_dosyasi.write_text(iz, encoding="utf-8")
    print(f"[sayac] kaydedildi -> {CIKTI_DIR}")
    return t


def ozet(t: dict[str, pd.DataFrame]) -> dict:
    """Sağlama: boyutlar, deprem anı boş oranı ve gece tuzağının varlığı."""
    from sklearn.metrics import roc_auc_score

    tk = t["tuketim"]
    deprem = pd.Timestamp(config.DEPREM_ZAMANI)
    an = tk[(tk["zaman"] == deprem) & tk["tuketim_kwh"].notna()]
    aksam = tk[(tk["zaman"] >= deprem - pd.Timedelta(hours=9)) & (tk["zaman"] < deprem - pd.Timedelta(hours=3))]
    aksam_enerji = aksam.groupby("hane_id")["tuketim_kwh"].sum()
    an = an.assign(aksam=an["hane_id"].map(aksam_enerji))
    b = t["binalar"]
    return {
        "bina": len(b),
        "verisiz_bina": int(b["veri_eksik_neden"].notna().sum()),
        "verisiz_nedenler": sorted(b["veri_eksik_neden"].dropna().unique().tolist()),
        "eski_veri_bina": int(sum(
            (deprem - pd.Timestamp(z)).total_seconds() / 60 > config.VERI_ESKI_ESIK_DK
            for z in b["son_okuma_zamani"] if z is not None)),
        "hane": len(t["haneler"]),
        "saatlik_satir": len(tk),
        "deprem_ani_bos_orani": round(1 - an["dolu"].mean(), 3),
        "auc_sadece_0300_tuketimi": round(roc_auc_score(an["dolu"], an["tuketim_kwh"]), 3),
        "auc_aksam_18_24_enerjisi": round(roc_auc_score(an["dolu"], an["aksam"]), 3),
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Rol 2 sentetik sayaç verisi")
    p.add_argument("--yeniden", action="store_true", help="önbelleği yok say, yeniden üret")
    t = yukle(yeniden=p.parse_args().yeniden)
    for k, v in ozet(t).items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()

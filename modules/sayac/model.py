"""Rol 2 — Doluluk modeli ve bina kişi aralığı (Sprint 2, CLAUDE.md 7.2).

Akış:
1. taban_yuk  = son TABAN_PENCERE_GUN günün %TABAN_YUZDELIK'lik dilimi (buzdolabı, modem)
2. aktif      = tuketim - taban_yuk (negatifler 0)
3. Özellikler (hepsi deprem saatinden ÖNCEKİ saatlerden):
   - aksam_aktif        : önceki akşam 18:00-24:00 aktif enerji
   - son_aktivite_saat  : son aktif saatten hedef saate kadar geçen saat
   - aktif_gun_3        : son 3 günde aktif gün sayısı
   - benzerlik          : son 24 saatin, hanenin normal günlük desenine kosinüs benzerliği
4. Lojistik regresyon ve küçük random forest aynı bölmede karşılaştırılır; test makro F1'i
   yüksek olan seçilir (eşitlikte daha basit ve kalibre olan lojistik regresyon) -> p_dolu
5. Gece tuzağı: hedef saatteki (03:00) tüketim özellik DEĞİLDİR. Uyuyan dolu ev ile
   boş ev o saatte aynı görünür; karşılaştırma için ayrı bir "taban çizgi" modeli
   sadece 03:00 tüketimiyle eğitilip raporlanır.
6. Bina toplamı: daireler bağımsız Bernoulli(p_dolu) x hane büyüklüğü (dağılımdan),
   SIM_TEKRAR simülasyon -> config.GUVEN_DUZEYI aralığı -> kisi_min, kisi_max.
7. Doğrulama: haneye göre ayrılmış test kümesinde doğruluk ve F1.
8. Veri yaşı (#26): deprem gecesi tahmini sadece binanın son okumasına kadar gelmiş veriyle
   yapılır (sonraki saatler "gelmemiş" sayılıp maskelenir). Binaya `veri_yasi_dk` ve
   `veri_durumu` ("guncel" / "eski", eşik config.VERI_ESKI_ESIK_DK) yazılır.

Eğitim örnekleri: geçmiş 3 haftadaki her gecenin 03:00'ü (hane x gece). Deprem gecesi
eğitime girmez, sadece tahmin edilir.

Gizlilik: hane düzeyi olasılıklar sadece bu modülün içinde yaşar. Dışarı çıkan en
küçük birim binadır (CLAUDE.md 5.1.3).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import config
from modules.sayac import veri

# --- Model ayarları (modül içi, senaryo sabiti değil) ---------------------------
TABAN_PENCERE_GUN = 14
TABAN_YUZDELIK = 5
AKTIF_ESIK_KWH = 0.10          # bu kadar aktif tüketim olan saat "aktivite" sayılır
GUNLUK_AKTIF_ESIK_KWH = 1.0    # bir günün "aktif gün" sayılması için toplam aktif enerji
BENZERLIK_GUN = 7              # normal desen için geriye bakılan gün sayısı
OZELLIK_PENCERE_SAAT = 24 * (BENZERLIK_GUN + 1)
TEST_ORANI = 0.3
SIM_TEKRAR = 2000
MAKS_GECIKME_SAAT = 6          # bundan eski son okuma "gelmemiş" değil "eksik" sayılır (verisiz)
TOHUM = 42

OZELLIKLER = ["aksam_aktif", "son_aktivite_saat", "aktif_gun_3", "benzerlik"]


def _matrisler(t: dict[str, pd.DataFrame]) -> tuple[np.ndarray, np.ndarray, pd.Index, pd.DatetimeIndex]:
    """Uzun tabloyu (hane x saat) tüketim ve etiket matrislerine çevirir."""
    tk = t["tuketim"]
    K = tk.pivot(index="hane_id", columns="zaman", values="tuketim_kwh").sort_index(axis=1)
    L = tk.pivot(index="hane_id", columns="zaman", values="dolu").reindex_like(K)
    return K.to_numpy(float), L.to_numpy(float), K.index, pd.DatetimeIndex(K.columns)


def ozellikler(K: np.ndarray, i: int, son_gecerli: np.ndarray | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """Hedef saat indeksi i için hane başına özellikler ve 'eksik' maskesi.

    Sadece [i - pencere, i) aralığı kullanılır; i'nin kendisi (deprem anı) kullanılmaz.
    son_gecerli verilirse (hane başına son gelen okumanın indeksi), sonraki saatler "henüz
    gelmemiş" sayılır: aktivite yok kabul edilir, taban yüke katılmaz ve eksik sayılmaz.
    """
    if son_gecerli is not None:
        gelmemis = np.arange(K.shape[1])[None, :] > np.asarray(son_gecerli)[:, None]
        eksik = (np.isnan(K) & ~gelmemis)[:, i - OZELLIK_PENCERE_SAAT:i].any(axis=1)
        K = np.where(gelmemis, np.nan, K)
    else:
        eksik = np.isnan(K[:, i - OZELLIK_PENCERE_SAAT:i]).any(axis=1)
    gecmis = K[:, max(0, i - 24 * TABAN_PENCERE_GUN):i]
    pencere = K[:, i - OZELLIK_PENCERE_SAAT:i]

    with np.errstate(all="ignore"):
        taban = np.nanpercentile(np.where(np.isnan(gecmis).all(axis=1, keepdims=True), 0, gecmis),
                                 TABAN_YUZDELIK, axis=1)
    aktif = np.clip(np.nan_to_num(pencere) - taban[:, None], 0, None)

    aksam = aktif[:, -9:-3].sum(axis=1)                       # 18:00-24:00 (hedef 03:00)

    son48 = aktif[:, -48:] > AKTIF_ESIK_KWH
    son_idx = np.where(son48.any(axis=1), 47 - np.argmax(son48[:, ::-1], axis=1), -1)
    son_aktivite = np.where(son_idx >= 0, 48 - son_idx, 49)

    gunler = np.stack([aktif[:, -24 * (k + 1): (-24 * k) or None].sum(axis=1) for k in range(3)], axis=1)
    aktif_gun_3 = (gunler > GUNLUK_AKTIF_ESIK_KWH).sum(axis=1)

    bugun = aktif[:, -24:]
    normal = np.mean([aktif[:, -24 * (k + 1):-24 * k] for k in range(1, BENZERLIK_GUN + 1)], axis=0)
    pay = (bugun * normal).sum(axis=1)
    payda = np.linalg.norm(bugun, axis=1) * np.linalg.norm(normal, axis=1)
    benzerlik = np.divide(pay, payda, out=np.zeros_like(pay), where=payda > 0)

    X = pd.DataFrame({"aksam_aktif": aksam, "son_aktivite_saat": son_aktivite,
                      "aktif_gun_3": aktif_gun_3, "benzerlik": benzerlik})
    return X, eksik


def _hedef_indeksler(zamanlar: pd.DatetimeIndex) -> list[int]:
    """Deprem saatiyle aynı saatteki (03:00) her gece; yeterli geçmişi olanlar."""
    son = len(zamanlar) - 1
    return list(range(son % 24, son + 1, 24))[-(len(zamanlar) // 24):]


def _egitim_kumesi(K, L, hedefler):
    parcalar = []
    for i in hedefler:
        if i < OZELLIK_PENCERE_SAAT:
            continue
        X, eksik = ozellikler(K, i)
        X["hane_no"] = np.arange(len(K))
        X["y"] = L[:, i]
        X["tuketim_0300"] = K[:, i]          # sadece gece tuzağı karşılaştırması için
        parcalar.append(X[~eksik & ~np.isnan(K[:, i])])
    return pd.concat(parcalar, ignore_index=True)


MODEL_TURLERI = ("lojistik_regresyon", "random_forest")
SECIM_TOLERANSI = 0.005        # RF bu kadardan fazla iyi değilse basit model kalır


def _yeni_model(tur: str = "lojistik_regresyon"):
    if tur == "random_forest":
        return RandomForestClassifier(n_estimators=200, max_depth=6, min_samples_leaf=20,
                                      random_state=TOHUM, n_jobs=-1)
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))


ESIK_TABLOSU = (0.5, 0.3, 0.15)


def _hatalar(y, p, esik: float) -> dict:
    tahmin = (p >= esik).astype(int)
    tehlikeli = int(((y == 1) & (tahmin == 0)).sum())      # dolu evi "boş" sanma
    return {"esik": esik, "dolu_bos_sanilan": tehlikeli,
            "dolu_bos_sanilan_orani": round(tehlikeli / max(int((y == 1).sum()), 1), 4),
            "bos_dolu_sanilan": int(((y == 0) & (tahmin == 1)).sum()),
            "f1_makro": round(f1_score(y, tahmin, average="macro"), 3)}


def esik_raporu(y: np.ndarray, p: np.ndarray) -> dict:
    """#39: config.DOLU_ESIGI'nde karışıklık + birkaç eşik + "herkes evde" karşılaştırması (test haneleri).

    Eşik sadece raporlama içindir; bina aralığı olasılıktan simüle edilir, hiçbir bina aramadan çıkmaz.
    """
    herkes = np.ones_like(y)
    return {"secilen": _hatalar(y, p, config.DOLU_ESIGI),
            "tablo": [_hatalar(y, p, e) for e in ESIK_TABLOSU],
            "herkes_evde": {"dolu_bos_sanilan": 0, "bos_dolu_sanilan": int((y == 0).sum()),
                            "f1_makro": round(f1_score(y, herkes, average="macro"), 3)},
            "test_gece": int(len(y)), "test_dolu": int(y.sum())}


def _skorlar(y, tahmin) -> dict:
    return {"dogruluk": round(accuracy_score(y, tahmin), 3),
            "f1": round(f1_score(y, tahmin), 3),
            "f1_makro": round(f1_score(y, tahmin, average="macro"), 3)}


def egit_ve_tahmin_et(t: dict[str, pd.DataFrame] | None = None,
                      t_tahmin: dict[str, pd.DataFrame] | None = None) -> dict:
    """Modeli eğitir, doğrular, deprem gecesi için bina aralıklarını üretir.

    t        : etiketli (sentetik) veri: eğitim, doğrulama ve aralık kapsaması burada ölçülür.
    t_tahmin : verilirse bina tahminleri bu tüketim verisinden üretilir (ör. gerçek LCL
               eğrileri, etiketsiz). Doğruluk sayıları yine t üzerindedir.

    Döner: {"binalar": DataFrame, "verisiz_binalar": DataFrame, "metrikler": dict}
    """
    t = t or veri.yukle()
    K, L, haneler_idx, zamanlar = _matrisler(t)
    hedefler = _hedef_indeksler(zamanlar)
    deprem_i = hedefler[-1]
    assert zamanlar[deprem_i] == pd.Timestamp(config.DEPREM_ZAMANI)

    # --- Eğitim / doğrulama (deprem gecesi hariç) ---------------------------------
    ek = _egitim_kumesi(K, L, hedefler[:-1])
    bolucu = GroupShuffleSplit(n_splits=1, test_size=TEST_ORANI, random_state=TOHUM)
    egt, tst = next(bolucu.split(ek, groups=ek["hane_no"]))
    egt, tst = ek.iloc[egt], ek.iloc[tst]

    # Deprem gecesi, test hanelerinde (model bu haneleri hiç görmedi)
    X_d, eksik_d = ozellikler(K, deprem_i)
    test_haneleri = np.zeros(len(K), bool)
    test_haneleri[tst["hane_no"].unique()] = True
    dm = test_haneleri & ~eksik_d & ~np.isnan(K[:, deprem_i])

    karsilastirma, test_olasilik = {}, {}
    for tur in MODEL_TURLERI:
        m = _yeni_model(tur).fit(egt[OZELLIKLER], egt["y"])
        test_olasilik[tur] = m.predict_proba(tst[OZELLIKLER])[:, 1]
        karsilastirma[tur] = {
            "test_geceleri": _skorlar(tst["y"], m.predict(tst[OZELLIKLER])),
            "test_deprem_gecesi": _skorlar(L[dm, deprem_i], m.predict(X_d[dm])),
            "brier": round(brier_score_loss(tst["y"], m.predict_proba(tst[OZELLIKLER])[:, 1]), 4),
        }
    lr, rf = (karsilastirma[t]["test_geceleri"]["f1_makro"] for t in MODEL_TURLERI)
    secilen = "random_forest" if rf > lr + SECIM_TOLERANSI else "lojistik_regresyon"
    taban_cizgi = _yeni_model().fit(egt[["tuketim_0300"]], egt["y"])

    metrikler = {
        "model": secilen,
        "ozellikler": OZELLIKLER,
        **{k: v for k, v in karsilastirma[secilen].items()},
        "gece_tuzagi_sadece_0300": _skorlar(tst["y"], taban_cizgi.predict(tst[["tuketim_0300"]])),
        "karsilastirma": karsilastirma,
        "esik": esik_raporu(tst["y"].to_numpy(), test_olasilik[secilen]),
        "egitim_ornek": len(egt), "test_ornek": len(tst),
    }

    # --- Son model: bütün geçmiş gecelerle eğit, deprem gecesini tahmin et ---------
    model = _yeni_model(secilen).fit(ek[OZELLIKLER], ek["y"])
    son_gecerli = _son_gecerli_indeksler(t, haneler_idx, zamanlar, deprem_i)
    X_g, eksik_g = ozellikler(K, deprem_i, son_gecerli)
    p_dolu = pd.Series(np.nan, index=haneler_idx)
    p_dolu[~eksik_g] = model.predict_proba(X_g[~eksik_g])[:, 1]

    hic_veri_yok = pd.Series(np.isnan(K).all(axis=1), index=haneler_idx)
    ornekler: dict = {}
    binalar, verisiz = _bina_toplami(t, p_dolu, hic_veri_yok, ornekler)
    metrikler["aralik_kapsama"] = _kapsama(t, binalar, L[:, deprem_i], haneler_idx)
    metrikler["tahmin_kaynagi"] = "sentetik"

    if t_tahmin is not None:
        # Aynı model, etiketsiz tüketim verisinde: sadece tahmin, doğruluk ölçülemez.
        K2, _, haneler2, zamanlar2 = _matrisler(t_tahmin)
        assert zamanlar2[deprem_i] == zamanlar[deprem_i]
        X2, eksik2 = ozellikler(K2, deprem_i, _son_gecerli_indeksler(t_tahmin, haneler2, zamanlar2, deprem_i))
        p2 = pd.Series(np.nan, index=haneler2)
        p2[~eksik2] = model.predict_proba(X2[~eksik2])[:, 1]
        ornekler = {}
        binalar, verisiz = _bina_toplami(t_tahmin, p2, pd.Series(np.isnan(K2).all(axis=1), index=haneler2),
                                         ornekler)
        metrikler["tahmin_kaynagi"] = t_tahmin.get("kaynak", "harici")
        metrikler["tahmin_ortalama_p_dolu"] = round(float(p2.mean()), 3)
    return {"binalar": binalar, "verisiz_binalar": verisiz, "metrikler": metrikler, "ornekler": ornekler}


def _son_gecerli_indeksler(t, haneler_idx: pd.Index, zamanlar: pd.DatetimeIndex, deprem_i: int) -> np.ndarray:
    """Hane başına, binasının son okuma zamanına kadar gelen son saatin indeksi.

    Son okuma bilinmiyorsa ya da MAKS_GECIKME_SAAT'ten eskiyse maskeleme yapılmaz; o zaman
    gerçekten eksik olan veri hanenin (ve binanın) verisiz sayılmasına yol açar.
    """
    son_okuma = t["binalar"].set_index("bina_id")["son_okuma_zamani"]
    bina = t["haneler"].set_index("hane_id").loc[haneler_idx, "bina_id"]
    deprem = zamanlar[deprem_i]
    sonuc = np.full(len(haneler_idx), deprem_i)
    for n, b in enumerate(bina):
        z = son_okuma.get(b)
        if z is None or pd.isna(z):
            continue
        z = pd.Timestamp(z)
        if deprem - z <= pd.Timedelta(hours=MAKS_GECIKME_SAAT):
            sonuc[n] = int(zamanlar.searchsorted(z, side="right")) - 1
    return sonuc


def _veri_yasi(son_okuma) -> dict:
    """#26: verinin yaşı (dakika) ve durumu. Süre tahmini değildir."""
    if son_okuma is None or pd.isna(son_okuma):
        return {}
    dk = int(round((pd.Timestamp(config.DEPREM_ZAMANI) - pd.Timestamp(son_okuma)).total_seconds() / 60))
    dk = max(dk, 0)
    return {"veri_yasi_dk": dk, "veri_durumu": "eski" if dk > config.VERI_ESKI_ESIK_DK else "guncel"}


def _bina_toplami(t, p_dolu: pd.Series, hic_veri_yok: pd.Series,
                  ornekler: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bernoulli x hane büyüklüğü simülasyonu ile bina başına kişi aralığı.

    Hane büyüklüğü gerçekte bilinmez; dağılımdan (veri.HANE_BUYUKLUGU) çekilir.
    Bir dairesinin bile tahmini üretilemeyen bina verisiz sayılır (kısmi tahmin yok).
    """
    rng = np.random.default_rng(TOHUM)
    boyutlar = np.array(list(veri.HANE_BUYUKLUGU))
    olasiliklar = np.array(list(veri.HANE_BUYUKLUGU.values()))
    alt_q = (1 - config.GUVEN_DUZEYI) / 2

    haneler = t["haneler"].set_index("hane_id")
    tahminli, verisiz = [], []
    for b in t["binalar"].itertuples(index=False):
        bina_haneleri = haneler.index[haneler["bina_id"] == b.bina_id]
        p = p_dolu[bina_haneleri].to_numpy()
        temel = {"bina_id": b.bina_id, "lat": b.lat, "lon": b.lon, "mahalle": b.mahalle,
                 "daire_sayisi": int(b.daire_sayisi)}
        if np.isnan(p).any():
            verisiz.append({**temel, "neden": _neden(b, bool(hic_veri_yok[bina_haneleri].all())),
                            "veri_durumu": "yok"})
            continue
        dolu = rng.random((SIM_TEKRAR, len(p))) < p
        kisi = rng.choice(boyutlar, p=olasiliklar, size=(SIM_TEKRAR, len(p)))
        toplam = (dolu * kisi).sum(axis=1)
        aktif = dolu.sum(axis=1)                       # #49: o simülasyonda dolu hane sayısı
        if ornekler is not None:
            ornekler[b.bina_id] = toplam               # kamera ile birleştirme için (7.2.1), sadece bellekte
        tahminli.append({**temel,
                         "aktif_hane_min": int(np.floor(np.quantile(aktif, alt_q))),
                         "aktif_hane_max": int(np.ceil(np.quantile(aktif, 1 - alt_q))),
                         "kisi_min": int(np.floor(np.quantile(toplam, alt_q))),
                         "kisi_max": int(np.ceil(np.quantile(toplam, 1 - alt_q))),
                         "guven": config.GUVEN_DUZEYI,
                         **_veri_yasi(getattr(b, "son_okuma_zamani", None))})
    return pd.DataFrame(tahminli), pd.DataFrame(verisiz)


def _neden(b, hic_veri_yok: bool) -> str:
    """Abonelik bilgisi dağıtım şirketinin kaydından gelir; diğerleri veriden çıkarılır:
    hiç okuma yoksa "sayac_verisi_yok", önceden okuma varken kesildiyse "sayac_arizali"."""
    if b.veri_eksik_neden == "abonelik_yok":
        return "abonelik_yok"
    return "sayac_verisi_yok" if hic_veri_yok else "sayac_arizali"


def _kapsama(t, binalar: pd.DataFrame, dolu_deprem: np.ndarray, haneler_idx: pd.Index) -> dict:
    """Gerçek kişi sayısı (sentetik yer gerçeği) aralığın içinde mi? Dürüstlük ölçüsü."""
    h = t["haneler"].set_index("hane_id").loc[haneler_idx]
    gercek = (pd.Series(dolu_deprem, index=haneler_idx) * h["hane_buyuklugu"]).groupby(h["bina_id"]).sum()
    g = gercek.reindex(binalar["bina_id"]).to_numpy()
    icinde = (g >= binalar["kisi_min"].to_numpy()) & (g <= binalar["kisi_max"].to_numpy())
    return {"hedef": config.GUVEN_DUZEYI, "gerceklesen": round(float(icinde.mean()), 3),
            "bina": int(len(binalar))}


# --- Dayanıklılık testi (#40) ------------------------------------------------------------
SENARYOLAR = [
    ("Farklı tohum (aynı ayarlar)", {}, 101),
    ("Uyku 2 saat geç", {"UYKU_KAYMASI_SAAT": 2}, 102),
    ("Uyku 1 saat erken", {"UYKU_KAYMASI_SAAT": -1}, 103),
    ("Deprem gecesi tatil %20 (%8 yerine)", {"TATIL_DEPREMDE_ORANI": 0.20}, 104),
    ("Akşam aktivitesi yarıya, taban gürültülü", {"AKSAM_AKTIVITE_CARPANI": 0.5, "TABAN_GURULTU_KWH": 0.03}, 105),
]


def _uret_ayarli(ayarlar: dict, tohum: int) -> dict:
    eski = {k: getattr(veri, k) for k in ayarlar}
    try:
        for k, v in ayarlar.items():
            setattr(veri, k, v)
        return veri.uret(tohum=tohum)
    finally:
        for k, v in eski.items():
            setattr(veri, k, v)


def dayaniklilik() -> list[dict]:
    """Varsayılan ayarlarda eğitilen modeli, farklı ayarlarla üretilmiş verilerde sınar (yeniden ayar yok).

    Kaydırılmış verideki bütün haneler model için yenidir; her gece (deprem gecesi dahil) test edilir.
    """
    from sklearn.metrics import roc_auc_score

    t = veri.yukle()
    K, L, _, zamanlar = _matrisler(t)
    hedefler = _hedef_indeksler(zamanlar)
    ek = _egitim_kumesi(K, L, hedefler[:-1])
    secilen = egit_ve_tahmin_et(t)["metrikler"]["model"]
    mdl = _yeni_model(secilen).fit(ek[OZELLIKLER], ek["y"])

    sonuclar = []
    for ad, ayarlar, tohum in SENARYOLAR:
        t2 = _uret_ayarli(ayarlar, tohum)
        K2, L2, haneler2, z2 = _matrisler(t2)
        ek2 = _egitim_kumesi(K2, L2, _hedef_indeksler(z2))
        y, p = ek2["y"].to_numpy().astype(int), mdl.predict_proba(ek2[OZELLIKLER])[:, 1]
        deprem_i = len(z2) - 1
        Xd, eksikd = ozellikler(K2, deprem_i, _son_gecerli_indeksler(t2, haneler2, z2, deprem_i))
        pd_ = pd.Series(np.nan, index=haneler2)
        pd_[~eksikd] = mdl.predict_proba(Xd[~eksikd])[:, 1]
        binalar, _ = _bina_toplami(t2, pd_, pd.Series(np.isnan(K2).all(axis=1), index=haneler2))
        kapsama = _kapsama(t2, binalar, L2[:, deprem_i], haneler2)
        e = _hatalar(y, p, config.DOLU_ESIGI)
        sonuclar.append({"senaryo": ad, "gece": int(len(y)), "bos_orani": round(float(1 - y.mean()), 3),
                         "f1_makro": _skorlar(y, (p >= 0.5).astype(int))["f1_makro"],
                         "auc": round(roc_auc_score(y, p), 3),
                         "dolu_bos_sanilan_orani": e["dolu_bos_sanilan_orani"],
                         "aralik_kapsama": kapsama["gerceklesen"]})
        print(f"[dayaniklilik] {ad}: {sonuclar[-1]}")
    CACHE_DIR_ = veri.RAW_DIR / "cache"
    CACHE_DIR_.mkdir(parents=True, exist_ok=True)
    import json
    (CACHE_DIR_ / "sayac_dayaniklilik.json").write_text(json.dumps(sonuclar, ensure_ascii=False, indent=2),
                                                        encoding="utf-8")
    return sonuclar


def main() -> None:
    import argparse
    import json

    a = argparse.ArgumentParser(description="Rol 2 doluluk modeli")
    a.add_argument("--dayaniklilik", action="store_true", help="farklı ayarlarla üretilmiş verilerde sına (#40)")
    if a.parse_args().dayaniklilik:
        dayaniklilik()
        return
    s = egit_ve_tahmin_et()
    print(json.dumps(s["metrikler"], ensure_ascii=False, indent=2))
    print(s["binalar"].head().to_string())
    print(s["verisiz_binalar"].to_string())


if __name__ == "__main__":
    main()

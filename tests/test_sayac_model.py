"""Rol 2 — doluluk modeli ve binalar.json üretimi testleri.

pandas/numpy/scikit-learn yoksa (şu anki CI) atlanır.
"""
import pytest

pytest.importorskip("pandas")
np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")

from modules.ortak.schemas import dogrula  # noqa: E402
from modules.sayac import model, run, veri  # noqa: E402


@pytest.fixture(scope="module")
def sonuc():
    return model.egit_ve_tahmin_et(veri.uret(tohum=7))


def test_ozellikler_deprem_anini_kullanmaz():
    # Gece tuzağı (7.2.5): hedef saatteki tüketim değişse de özellikler değişmemeli
    K = np.random.default_rng(0).random((5, 300))
    a, _ = model.ozellikler(K, 299)
    K[:, 299] = 99.0
    b, _ = model.ozellikler(K, 299)
    assert a.equals(b)


def test_model_gece_tuzagindan_iyi(sonuc):
    m = sonuc["metrikler"]
    assert m["test_geceleri"]["f1"] > 0.85
    assert m["test_geceleri"]["f1_makro"] > m["gece_tuzagi_sadece_0300"]["f1_makro"] + 0.2


def test_aralik_ve_tek_sayi_yok(sonuc):
    b = sonuc["binalar"]
    assert (b["kisi_min"] <= b["kisi_max"]).all()
    assert (b["kisi_max"] > b["kisi_min"]).mean() > 0.9   # çoğunlukla gerçek bir aralık


def test_verisiz_binalar_ayri_ve_nedenli(sonuc):
    v, b = sonuc["verisiz_binalar"], sonuc["binalar"]
    assert set(v["neden"]) == set(veri.VERISIZ_NEDENLER)
    assert not set(v["bina_id"]) & set(b["bina_id"])
    assert not any(c.startswith("kisi") for c in v.columns)


def test_normal_gunde_bos_ve_gecerli():
    d = run.binalar_dosyasi(afet_ilani=False)
    dogrula("binalar.json", d)
    assert d["binalar"] == [] and d["verisiz_binalar"] == []


def test_afet_dosyasi_sozlesmeye_uyar(sonuc):
    okunan = {"binalar": sonuc["binalar"].assign(hasar_olasiligi=0.35).to_dict("records"),
              "verisiz_binalar": sonuc["verisiz_binalar"].assign(hasar_olasiligi=0.35).to_dict("records")}
    d = run.binalar_dosyasi(True, okunan, sonuc["metrikler"], "2026-12-14T05:00:00")
    dogrula("binalar.json", d)
    assert d["meta"]["kilit_bitis"] == "2026-12-14T05:00:00"
    assert all("daire" not in k or k == "daire_sayisi" for bina in d["binalar"] for k in bina)


def test_iki_model_karsilastirilir_ve_secim_kayitli(sonuc):
    m = sonuc["metrikler"]
    assert set(m["karsilastirma"]) == set(model.MODEL_TURLERI)
    assert m["model"] in model.MODEL_TURLERI
    assert m["test_geceleri"] == m["karsilastirma"][m["model"]]["test_geceleri"]


def test_gelmemis_saatler_ozellikleri_etkilemez_ve_eksik_sayilmaz():
    # #26: son okumadan sonraki saatler "gelmemiş"; değerleri ne olursa olsun tahmini etkilememeli
    K = np.random.default_rng(1).random((4, 300))
    son = np.array([299, 296, 290, 299])
    a, eksik_a = model.ozellikler(K, 299, son)
    K[1, 297:] = 50.0
    K[2, 291:] = np.nan                     # henüz gelmemiş veri NaN olsa da eksik değil
    b, eksik_b = model.ozellikler(K, 299, son)
    assert a.equals(b) and not eksik_b.any()


def test_veri_yasi_alanlari(sonuc):
    import config

    b, v = sonuc["binalar"], sonuc["verisiz_binalar"]
    assert b["veri_yasi_dk"].ge(0).all()
    beklenen = np.where(b["veri_yasi_dk"] > config.VERI_ESKI_ESIK_DK, "eski", "guncel")
    assert (b["veri_durumu"] == beklenen).all()
    assert (b["veri_durumu"] == "eski").any() and (b["veri_durumu"] == "guncel").any()
    assert (v["veri_durumu"] == "yok").all() and "veri_yasi_dk" not in v.columns


def test_esik_raporu_tehlikeli_hatayi_ve_herkes_evdeyi_gosterir(sonuc):
    # #39: eşik test hanelerinde; tehlikeli hata (dolu evi boş sanma) düşük, "herkes evde" kıyası var
    import config

    e = sonuc["metrikler"]["esik"]
    assert e["secilen"]["esik"] == config.DOLU_ESIGI
    assert e["secilen"]["dolu_bos_sanilan_orani"] <= 0.02
    assert e["herkes_evde"]["dolu_bos_sanilan"] == 0
    assert e["secilen"]["f1_makro"] > e["herkes_evde"]["f1_makro"]
    yuksek = next(x for x in e["tablo"] if x["esik"] == 0.5)
    assert e["secilen"]["dolu_bos_sanilan"] <= yuksek["dolu_bos_sanilan"]   # düşük eşik tehlikeli hatayı azaltır


def test_esik_bina_araligini_daraltmaz(sonuc):
    # Eşik sadece raporlama: hiçbir bina aramadan çıkmaz, aralık olasılıktan simüle edilir
    b = sonuc["binalar"]
    assert (b["kisi_max"] > 0).all()


def test_kaydirilmis_veri_ayarlari_geri_alinir():
    # #40: senaryo ayarları sadece o üretim için; modülün varsayılanları bozulmaz
    eski = veri.UYKU_KAYMASI_SAAT
    t = model._uret_ayarli({"UYKU_KAYMASI_SAAT": 2}, tohum=11)
    assert veri.UYKU_KAYMASI_SAAT == eski and len(t["haneler"]) > 0


def test_aktif_hane_araligi_bina_duzeyinde(sonuc):
    # #49: kaç hanede biri vardı (aralık), daire sayısını aşmaz; daire düzeyinde alan yok
    b = sonuc["binalar"]
    assert (b["aktif_hane_min"] <= b["aktif_hane_max"]).all()
    assert (b["aktif_hane_max"] <= b["daire_sayisi"]).all()
    assert not [c for c in b.columns if "daire" in c and c != "daire_sayisi"]

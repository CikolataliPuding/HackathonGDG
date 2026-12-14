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

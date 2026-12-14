"""Rol 2 — sentetik sayaç verisi sağlama testleri.

CI şu an sadece pydantic/pytest/ruff kuruyor; pandas, numpy ya da scikit-learn
yoksa bu dosya atlanır (kırmızı yanmaz). Kalıcı çözüm: CI'ya bu paketleri eklemek.
"""
import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("numpy")
pytest.importorskip("sklearn")

import config  # noqa: E402
from modules.sayac import veri  # noqa: E402


@pytest.fixture(scope="module")
def tablolar():
    return veri.uret(tohum=7)


def test_ayni_tohum_ayni_veri():
    a, b = veri.uret(tohum=3), veri.uret(tohum=3)
    pd.testing.assert_frame_equal(a["tuketim"], b["tuketim"])


def test_deprem_saati_var_ve_etiket_ikili(tablolar):
    tk = tablolar["tuketim"]
    assert tk["zaman"].max() == pd.Timestamp(config.DEPREM_ZAMANI)
    assert set(tk["dolu"].unique()) <= {0, 1}


def test_verisiz_binalar_uc_nedeni_de_kullanir(tablolar):
    b = tablolar["binalar"]
    assert set(b["veri_eksik_neden"].dropna()) == set(veri.VERISIZ_NEDENLER)


def test_verisiz_binanin_deprem_aninda_verisi_yok(tablolar):
    b, h, tk = tablolar["binalar"], tablolar["haneler"], tablolar["tuketim"]
    verisiz = set(b.loc[b["veri_eksik_neden"].notna(), "bina_id"])
    haneler = set(h.loc[h["bina_id"].isin(verisiz), "hane_id"])
    an = tk[(tk["zaman"] == pd.Timestamp(config.DEPREM_ZAMANI)) & tk["hane_id"].isin(haneler)]
    assert an["tuketim_kwh"].isna().all()


def test_deprem_aninda_bos_ev_var_ama_cogunluk_dolu(tablolar):
    tk = tablolar["tuketim"]
    an = tk[(tk["zaman"] == pd.Timestamp(config.DEPREM_ZAMANI)) & tk["tuketim_kwh"].notna()]
    assert 0.05 < 1 - an["dolu"].mean() < 0.45


def test_gece_tuzagi_korunuyor(tablolar):
    # 03:00 tüketimi tek başına doluluğu ayırt etmemeli (CLAUDE.md 7.2.5)
    from sklearn.metrics import roc_auc_score

    tk = tablolar["tuketim"]
    an = tk[(tk["zaman"] == pd.Timestamp(config.DEPREM_ZAMANI)) & tk["tuketim_kwh"].notna()]
    assert roc_auc_score(an["dolu"], an["tuketim_kwh"]) < 0.65


def test_son_okuma_zamani(tablolar):
    b = tablolar["binalar"]
    verisiz = b["veri_eksik_neden"].notna()
    assert b.loc[verisiz, "son_okuma_zamani"].isna().all()
    yas = (pd.Timestamp(config.DEPREM_ZAMANI) - pd.to_datetime(b.loc[~verisiz, "son_okuma_zamani"]))
    assert (yas > pd.Timedelta(0)).all()


def test_binalar_gercek_osm_sekillerine_oturur(tablolar):
    # Gerçekçi harita: her bina kendi mahallesine yakın gerçek bir OSM bina şeklinde, ikisi aynı yerde değil
    b = tablolar["binalar"]
    if "taban_alani_m2" not in b or b["taban_alani_m2"].isna().all():
        pytest.skip("harita altlığı yok")
    oturan = b[b["taban_alani_m2"].notna()]
    assert len(oturan) == len(b)
    assert not oturan.duplicated(["lat", "lon"]).any()
    # büyüklük eşleşmesi: mahalle içinde daire sayısı arttıkça taban alanı azalmaz
    for _, g in oturan.groupby("mahalle"):
        g = g.sort_values("daire_sayisi", kind="stable")
        assert g["taban_alani_m2"].is_monotonic_increasing

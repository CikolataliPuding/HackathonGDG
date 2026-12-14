"""Rol 2 — LCL (gerçek Londra tüketimi) entegrasyonu. Gerçek dosya gerekmez: sahte LCL CSV'si."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")

from modules.sayac import lcl, model, run, veri  # noqa: E402


@pytest.fixture
def sahte_lcl(tmp_path, monkeypatch):
    """LCL biçiminde 3 hanelik, 40 günlük kış verisi (yarım saatlik, birkaç 'Null' ile)."""
    zaman = pd.date_range("2013-01-01 00:00", "2013-02-10 00:00", freq="30min")
    rng = np.random.default_rng(0)
    satirlar = []
    for h in ("MAC000001", "MAC000002", "MAC000003"):
        kwh = 0.2 + 0.3 * ((zaman.hour >= 18) & (zaman.hour < 23)) + rng.random(len(zaman)) * 0.05
        deger = [f" {v:.3f} " for v in kwh]
        deger[100] = "Null"
        satirlar.append(pd.DataFrame({"LCLid": h, "stdorToU": "Std",
                                      "DateTime": zaman.strftime("%Y-%m-%d %H:%M:%S.0000000"),
                                      "KWH/hh (per half hour) ": deger}))
    (tmp_path / "lcl").mkdir()
    pd.concat(satirlar).to_csv(tmp_path / "lcl" / "LCL-June2015v2_0.csv", index=False)
    monkeypatch.setattr(lcl, "LCL_DIR", tmp_path / "lcl")
    monkeypatch.setattr(lcl, "ONBELLEK", tmp_path / "lcl_saatlik.csv.gz")
    return tmp_path


@pytest.fixture(scope="module")
def sentetik():
    return veri.uret(tohum=7)


def test_lcl_tablolari_etiketsiz_ve_senaryoya_oturur(sahte_lcl, sentetik):
    t = lcl.tahmin_tablolari(sentetik)
    tk = t["tuketim"]
    assert t["kaynak"] == "lcl"
    assert tk["dolu"].isna().all()                                   # gerçek veride etiket yok
    assert tk["zaman"].max() == veri._zamanlar()[-1]                  # senaryo saatine oturtuldu
    assert set(tk["hane_id"]) == set(sentetik["haneler"]["hane_id"])
    # verisiz / arızalı binaların boşlukları aynen korunur
    sen = sentetik["tuketim"].set_index(["hane_id", "zaman"])["tuketim_kwh"].isna()
    assert (tk.set_index(["hane_id", "zaman"])["tuketim_kwh"].isna() == sen).all()


def test_olcek_sentetik_duzeyine_esitlenir(sahte_lcl, sentetik):
    t = lcl.tahmin_tablolari(sentetik)
    gunluk = lambda df: df.groupby("hane_id")["tuketim_kwh"].mean().median() * 24  # noqa: E731
    assert gunluk(t["tuketim"]) == pytest.approx(gunluk(sentetik["tuketim"]), rel=0.25)


def test_model_lcl_ile_tahmin_eder_dogrulugu_sentetikte_olcer(sahte_lcl, sentetik):
    s = model.egit_ve_tahmin_et(sentetik, lcl.tahmin_tablolari(sentetik))
    m = s["metrikler"]
    assert m["tahmin_kaynagi"] == "lcl" and 0 <= m["tahmin_ortalama_p_dolu"] <= 1
    assert m["test_geceleri"]["f1_makro"] > 0.8                      # doğruluk sentetik etiketten
    assert (s["binalar"]["kisi_min"] <= s["binalar"]["kisi_max"]).all()


def test_lcl_yoksa_sentetige_duser(tmp_path, monkeypatch, sentetik):
    monkeypatch.setattr(lcl, "LCL_DIR", tmp_path / "yok")
    monkeypatch.setattr(run, "VERI_KAYNAGI", "otomatik")
    assert run._tahmin_verisi(sentetik) is None

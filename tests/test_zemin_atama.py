"""Issue #38: atama merkezin bölgesinin zemin duyarlılığını hesaba katar. CI'da çalışır (PuLP testleri atlanabilir)."""
import pytest

import config
from modules.toplanma import atama, zemin
from modules.toplanma.mesafe import haversine_m


@pytest.fixture(autouse=True)
def _izole(monkeypatch, tmp_path):
    from modules.ortak import io

    monkeypatch.setattr(io, "SHARED_DIR", tmp_path / "shared")


def _merkez(mid, lat, lon, duyarlilik, kapasite=1000):
    return {"merkez_id": mid, "ad": mid, "tur": "okul", "lat": lat, "lon": lon, "kapasite": kapasite,
            "zemin_duyarliligi": duyarlilik, "bina_kontrolu_gerekli": duyarlilik == "yuksek"}


MAH = {"mahalle": "A", "risk_kademesi": "Kritik", "risk_puani": 0.8, "barinma_ihtiyaci": 50,
       "lat": 39.750, "lon": 39.490}


def _cozucu_yoksa_atla():
    pulp = pytest.importorskip("pulp")
    if not pulp.listSolvers(onlyAvailable=True):
        pytest.skip("PuLP var ama çalışan çözücü yok")


# --- merkeze zemin bilgisi ----------------------------------------------------------
def test_merkez_bolgesinin_zeminini_alir():
    merkezler = [{"merkez_id": "M1", "mahalle": "Kızılay"}, {"merkez_id": "M2", "mahalle": "Bilinmeyen"},
                 {"merkez_id": "M3", "mahalle": None}]
    zemin.merkezlere_zemin_ekle(merkezler)
    assert [(m["zemin_duyarliligi"], m["bina_kontrolu_gerekli"]) for m in merkezler] == [
        ("yuksek", True), ("orta", False), ("orta", False)]


def test_ceza_carpani_configten():
    assert atama.zemin_carpani({"zemin_duyarliligi": "yuksek"}) == 1 + config.ZEMIN_CEZASI["yuksek"]
    assert atama.zemin_carpani({}) == 1  # eski dosya: alan yok, ceza yok


# --- kabul ölçütü: eşit mesafede duyarlı bölge son tercih ---------------------------
def _esit_mesafeli_iki_merkez():
    # A'nın tam doğusunda ve batısında, eşit uzaklıkta iki merkez
    return [_merkez("DUYARLI", 39.750, 39.500, "yuksek"), _merkez("DUSUK", 39.750, 39.480, "dusuk")]


def test_acgozlu_esit_mesafede_zemini_az_duyarli_olani_secer():
    m = _esit_mesafeli_iki_merkez()
    assert haversine_m(39.75, 39.49, 39.75, 39.50) == pytest.approx(haversine_m(39.75, 39.49, 39.75, 39.48))
    atamalar, uyarilar = atama.ata([MAH], m, {})
    assert [a["merkez_id"] for a in atamalar] == ["DUSUK"]
    assert atamalar[0]["zemin_cezali_maliyet"] == atamalar[0]["mesafe_m"]  # düşük duyarlılıkta ceza 0
    assert atama.bina_kontrolu_uyarilari(m, atamalar) == []  # duyarlı merkez kullanılmadı


def test_optimal_esit_mesafede_zemini_az_duyarli_olani_secer():
    _cozucu_yoksa_atla()
    from modules.toplanma.atama_optimal import ata_optimal

    atamalar, _ = ata_optimal([MAH], _esit_mesafeli_iki_merkez(), {})
    assert [a["merkez_id"] for a in atamalar] == ["DUSUK"]


def test_duyarli_merkez_biraz_daha_yakinsa_bile_son_tercih():
    # Duyarlı merkez %20 daha yakın; ceza (×1,5) bunu aşıyor -> düşük duyarlı seçilir
    m = [_merkez("DUYARLI", 39.750, 39.498, "yuksek"), _merkez("DUSUK", 39.750, 39.480, "dusuk")]
    atamalar, _ = atama.ata([MAH], m, {})
    assert atamalar[0]["merkez_id"] == "DUSUK"


# --- tek seçenek duyarlı bölgedeyse yine atanır, uyarı çıkar --------------------------
def test_tek_secenek_duyarliysa_atanir_ve_uyari():
    m = [_merkez("M02", 39.750, 39.500, "yuksek")]
    atamalar, _ = atama.ata([MAH], m, {})
    assert atamalar and atamalar[0]["merkez_id"] == "M02" and atamalar[0]["kisi"] == 50
    carpan = 1 + config.ZEMIN_CEZASI["yuksek"]
    assert atamalar[0]["zemin_cezali_maliyet"] == pytest.approx(atamalar[0]["mesafe_m"] * carpan, abs=1)
    assert atama.bina_kontrolu_uyarilari(m, atamalar) == [
        "M02: zemin duyarlılığı yüksek bölgede, kullanmadan önce bina kontrolü gerekli"]


def test_dusuk_duyarli_dolunca_duyarliya_tasar_ve_uyari():
    m = [_merkez("DUYARLI", 39.750, 39.500, "yuksek"), _merkez("DUSUK", 39.750, 39.480, "dusuk", kapasite=30)]
    atamalar, _ = atama.ata([MAH], m, {})  # DUSUK'a %90 eşikle 27 kişi sığar, kalan 23 DUYARLI'ya
    assert {a["merkez_id"]: a["kisi"] for a in atamalar} == {"DUSUK": 27, "DUYARLI": 23}
    assert any(u.startswith("DUYARLI: zemin duyarlılığı yüksek") for u in atama.bina_kontrolu_uyarilari(m, atamalar))


# --- uçtan uca -----------------------------------------------------------------------
def test_uctan_uca_merkezlerde_zemin_ve_uyari(monkeypatch):
    from modules.ortak.schemas import dogrula
    from modules.toplanma import run

    yazilan = {}
    monkeypatch.setattr(run, "yaz_json", lambda ad, veri: yazilan.setdefault(ad, veri))
    run.main(cevrimdisi=True)
    for ad, veri in yazilan.items():
        dogrula(ad, veri)
    merkezler = {m["merkez_id"]: m for m in yazilan["merkezler.json"]["merkezler"]}
    assert all(m["zemin_duyarliligi"] in ("yuksek", "orta", "dusuk") for m in merkezler.values())
    atamalar = yazilan["atamalar.json"]
    for a in atamalar["atamalar"]:
        assert a["zemin_cezali_maliyet"] >= a["mesafe_m"]
        if merkezler[a["merkez_id"]]["bina_kontrolu_gerekli"]:
            assert any(u.startswith(f"{a['merkez_id']}: zemin duyarlılığı yüksek") for u in atamalar["uyarilar"])

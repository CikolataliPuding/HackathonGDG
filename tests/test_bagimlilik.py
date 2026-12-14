"""Bağımlılık grafı testleri (issue #27). networkx/shapely gerektirmez; CI'da çalışır."""
import pytest

import config
from modules.toplanma import bagimlilik, risk


@pytest.fixture(autouse=True)
def _izole(monkeypatch, tmp_path):
    from modules.ortak import io

    monkeypatch.setattr(io, "SHARED_DIR", tmp_path / "shared")


@pytest.fixture
def senaryo(monkeypatch):
    """Varsayılan senaryoyu boşaltır; her test kendi kesintisini koyar."""
    monkeypatch.setattr(config, "GAZ_KESIK_MAHALLELER", [])
    monkeypatch.setattr(config, "ELEKTRIK_KESIK_MAHALLELER", [])
    monkeypatch.setattr(config, "ERISIMI_KAPALI_MERKEZLER", [])
    return monkeypatch


def _mahalleler():
    return [
        {"mahalle": "Kızılay", "lat": 39.745, "lon": 39.485},
        {"mahalle": "Atatürk", "lat": 39.760, "lon": 39.500},
    ]


def _merkezler():
    return [
        {"merkez_id": "M01", "ad": "Okul", "tur": "okul", "lat": 39.7451, "lon": 39.4851, "kapasite": 300},
        {"merkez_id": "M02", "ad": "Cami", "tur": "cami", "lat": 39.7601, "lon": 39.5001, "kapasite": 150},
        {"merkez_id": "M03", "ad": "Diğer", "tur": "diger", "lat": 39.7449, "lon": 39.4849, "kapasite": 100},
    ]


# --- geometri -------------------------------------------------------------------
KARE = {"type": "Polygon", "coordinates": [[[39.48, 39.74], [39.49, 39.74], [39.49, 39.75], [39.48, 39.75],
                                            [39.48, 39.74]]]}


def test_poligon_icinde_ve_disinda():
    assert bagimlilik.poligon_icinde(39.745, 39.485, KARE)
    assert not bagimlilik.poligon_icinde(39.760, 39.485, KARE)


def test_poligon_deligi_haric():
    delikli = {"type": "Polygon", "coordinates": [
        KARE["coordinates"][0],
        [[39.484, 39.744], [39.486, 39.744], [39.486, 39.746], [39.484, 39.746], [39.484, 39.744]],
    ]}
    assert not bagimlilik.poligon_icinde(39.745, 39.485, delikli)


def test_merkez_once_sinira_sonra_en_yakina_atanir():
    mahalleler = [{"mahalle": "Uzak Ama Sinirli", "lat": 39.9, "lon": 39.9, "sinir": KARE},
                  {"mahalle": "Yakın", "lat": 39.7451, "lon": 39.4851}]
    merkez = {"lat": 39.745, "lon": 39.485}
    assert bagimlilik.merkezin_mahallesi(merkez, mahalleler) == "Uzak Ama Sinirli"
    assert bagimlilik.merkezin_mahallesi({"lat": 39.80, "lon": 39.60}, mahalleler) == "Yakın"


# --- graf -----------------------------------------------------------------------
def test_kesinti_zincirleme_yayilir():
    g = bagimlilik.BagimlilikGrafi()
    g.ekle("trafo", "elektrik:kızılay")
    g.ekle("elektrik:kızılay", "merkez:M01")
    assert g.etkilenenler({"trafo"}) == {"elektrik:kızılay", "merkez:M01"}
    assert g.etkilenenler(set()) == set()


# --- kabul ölçütü ---------------------------------------------------------------
def test_elektrik_kesilince_jenerator_gerekli_ve_uyari(senaryo):
    """Issue #27 kabul ölçütü."""
    senaryo.setattr(config, "ELEKTRIK_KESIK_MAHALLELER", ["Kızılay"])
    merkezler = _merkezler()
    uyarilar = bagimlilik.kesintileri_uygula(_mahalleler(), merkezler)
    m = {x["merkez_id"]: x for x in merkezler}
    assert m["M01"]["elektrik_var"] is False and m["M01"]["jenerator_gerekli"] is True
    assert m["M03"]["elektrik_var"] is False and m["M03"]["jenerator_gerekli"] is False  # ısıtma elektriksiz
    assert m["M02"]["elektrik_var"] is True and m["M02"]["jenerator_gerekli"] is False  # başka mahalle
    assert any(u.startswith("M01: elektrik yok") for u in uyarilar)
    assert not any(u.startswith("M02") for u in uyarilar)


def test_gaz_kesilince_mahalle_isaretlenir_ve_risk_artar(senaryo):
    senaryo.setattr(config, "GAZ_KESIK_MAHALLELER", ["Kızılay"])
    mahalleler = _mahalleler()
    bagimlilik.kesintileri_uygula(mahalleler, _merkezler())
    assert [m["gaz_var"] for m in mahalleler] == [False, True]
    assert risk.risk_puani(-24, 0.1, 0.21, 0.35, gaz_var=False) > risk.risk_puani(-24, 0.1, 0.21, 0.35)


def test_yol_kapaninca_atama_baska_merkeze_gider(senaryo, monkeypatch):
    """Yol kapanınca o merkeze kimse gitmez, uyarı çıkar."""
    from modules.toplanma import run

    yazilan = {}
    monkeypatch.setattr(run, "yaz_json", lambda ad, veri: yazilan.setdefault(ad, veri))
    run.main(cevrimdisi=True)
    once = {a["merkez_id"] for a in yazilan["atamalar.json"]["atamalar"]}
    assert once, "test için en az bir atama gerekli"
    kapanan = sorted(once)[0]

    yazilan.clear()
    senaryo.setattr(config, "ERISIMI_KAPALI_MERKEZLER", [kapanan])
    run.main(cevrimdisi=True)
    sonra = yazilan["atamalar.json"]
    assert kapanan not in {a["merkez_id"] for a in sonra["atamalar"]}
    assert any(u.startswith(f"{kapanan}: yol kapalı") for u in sonra["uyarilar"])
    merkez = next(m for m in yazilan["merkezler.json"]["merkezler"] if m["merkez_id"] == kapanan)
    assert merkez["erisim_var"] is False


def test_senaryo_ciktida_isaretli():
    from modules.ortak.schemas import dogrula
    from modules.toplanma import run

    yazilan = {}
    run.yaz_json, eski = (lambda ad, veri: yazilan.setdefault(ad, veri)), run.yaz_json
    try:
        run.main(cevrimdisi=True)
    finally:
        run.yaz_json = eski
    for ad, veri in yazilan.items():
        dogrula(ad, veri)
        assert veri["meta"]["sentetik"] is True
        assert "senaryo" in veri["meta"]["senaryo_kesintileri"]["not"]

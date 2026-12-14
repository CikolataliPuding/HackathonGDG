"""modules/lojistik/ihtiyac.py: kişi sayısı × kişi başı ihtiyaç."""
import json

import pytest
from pydantic import ValidationError

import config
from modules.lojistik import ihtiyac
from modules.ortak.io import MOCK_DIR
from modules.ortak.schemas import dogrula


def test_kisi_basi_carpim_ve_yukari_yuvarlama():
    k = config.IHTIYAC_KISI_BASI
    sonuc = ihtiyac.merkez_ihtiyaci({"jenerator_gerekli": False}, 26)
    assert sonuc["su_litre_gun"] == 26 * k["su_litre_gun"]
    assert sonuc["battaniye_adet"] == 26 * k["battaniye_adet"]
    # 26 kişi, soba başına 25 kişi -> 2 soba (eksik kalmaktansa fazla)
    assert sonuc["soba_adet"] == 2


def test_jenerator_sadece_gerekliyse_ve_kisi_varsa():
    assert ihtiyac.merkez_ihtiyaci({"jenerator_gerekli": True}, 10)["jenerator_adet"] == 1
    assert ihtiyac.merkez_ihtiyaci({"jenerator_gerekli": True}, 0)["jenerator_adet"] == 0
    assert ihtiyac.merkez_ihtiyaci({"jenerator_gerekli": False}, 10)["jenerator_adet"] == 0


def test_bos_merkez_ihtiyaci_sifir():
    assert all(v == 0 for v in ihtiyac.merkez_ihtiyaci({}, 0).values())


def test_sayim_yoksa_sifir_kisi_ve_sentetik():
    merkezler = [{"merkez_id": "M01", "kapasite": 300}, {"merkez_id": "M02", "kapasite": 150}]
    doluluk = [{"merkez_id": "M01", "iceride": 50, "sentetik": False}]
    sonuc = ihtiyac.hesapla(merkezler, doluluk, doluluk_sentetik=True)
    m1, m2 = sonuc["merkezler"]
    assert (m1["kisi"], m1["sentetik"], m1["sayim_var"]) == (50, False, True)
    assert (m2["kisi"], m2["sentetik"], m2["sayim_var"]) == (0, True, False)
    assert sonuc["toplam"]["su_litre_gun"] == 50 * config.IHTIYAC_KISI_BASI["su_litre_gun"]


def test_satirda_sentetik_yoksa_dosya_metasi_kullanilir():
    sonuc = ihtiyac.hesapla([{"merkez_id": "M01", "kapasite": 100}], [{"merkez_id": "M01", "iceride": 5}], True)
    assert sonuc["merkezler"][0]["sentetik"] is True


def test_mock_dogrulanmamis_katsayilari_acikca_isaretler():
    veri = json.loads((MOCK_DIR / "ihtiyac.json").read_text(encoding="utf-8"))
    dogrula("ihtiyac.json", veri)
    assert veri["meta"]["katsayilar_dogrulandi"] is config.IHTIYAC_KATSAYILARI_DOGRULANDI
    assert "katsayi_kaynagi" in veri["meta"]


def test_negatif_kisi_kabul_edilmez():
    with pytest.raises(ValidationError):
        dogrula("ihtiyac.json", {"meta": {"uretici": "rol4", "zaman": "x", "katsayilar_dogrulandi": False},
                                 "merkezler": [{"merkez_id": "M01", "kisi": -1, "sentetik": True,
                                                "ihtiyac": ihtiyac.merkez_ihtiyaci({}, 0)}]})

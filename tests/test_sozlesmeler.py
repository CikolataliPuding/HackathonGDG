"""data/mock altındaki her dosya Bölüm 4 sözleşmesine uymalı."""
import json

import pytest
from pydantic import ValidationError

from modules.ortak.io import DOSYALAR, MOCK_DIR, oku_json, yaz_json
from modules.ortak.schemas import dogrula


@pytest.mark.parametrize("ad", DOSYALAR)
def test_mock_sozlesmeye_uyar(ad):
    with open(MOCK_DIR / ad, encoding="utf-8") as f:
        veri = json.load(f)
    dogrula(ad, veri)


def test_normal_gun_binalar_bos():
    with open(MOCK_DIR / "binalar_normal_gun.json", encoding="utf-8") as f:
        veri = json.load(f)
    dogrula("binalar.json", veri)
    assert veri["binalar"] == []


def test_afet_yokken_bina_reddedilir():
    with open(MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    veri["meta"]["afet_ilani"] = False
    with pytest.raises(ValidationError):
        dogrula("binalar.json", veri)


def test_daire_alani_reddedilir():
    with open(MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    veri["binalar"][0]["daireler"] = [{"no": 1, "dolu": True}]
    with pytest.raises(ValidationError):
        dogrula("binalar.json", veri)


def test_atomik_yaz_ve_oku(tmp_path):
    yaz_json("merkezler.json", {"meta": {"uretici": "test", "zaman": "x"}, "merkezler": []}, klasor=tmp_path)
    assert json.loads((tmp_path / "merkezler.json").read_text(encoding="utf-8"))["merkezler"] == []
    assert not list(tmp_path.glob("*.tmp"))


def test_oku_json_mocka_duser():
    veri, kaynak = oku_json("merkezler.json")
    assert kaynak in ("shared", "mock") and "meta" in veri


def _verisiz_bina():
    return {"bina_id": "B900", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay",
            "daire_sayisi": 8, "hasar_olasiligi": 0.35, "neden": "sayac_verisi_yok"}


def test_afet_yokken_verisiz_bina_reddedilir():
    with open(MOCK_DIR / "binalar_normal_gun.json", encoding="utf-8") as f:
        veri = json.load(f)
    veri["verisiz_binalar"] = [_verisiz_bina()]
    with pytest.raises(ValidationError):
        dogrula("binalar.json", veri)


def test_verisiz_binada_kisi_tahmini_reddedilir():
    with open(MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    veri["verisiz_binalar"] = [{**_verisiz_bina(), "kisi_min": 0}]
    with pytest.raises(ValidationError):
        dogrula("binalar.json", veri)


def test_bina_iki_listede_olamaz():
    with open(MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    veri["verisiz_binalar"] = [{**_verisiz_bina(), "bina_id": veri["binalar"][0]["bina_id"]}]
    with pytest.raises(ValidationError):
        dogrula("binalar.json", veri)


def test_veri_durumu_sadece_izinli_degerler():
    # #26: binada "guncel" | "eski", verisiz binada sadece "yok"
    import pytest as _pytest
    from pydantic import ValidationError

    from modules.ortak.schemas import Bina, VerisizBina

    temel = {"bina_id": "B1", "lat": 39.7, "lon": 39.5, "mahalle": "Kızılay", "daire_sayisi": 4,
             "kisi_min": 2, "kisi_max": 6, "guven": 0.8, "hasar_olasiligi": 0.35}
    Bina(**temel, veri_yasi_dk=40, veri_durumu="guncel")
    Bina(**temel)                                        # eski dosyalarla uyum
    with _pytest.raises(ValidationError):
        Bina(**temel, veri_durumu="yok")
    with _pytest.raises(ValidationError):
        Bina(**temel, veri_yasi_dk=-5)
    v = {k: temel[k] for k in ("bina_id", "lat", "lon", "mahalle", "daire_sayisi", "hasar_olasiligi")}
    assert VerisizBina(**v).veri_durumu == "yok"
    with _pytest.raises(ValidationError):
        VerisizBina(**v, veri_durumu="eski")


# --- Apartman kapsamı: kamera + sayaç birleşimi (CLAUDE.md 4.1, 4.10, 5.1.7-8) ---

def _kamerali_bina(**ek):
    b = {"bina_id": "B050", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay", "daire_sayisi": 12,
         "kisi_min": 18, "kisi_max": 32, "guven": 0.8, "hasar_olasiligi": 0.35}
    b.update(ek)
    return b


def _bina_dosyasi(bina):
    return {"meta": {"uretici": "rol2", "zaman": "2026-12-14T03:05:00", "sentetik": True, "afet_ilani": True},
            "binalar": [bina], "verisiz_binalar": []}


def test_birlesik_alanlar_gecerli():
    dogrula("binalar.json", _bina_dosyasi(_kamerali_bina(
        kamera_iceride=21, birlesik_min=19, birlesik_max=25, kaynak_uyumu="uyumlu")))


def test_birlesik_aralik_ters_olamaz():
    with pytest.raises(ValidationError):
        dogrula("binalar.json", _bina_dosyasi(_kamerali_bina(birlesik_min=26, birlesik_max=20)))


def test_birlesik_alanlar_birlikte_yazilir():
    with pytest.raises(ValidationError):
        dogrula("binalar.json", _bina_dosyasi(_kamerali_bina(birlesik_min=19)))


def test_kucuk_binada_kamera_sayisi_yazilmaz():
    with pytest.raises(ValidationError):
        dogrula("binalar.json", _bina_dosyasi(_kamerali_bina(daire_sayisi=3, kisi_min=1, kisi_max=6,
                                                             kamera_iceride=2)))


def test_kaynak_uyumu_degerleri():
    with pytest.raises(ValidationError):
        dogrula("binalar.json", _bina_dosyasi(_kamerali_bina(kaynak_uyumu="bilinmiyor")))


def test_bina_kamera_kilitli_alan_semasi():
    dogrula("bina_kamera.json", {
        "meta": {"uretici": "rol1", "zaman": "2026-12-14T03:00:00", "sentetik": True, "kaynak": "simulasyon"},
        "binalar": [{"bina_id": "B012", "iceride": 21, "giren_toplam": 140, "cikan_toplam": 119,
                     "gecis_sifirlamadan_beri": 259, "hata": None, "guncelleme": "2026-12-14T02:59:30"}]})


def test_bina_kamera_paylasilan_dosyalarda_degil():
    from modules.ortak import io
    assert "bina_kamera.json" not in io.DOSYALAR

"""Sayaç + apartman kamerası olasılıksal birleştirme (CLAUDE.md 7.2.1, #62)."""
import json
from datetime import datetime

import numpy as np
import pytest

import config
from modules.ortak.schemas import dogrula
from modules.sayac import birlestir, kilit


def _ornekler(ort=25, std=5, n=2000):
    return np.clip(np.random.default_rng(1).normal(ort, std, n).round(), 0, None)


def _kamera(iceride, gecis=0, **ek):
    return {"bina_id": "B050", "iceride": iceride, "giren_toplam": 0, "cikan_toplam": 0,
            "gecis_sifirlamadan_beri": gecis, "hata": None, "guncelleme": "2026-12-14T02:59:30", **ek}


def test_uyumlu_kamera_araligi_daraltir():
    n = _ornekler()
    kmin, kmax = int(np.quantile(n, 0.1)), int(np.quantile(n, 0.9))
    r = birlestir.birlestir(n, kmin, kmax, 12, _kamera(24))
    assert r["kaynak_uyumu"] == "uyumlu"
    assert r["birlesik_max"] - r["birlesik_min"] < kmax - kmin
    assert r["birlesik_min"] <= 24 <= r["birlesik_max"]


def test_tutarsiz_kamera_iki_araligin_birlesimi():
    n = _ornekler()
    kmin, kmax = int(np.quantile(n, 0.1)), int(np.quantile(n, 0.9))
    r = birlestir.birlestir(n, kmin, kmax, 12, _kamera(2))
    assert r["kaynak_uyumu"] == "tutarsiz"
    assert r["birlesik_min"] <= 2 and r["birlesik_max"] >= kmax   # hiçbir şey dışarıda kalmaz


def test_birikme_belirsizligi_buyutur():
    n = _ornekler()
    dar = birlestir.birlestir(n, 18, 32, 12, _kamera(24, gecis=0))
    genis = birlestir.birlestir(n, 18, 32, 12, _kamera(24, gecis=2000))
    assert genis["birlesik_max"] - genis["birlesik_min"] >= dar["birlesik_max"] - dar["birlesik_min"]


def test_kucuk_binada_kamera_sayisi_yazilmaz():
    r = birlestir.birlestir(_ornekler(4, 1), 3, 5, config.KUCUK_BINA_DAIRE_ESIGI - 1, _kamera(4))
    assert "kamera_iceride" not in r and "birlesik_min" in r


def test_kamerasiz_bina():
    assert birlestir.birlestir(_ornekler(), 18, 32, 12, None) == {"kaynak_uyumu": "kamera_yok"}


def test_sonuc_sozlesmeye_uyar():
    bina = {"bina_id": "B050", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay", "daire_sayisi": 12,
            "kisi_min": 18, "kisi_max": 32, "guven": 0.8, "hasar_olasiligi": 0.35}
    sayim = birlestir.binalara_uygula([bina], {"B050": _ornekler()}, {"B050": _kamera(24)})
    assert sayim == {"uyumlu": 1, "tutarsiz": 0, "kamera_yok": 0}
    dogrula("binalar.json", {"meta": {"uretici": "rol2", "zaman": "x", "sentetik": True, "afet_ilani": True},
                             "binalar": [bina], "verisiz_binalar": []})


@pytest.fixture
def gecici_kilit(tmp_path, monkeypatch):
    for ad in ("KILIT_DOSYASI", "TAHMIN_DOSYASI", "CAPA_DOSYASI", "KAMERA_DOSYASI"):
        monkeypatch.setattr(kilit, ad, tmp_path / getattr(kilit, ad).name)
    monkeypatch.setattr(kilit, "DENETIM_KLASORU", tmp_path)   # gerçek data/shared'a yazmasın
    monkeypatch.setattr(kilit, "BINALAR_KLASORU", tmp_path)
    kilit.KAMERA_DOSYASI.write_text(json.dumps({"meta": {}, "binalar": [_kamera(21)]}), encoding="utf-8")
    return tmp_path


def _okumalar(klasor):
    yol = klasor / kilit.DENETIM_ADI
    if not yol.exists():
        return []
    return [k for k in json.loads(yol.read_text(encoding="utf-8"))["kayitlar"] if k["islem"] == "okuma"]


def test_kilit_kapaliyken_kamera_okunmaz(gecici_kilit):
    assert kilit.kamera_sayimlarini_oku("test", "deneme") == {}
    assert _okumalar(gecici_kilit) == []


def test_kilit_acikken_okuma_kayda_duser(gecici_kilit):
    an = datetime.fromisoformat("2026-12-14T03:05:00")
    kilit.afet_ilan_et("test", "deneme", simdi=an)
    k = kilit.kamera_sayimlarini_oku("test", "birleştirme", simdi=an)
    assert k["B050"]["iceride"] == 21
    assert len(_okumalar(gecici_kilit)) == 1

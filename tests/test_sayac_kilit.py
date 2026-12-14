"""Rol 2 — acil durum kilidi ve denetim kaydı testleri (CLAUDE.md 5.1).

Sadece standart kütüphane + pydantic kullanır; CI'da da çalışır.
"""
import json
from datetime import datetime, timedelta

import pytest

import config
from modules.ortak.schemas import dogrula
from modules.sayac import kilit

T0 = datetime(2026, 12, 14, 3, 5, 0)
BINA = {"bina_id": "B001", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay", "daire_sayisi": 12,
        "kisi_min": 18, "kisi_max": 32, "guven": 0.8, "hasar_olasiligi": 0.35}
VERISIZ = {"bina_id": "B901", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay", "daire_sayisi": 6,
           "hasar_olasiligi": 0.35, "neden": "sayac_verisi_yok"}


@pytest.fixture(autouse=True)
def gecici_depo(tmp_path, monkeypatch):
    monkeypatch.setattr(kilit, "KILIT_DOSYASI", tmp_path / "kilit.json")
    monkeypatch.setattr(kilit, "TAHMIN_DOSYASI", tmp_path / "tahmin.json")
    monkeypatch.setattr(kilit, "DENETIM_KLASORU", tmp_path)
    kilit.tahminleri_sakla([BINA], [VERISIZ])
    return tmp_path


def _kayitlar(tmp_path):
    return json.loads((tmp_path / kilit.DENETIM_ADI).read_text(encoding="utf-8"))["kayitlar"]


def test_kilit_kapaliyken_bos_ve_reddedilen_okuma_kaydedilir(gecici_depo):
    assert kilit.binalari_oku("AFAD", "deneme", simdi=T0) == {"binalar": [], "verisiz_binalar": []}
    assert [k["islem"] for k in _kayitlar(gecici_depo)] == ["okuma_reddedildi"]


def test_afet_ilani_kilidi_acar_ve_her_okuma_kaydedilir(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    t = kilit.binalari_oku("AFAD", "Arama kurtarma", simdi=T0 + timedelta(minutes=1))
    assert t["binalar"] == [BINA] and t["verisiz_binalar"] == [VERISIZ]
    kilit.binalari_oku("AFAD", "Tek bina", bina_id="B001", simdi=T0 + timedelta(minutes=2))
    islemler = [(k["islem"], k["bina_id"]) for k in _kayitlar(gecici_depo)]
    assert islemler == [("kilit_acildi", None), ("okuma", None), ("okuma", "B001")]


def test_kilit_suresi_dolunca_kendiliginden_kapanir(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    sonra = T0 + timedelta(minutes=config.KILIT_SURESI_DK)
    assert kilit.binalari_oku("AFAD", "geç okuma", simdi=sonra)["binalar"] == []
    kilit.acik_mi(simdi=sonra + timedelta(minutes=5))          # ikinci kez kapanış kaydı düşmemeli
    islemler = [k["islem"] for k in _kayitlar(gecici_depo)]
    assert islemler == ["kilit_acildi", "kilit_kapandi", "okuma_reddedildi"]


def test_elle_kapatma(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.kilidi_kapat("AFAD", "Tatbikat bitti", simdi=T0 + timedelta(minutes=3))
    assert not kilit.acik_mi(simdi=T0 + timedelta(minutes=4))


def test_kayit_sadece_ekleme_ve_zincir(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma", simdi=T0)
    once = _kayitlar(gecici_depo)
    kilit.binalari_oku("AFAD", "okuma 2", simdi=T0)
    sonra = _kayitlar(gecici_depo)
    assert sonra[:len(once)] == once and len(sonra) == len(once) + 1
    assert kilit.kaydi_dogrula()
    dogrula(kilit.DENETIM_ADI, json.loads((gecici_depo / kilit.DENETIM_ADI).read_text(encoding="utf-8")))


@pytest.mark.parametrize("bozma", ["sil", "degistir"])
def test_kurcalanan_kayit_yakalanir(gecici_depo, bozma):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma 2", simdi=T0)
    yol = gecici_depo / kilit.DENETIM_ADI
    d = json.loads(yol.read_text(encoding="utf-8"))
    if bozma == "sil":
        del d["kayitlar"][1]
    else:
        d["kayitlar"][1]["kim"] = "bilinmeyen"
    yol.write_text(json.dumps(d), encoding="utf-8")
    assert not kilit.kaydi_dogrula()


def test_kim_ve_gerekce_zorunlu():
    with pytest.raises(ValueError):
        kilit.afet_ilan_et("", "Afet ilanı")
    with pytest.raises(ValueError):
        kilit.binalari_oku("AFAD", "")


def test_kayitlarda_silme_fonksiyonu_yok():
    assert not [a for a in dir(kilit) if any(s in a.lower() for s in ("sil", "temizle", "delete", "remove"))]

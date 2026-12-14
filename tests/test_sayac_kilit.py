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
    monkeypatch.setattr(kilit, "BINALAR_KLASORU", tmp_path)
    monkeypatch.setattr(kilit, "CAPA_DOSYASI", tmp_path / "capa.json")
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


def _yayinlanmis_dosya(tmp_path):
    """Kilit açıkken run'ın yazdığı gibi dolu bir binalar.json."""
    dolu = {"meta": {"uretici": "rol2", "zaman": "2026-12-14T03:06:00", "sentetik": True,
                     "afet_ilani": True, "kilit_bitis": "2026-12-14T05:05:00"},
            "binalar": [BINA], "verisiz_binalar": [VERISIZ]}
    (tmp_path / kilit.BINALAR_ADI).write_text(json.dumps(dolu), encoding="utf-8")


def _binalar(tmp_path):
    return json.loads((tmp_path / kilit.BINALAR_ADI).read_text(encoding="utf-8"))


def test_sure_dolunca_binalar_json_kendiliginden_bosalir(gecici_depo):
    # #10: hiçbir komut çalıştırılmadan, sadece arayüzün acik_mi() yoklamasıyla
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    _yayinlanmis_dosya(gecici_depo)
    assert kilit.acik_mi(simdi=T0 + timedelta(minutes=config.KILIT_SURESI_DK - 1))
    assert _binalar(gecici_depo)["binalar"] == [BINA]          # süre dolmadan dokunulmaz

    assert not kilit.acik_mi(simdi=T0 + timedelta(minutes=config.KILIT_SURESI_DK, seconds=1))
    d = _binalar(gecici_depo)
    assert d["binalar"] == [] and d["verisiz_binalar"] == [] and d["meta"]["afet_ilani"] is False
    dogrula(kilit.BINALAR_ADI, d)


def test_elle_kapatinca_binalar_json_bosalir(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    _yayinlanmis_dosya(gecici_depo)
    kilit.kilidi_kapat("AFAD", "Demo bitti", simdi=T0 + timedelta(minutes=5))
    assert _binalar(gecici_depo)["binalar"] == []


def test_afet_izleyicisi_sure_dolunca_bosaltir(gecici_depo, monkeypatch):
    # run --afet'in açık kalan izleyicisi: süre dolmuşsa döngüden çıkıp dosyayı boşaltmış olmalı
    from modules.sayac import run

    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=datetime.now() - timedelta(minutes=config.KILIT_SURESI_DK + 1))
    _yayinlanmis_dosya(gecici_depo)
    yayinlar = []
    monkeypatch.setattr(run, "yayinla", lambda: yayinlar.append(1))
    monkeypatch.setattr(run.time, "sleep", lambda _: pytest.fail("süre dolmuşken beklememeli"))
    run.izle()
    assert _binalar(gecici_depo)["binalar"] == [] and yayinlar == [1]


def _yeniden_zincirle(kayitlar):
    onceki = kilit._BASLANGIC_OZETI
    for k in kayitlar:
        k["ozet"] = kilit._ozet(onceki, k)
        onceki = k["ozet"]
    return kayitlar


def test_zinciri_bastan_hesaplayan_silme_capayla_yakalanir(gecici_depo):
    # #11: Ayaz'ın senaryosu — kaydı sil, özetleri baştan hesapla
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma 2", simdi=T0)
    yol = gecici_depo / kilit.DENETIM_ADI
    d = json.loads(yol.read_text(encoding="utf-8"))
    del d["kayitlar"][1]
    d["kayitlar"] = _yeniden_zincirle(d["kayitlar"])
    yol.write_text(json.dumps(d), encoding="utf-8")
    r = kilit.dogrulama_raporu()
    assert r["zincir"] is True and r["capa"] == "uyumsuz"
    assert not kilit.kaydi_dogrula()


def test_capayi_silmek_kurcalamayi_gizlemez(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.CAPA_DOSYASI.unlink()
    assert kilit.dogrulama_raporu()["capa"] == "yok"
    assert not kilit.kaydi_dogrula()


def test_bos_kayit_gecerli(gecici_depo):
    assert kilit.kaydi_dogrula()


def test_afet_komutu_terminali_tutmaz(gecici_depo, monkeypatch):
    # README'deki sıra (sayaç --afet -> toplanma -> arayüz) çalışabilsin: --afet hemen dönmeli,
    # kilidi izleme işi arka plandaki ayrı bir sürece verilmeli (#10 korunur).
    import sys

    from modules.sayac import run

    monkeypatch.setattr(run, "yayinla", lambda: None)
    monkeypatch.setattr(run, "izle", lambda: pytest.fail("--afet ön planda beklememeli"))
    monkeypatch.setattr(run, "IZLEYICI_GUNLUGU", gecici_depo / "izleyici.log")
    baslatilan = []

    class SahteSurec:
        pid = 4242

        def __init__(self, komut, **_):
            baslatilan.append(komut)

    monkeypatch.setattr(run.subprocess, "Popen", SahteSurec)
    monkeypatch.setattr(sys, "argv", ["run", "--afet"])
    run.main()
    assert kilit.acik_mi()
    assert len(baslatilan) == 1 and baslatilan[0][-2:] == ["--izle", "--yayinlamadan"]


def test_izleyicisiz_secenegi(gecici_depo, monkeypatch):
    import sys

    from modules.sayac import run

    monkeypatch.setattr(run, "yayinla", lambda: None)
    monkeypatch.setattr(run, "arka_planda_izle", lambda: pytest.fail("izleyici başlamamalı"))
    monkeypatch.setattr(sys, "argv", ["run", "--afet", "--izleyicisiz"])
    run.main()


# --- #30: silmeden sonraki ilk yazma silmeyi gizlememeli --------------------------------
def _islemler(tmp_path):
    return [k["islem"] for k in _kayitlar(tmp_path)]


def test_kayit_dosyasi_silinip_yeni_kayit_yazilinca_kurcalama_tespit(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma", simdi=T0)
    (gecici_depo / kilit.DENETIM_ADI).unlink()
    kilit.binalari_oku("AFAD", "okuma 2", simdi=T0)
    assert _islemler(gecici_depo) == ["kurcalama_tespit", "okuma"]
    tespit = _kayitlar(gecici_depo)[0]
    assert tespit["kim"] == "sistem" and tespit["eski_kayit_sayisi"] == 2 and tespit["yeni_kayit_sayisi"] == 0
    assert not kilit.kaydi_dogrula()
    assert kilit.dogrulama_raporu()["kurcalama"] == 1


def test_son_kayitlar_kesilip_yeni_kayit_yazilinca_kurcalama_tespit(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    for n in range(3):
        kilit.binalari_oku("AFAD", f"okuma {n}", simdi=T0)
    yol = gecici_depo / kilit.DENETIM_ADI
    d = json.loads(yol.read_text(encoding="utf-8"))
    d["kayitlar"] = d["kayitlar"][:2]                      # kalan zincir hâlâ geçerli
    yol.write_text(json.dumps(d), encoding="utf-8")
    kilit.binalari_oku("AFAD", "sonraki", simdi=T0)
    assert _islemler(gecici_depo)[-2:] == ["kurcalama_tespit", "okuma"]
    assert not kilit.kaydi_dogrula()


def test_kurcalama_tespiti_sonraki_yazmalarla_kaybolmaz(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    (gecici_depo / kilit.DENETIM_ADI).unlink()
    for n in range(3):
        kilit.binalari_oku("AFAD", f"okuma {n}", simdi=T0)
    r = kilit.dogrulama_raporu()
    assert r["capa"] == "uyumlu" and r["kurcalama"] == 1    # çapa güncel ama tespit kalıcı
    assert not kilit.kaydi_dogrula()
    assert _islemler(gecici_depo).count("kurcalama_tespit") == 1


def test_sifirla_bilincli_temiz_baslangic_kurcalama_sayilmaz(gecici_depo):
    kilit.afet_ilan_et("AFAD", "Afet ilanı", simdi=T0)
    kilit.binalari_oku("AFAD", "okuma", simdi=T0)
    tasinan = kilit.sifirla(gecici_depo / "arsiv")
    assert len(tasinan) == 2 and all(p.exists() for p in tasinan)   # silinmedi, arşivde
    kilit.afet_ilan_et("AFAD", "Yeni tatbikat", simdi=T0)
    assert _islemler(gecici_depo) == ["kilit_acildi"]
    assert kilit.kaydi_dogrula() and kilit.dogrulama_raporu()["kurcalama"] == 0


# --- #49: bina durumu bildirimi -----------------------------------------------------------
def test_yikik_bildirilen_bina_en_ustte_saglam_en_altta(gecici_depo):
    binalar = [{"bina_id": "B1"}, {"bina_id": "B2"}, {"bina_id": "B3"}]
    kilit.bina_durumu_bildir("B3", "yikik", "AKUT ekip 3", "telsiz", simdi=T0)
    kilit.bina_durumu_bildir("B1", "saglam", "AKUT ekip 3", "telsiz", simdi=T0)
    sira = kilit.oncelik_sirala(binalar)
    assert [b["bina_id"] for b in sira] == ["B3", "B2", "B1"]
    assert [b["durum"] for b in sira] == ["yikik", None, "saglam"]


def test_son_bildirim_gecerli_ve_ekleme_yalnizca(gecici_depo):
    kilit.bina_durumu_bildir("B1", "yikik", "ekip", "ilk", simdi=T0)
    kilit.bina_durumu_bildir("B1", "saglam", "ekip", "düzeltme", simdi=T0 + timedelta(minutes=5))
    assert kilit.bina_durumlari()["B1"]["durum"] == "saglam"
    d = json.loads((gecici_depo / kilit.BINA_DURUMU_ADI).read_text(encoding="utf-8"))
    assert len(d["bildirimler"]) == 2                      # eski bildirim silinmedi
    dogrula(kilit.BINA_DURUMU_ADI, d)


def test_bildirim_denetim_kaydina_duser_ve_kilit_kapaliyken_de_yapilir(gecici_depo):
    assert not kilit.acik_mi(simdi=T0)
    kilit.bina_durumu_bildir("B7", "yikik", "AKUT ekip 3", "telsiz", simdi=T0)
    k = _kayitlar(gecici_depo)[-1]
    assert (k["islem"], k["bina_id"], k["durum"]) == ("bina_durumu_bildirildi", "B7", "yikik")
    assert kilit.kaydi_dogrula()


def test_gecersiz_bildirim_reddedilir(gecici_depo):
    with pytest.raises(ValueError):
        kilit.bina_durumu_bildir("B1", "hasarli", "ekip", "telsiz")
    with pytest.raises(ValueError):
        kilit.bina_durumu_bildir("B1", "yikik", "", "telsiz")

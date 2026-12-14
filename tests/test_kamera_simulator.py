"""Kamera simülatörü (CLAUDE.md 4.10, 7.1, 7.5 adım 3; #61). cv2/numpy gerekmez."""
import json

import pytest

import config
from modules.kamera import simulator as sim
from modules.ortak import io
from modules.ortak.schemas import dogrula

ALANLAR = {"bina_id", "iceride", "giren_toplam", "cikan_toplam", "son_sifirlama", "gecis_sifirlamadan_beri",
           "hata", "guncelleme"}


@pytest.fixture
def binalar():
    with open(io.MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    return veri["binalar"] + veri["verisiz_binalar"]


def _cok_bina(n=1000):
    return [{"bina_id": f"X{i:04d}", "daire_sayisi": 1 + i % 20} for i in range(n)]


def test_cikti_sozlesmeye_uyar_ve_simulasyon_isaretli(binalar):
    veri = sim.uret(binalar)
    dogrula("bina_kamera.json", veri)
    assert veri["meta"]["kaynak"] == "simulasyon" and veri["meta"]["sentetik"] is True


def test_dosya_kilitli_alana_yazilir_data_shareda_yazilmaz(monkeypatch):
    yazilan = []
    monkeypatch.setattr(sim, "yaz_json", lambda ad, veri, klasor=io.SHARED_DIR: yazilan.append((ad, klasor, veri)))
    sim.main([])
    assert len(yazilan) == 1
    ad, klasor, veri = yazilan[0]
    assert (ad, klasor) == ("bina_kamera.json", io.CACHE_DIR)
    assert klasor != io.SHARED_DIR
    dogrula("bina_kamera.json", veri)


def test_gecmis_tutulmaz_bina_basina_tek_son_deger(binalar):
    veri = sim.uret(binalar)
    kimlikler = [x["bina_id"] for x in veri["binalar"]]
    assert len(kimlikler) == len(set(kimlikler)), "her bina en fazla bir kez"
    for x in veri["binalar"]:
        assert set(x) == ALANLAR, "geçmiş, tek tek geçiş saati ya da başka alan yok"
    assert set(veri) == {"meta", "binalar"}


def test_ayni_tohum_ayni_sonuc_farkli_tohum_farkli(binalar):
    assert sim.uret(binalar, tohum=7) == sim.uret(binalar, tohum=7)
    assert sim.uret(binalar, tohum=7)["binalar"] != sim.uret(binalar, tohum=8)["binalar"]


def test_iceride_sifirin_altina_inmez():
    # Çok kötü bir kamera (yarısını kaçırır, çok fazladan sayar) bile eksi sayı üretmez.
    veri = sim.uret(_cok_bina(), duyarlilik=0.5, kesinlik=0.6)
    assert all(x["iceride"] >= 0 for x in veri["binalar"])


def test_her_binaya_otomatik_kamerali_oran_configten():
    veri = sim.uret(_cok_bina())
    oran = len(veri["binalar"]) / 1000
    assert abs(oran - config.SIM_KAMERALI_BINA_ORANI) < 0.06
    assert {x["bina_id"] for x in veri["binalar"]} <= {b["bina_id"] for b in _cok_bina()}


def test_gurultusuz_kamera_gercek_sayiyi_verir(binalar):
    gercek = {b["bina_id"]: 7 + i for i, b in enumerate(binalar)}
    veri = sim.uret(binalar, gercek=gercek, duyarlilik=1.0, kesinlik=1.0)
    assert veri["binalar"], "en az bir kameralı bina"
    for x in veri["binalar"]:
        assert x["iceride"] == gercek[x["bina_id"]]


def test_gurultu_sayimi_gercekten_saptirir():
    binalar = _cok_bina(300)
    gercek = {b["bina_id"]: 10 for b in binalar}
    veri = sim.uret(binalar, gercek=gercek)
    farkli = sum(x["iceride"] != 10 for x in veri["binalar"])
    assert farkli > 0, "hata oranları sayımı bozmalı"
    assert all(x["gecis_sifirlamadan_beri"] == x["giren_toplam"] + x["cikan_toplam"] for x in veri["binalar"])


def test_zamanlar_deprem_anina_gore(binalar):
    deprem = config.DEPREM_ZAMANI
    for x in sim.uret(binalar)["binalar"]:
        assert x["son_sifirlama"] < x["guncelleme"] <= deprem
        assert x["hata"] is None


BOS_BINALAR = {"meta": {"uretici": "rol2", "zaman": "x", "afet_ilani": False}, "binalar": [], "verisiz_binalar": []}


def _bina_kaydi(tmp_path):
    yol = tmp_path / "binalar.csv"
    yol.write_text("bina_id,mahalle,lat,lon,daire_sayisi,veri_eksik_neden,son_okuma_zamani,taban_alani_m2\n"
                   "B001,Kızılay,39.7,39.4,14,,2026-12-14T02:39:00,417.0\n"
                   "B040,Hocabey,39.7,39.4,6,abonelik_yok,,120.0\n", encoding="utf-8")
    return yol


def test_normal_gunde_bina_listesi_sayacin_kaydindan(monkeypatch, tmp_path):
    # Akışta kamera simülatörü afet ilanından önce çalışır: binalar.json boş. Kimlikler sayaçla aynı olmalı.
    monkeypatch.setattr(sim, "oku_json", lambda ad: (BOS_BINALAR, "shared"))
    monkeypatch.setattr(sim, "SAYAC_BINA_KAYDI", _bina_kaydi(tmp_path))
    liste, kaynak = sim.bina_listesi()
    assert kaynak == "sayacın bina kaydı"
    assert [(b["bina_id"], b["daire_sayisi"]) for b in liste] == [("B001", 14), ("B040", 6)]


def test_afet_ilaninda_binalar_json_oncelikli(monkeypatch, tmp_path):
    dolu = {"meta": {"uretici": "rol2", "zaman": "x", "afet_ilani": True},
            "binalar": [{"bina_id": "B007", "daire_sayisi": 8}], "verisiz_binalar": []}
    monkeypatch.setattr(sim, "oku_json", lambda ad: (dolu, "shared"))
    monkeypatch.setattr(sim, "SAYAC_BINA_KAYDI", _bina_kaydi(tmp_path))
    liste, kaynak = sim.bina_listesi()
    assert [b["bina_id"] for b in liste] == ["B007"] and kaynak.startswith("binalar.json")


def test_sayac_hic_calismadiysa_mocka_duser(monkeypatch, tmp_path):
    monkeypatch.setattr(sim, "oku_json", lambda ad: (BOS_BINALAR, "shared"))
    monkeypatch.setattr(sim, "SAYAC_BINA_KAYDI", tmp_path / "yok.csv")
    liste, kaynak = sim.bina_listesi()
    assert len(liste) > 0 and kaynak.startswith("mock")


def test_bozuk_bina_kaydi_mocka_duser(monkeypatch, tmp_path):
    bozuk = tmp_path / "binalar.csv"
    bozuk.write_text("bina_id,mahalle\nB001,Kızılay\n", encoding="utf-8")  # daire_sayisi yok
    monkeypatch.setattr(sim, "oku_json", lambda ad: (BOS_BINALAR, "shared"))
    monkeypatch.setattr(sim, "SAYAC_BINA_KAYDI", bozuk)
    assert sim.bina_listesi()[1].startswith("mock")


def test_sayac_bina_kaydi_yolu_sayac_moduluyle_ayni():
    pytest.importorskip("pandas")
    from modules.sayac import veri
    assert sim.SAYAC_BINA_KAYDI == veri.CIKTI_DIR / "binalar.csv"


def test_tablo_sadece_goster_ile(monkeypatch, capsys, binalar):
    monkeypatch.setattr(sim, "yaz_json", lambda ad, veri, klasor=None: klasor / ad)
    sim.main([])
    assert "SİMÜLASYON (sahte veri)" not in capsys.readouterr().out
    sim.main(["--goster"])
    cikti = capsys.readouterr().out
    assert "SİMÜLASYON (sahte veri)" in cikti and "kamera yok" in cikti


def test_tablo_her_binayi_gosterir(binalar):
    veri = sim.uret(binalar)
    metin = sim.tablo_metni(veri, binalar)
    for b in binalar:
        assert b["bina_id"] in metin

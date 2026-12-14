"""#9: kameranın saydığı merkezin kimliği merkezler.json'dan ("kamera": true) gelir, koda gömülmez.

numpy/cv2 gerektirmez; CI'da da çalışır.
"""
from __future__ import annotations

import json

import pytest

import config
from modules.kamera import run


def _merkezler(monkeypatch, merkezler, kaynak="shared"):
    monkeypatch.setattr(run, "oku_json", lambda ad: ({"meta": {}, "merkezler": merkezler}, kaynak))


OSM = [
    {"merkez_id": "M01", "kamera": True, "ad": "Atatürk İlkokulu"},
    {"merkez_id": "M02", "ad": "Merkez Camii"},
]


def test_kamera_isaretli_merkez_secilir(monkeypatch):
    # Toplanma kimlikleri yeniden dağıtsa da kamera binası işaretiyle bulunur
    _merkezler(monkeypatch, [{"merkez_id": "M01", "ad": "Uzak Okul"}, {"merkez_id": "M07", "kamera": True, "ad": "X"}])
    merkez_id, nereden = run.kamera_merkezi()
    assert merkez_id == "M07"
    assert '"kamera": true' in nereden and "X" in nereden


def test_elle_verilen_merkez_onceliklidir(monkeypatch):
    _merkezler(monkeypatch, OSM)
    assert run.kamera_merkezi("M02") == ("M02", "--merkez, Merkez Camii")


def test_isaret_yoksa_varsayilan_m01(monkeypatch):
    _merkezler(monkeypatch, [{"merkez_id": "M01", "ad": "Örnek İlkokulu"}], kaynak="mock")
    merkez_id, nereden = run.kamera_merkezi()
    assert merkez_id == run.VARSAYILAN_MERKEZ == "M01"
    assert "varsayılan" in nereden


def test_varsayilan_kimlik_config_ten_gelir():
    # #9: kimlik koda gömülmez, tek yerde (config.KAMERA_MERKEZ_ID); toplanma da aynı sabiti kullanır
    assert run.VARSAYILAN_MERKEZ == config.KAMERA_MERKEZ_ID


def test_merkezlerde_olmayan_kimlik_uyarir(monkeypatch, capsys):
    _merkezler(monkeypatch, OSM)
    assert run.kamera_merkezi("M99")[0] == "M99"
    cikti = capsys.readouterr().out
    assert "M99" in cikti and "haritada görünmez" in cikti


def test_birden_fazla_isaretli_merkezde_ilki_ve_uyari(monkeypatch, capsys):
    _merkezler(monkeypatch, [{"merkez_id": "M03", "kamera": True}, {"merkez_id": "M05", "kamera": True}])
    assert run.kamera_merkezi()[0] == "M03"
    assert "2 merkez kamera işaretli" in capsys.readouterr().out


@pytest.mark.parametrize("hata", [FileNotFoundError("yok"), json.JSONDecodeError("bozuk", "", 0)])
def test_merkezler_okunamazsa_cokmez(monkeypatch, capsys, hata):
    def oku(ad):
        raise hata

    monkeypatch.setattr(run, "oku_json", oku)
    merkez_id, nereden = run.kamera_merkezi()
    assert merkez_id == "M01" and "varsayılan" in nereden
    assert "okunamadı" in capsys.readouterr().out


def test_gercek_mock_dosyasiyla_m01():
    # data/mock/merkezler.json'da işaret yok; data/shared/ varsa onun içeriğine bağlı olmasın diye sadece tür bakılır
    merkez_id, nereden = run.kamera_merkezi()
    assert isinstance(merkez_id, str) and merkez_id.startswith("M") and nereden


def test_argparse_varsayilani_kimlik_gommez():
    assert run._argumanlar([]).merkez is None

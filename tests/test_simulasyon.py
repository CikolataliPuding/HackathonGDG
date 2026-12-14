"""Rol 4 — sayaç simülatörü ve 'Deprem simüle et' akışı (CLAUDE.md 7.5)."""
import json

import pytest

pytest.importorskip("pandas")
pytest.importorskip("sklearn")

from modules.simulasyon import calistir, sayac_sim  # noqa: E402


@pytest.fixture
def gecici_sim(tmp_path, monkeypatch):
    monkeypatch.setattr(sayac_sim, "SIM_DIR", tmp_path / "sim")
    monkeypatch.setattr(sayac_sim, "SAYAC_DIR", tmp_path / "sim" / "sayac")
    return tmp_path / "sim"


def test_ayni_tohum_ayni_sonuc(gecici_sim):
    a = sayac_sim.calistir(7)
    ilk = (gecici_sim / "gercek_kisi.json").read_text(encoding="utf-8")
    b = sayac_sim.calistir(7)
    assert a == b
    ikinci = (gecici_sim / "gercek_kisi.json").read_text(encoding="utf-8")
    assert json.loads(ilk)["binalar"] == json.loads(ikinci)["binalar"]


def test_gercek_kisi_bina_duzeyinde_ve_paylasilmaz(gecici_sim):
    sayac_sim.calistir(7)
    d = json.loads((gecici_sim / "gercek_kisi.json").read_text(encoding="utf-8"))
    assert d["meta"]["sentetik"] is True and d["meta"]["kaynak"] == "simulasyon"
    for b in d["binalar"]:
        assert set(b) == {"bina_id", "kisi", "aktif_hane", "daire_sayisi"}   # daire düzeyi yok
        assert 0 <= b["aktif_hane"] <= b["daire_sayisi"]
    from modules.ortak import io
    assert "gercek_kisi.json" not in io.DOSYALAR


def test_akis_sirasi_ve_kamera_atlanmasi(monkeypatch):
    monkeypatch.setattr(calistir.importlib.util, "find_spec", lambda ad: None)
    adlar = [ad for ad, _ in calistir._adimlar(1, "test")]
    assert adlar[0].startswith("Deprem") and adlar[1] == "Sayaç simülatörü"
    assert "Kamera simülatörü" not in adlar
    assert adlar.index("Afet ilanı + sayaç modeli") < adlar.index("Toplanma ve atama") < adlar.index("İhtiyaç hesabı")


def test_akis_kamera_varsa_sayactan_sonra(monkeypatch):
    monkeypatch.setattr(calistir.importlib.util, "find_spec", lambda ad: object())
    adlar = [ad for ad, _ in calistir._adimlar(1, "test")]
    assert adlar.index("Sayaç simülatörü") < adlar.index("Kamera simülatörü") < adlar.index("Afet ilanı + sayaç modeli")

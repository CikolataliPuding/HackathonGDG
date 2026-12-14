"""Issue #48: Kandilli deprem verisi. Ağ gerektirmez; CI'da çalışır.

ORNEK, KRDAE son depremler sayfasının (config.KANDILLI_URL) 14 Aralık 2026'da görülen gerçek biçiminden
alınmış başlık ve satırlardır.
"""
import json

import pytest

import config
from modules.ortak.io import MOCK_DIR
from modules.ortak.schemas import dogrula
from modules.toplanma import kandilli

ORNEK = """<HTML><BODY><pre>
..................TÜRKİYE VE YAKIN ÇEVRESİNDEKİ SON DEPREMLER....................
                                                        Büyüklük
Tarih      Saat      Enlem(N)  Boylam(E) Derinlik(km)  MD   ML   Mw    Yer                                             Çözüm Niteliği
---------- --------  --------  -------   ----------    ------------    --------------                                  --------------
2026.12.12 08:50:30  39.8333   39.0043        5.0      -.-  2.0  -.-   KEDEK-KEMAH (ERZINCAN)                            İlksel
2026.12.10 15:24:39  39.5568   38.6042        6.8      -.-  3.0  3.0   BOYALIK-ILIC (ERZINCAN)                           İlksel
2026.12.10 03:17:26  35.5452   23.8330        7.2      -.-  4.0  4.2   GIRIT ADASI (AKDENIZ)                             İlksel
2026.12.09 14:48:57  37.9588   28.8225        5.5      -.-  3.1  3.1   KIZILDERE-BUHARKENT (AYDIN)                       REVIZE01   (2026.12.09 14:48:57)
</pre></BODY></HTML>"""  # noqa: E501  (gerçek sabit genişlikli satırlar, kısaltılmaz)


@pytest.fixture(autouse=True)
def _izole(monkeypatch, tmp_path):
    from modules.ortak import io

    monkeypatch.setattr(io, "SHARED_DIR", tmp_path / "shared")


def _olay(buyukluk, lat=config.MERKEZ_LAT, lon=config.MERKEZ_LON, zaman="2026-12-14T03:00:00"):
    return {"zaman": zaman, "buyukluk": buyukluk, "derinlik_km": 10.0, "lat": lat, "lon": lon, "yer": "TEST"}


# --- ayrıştırma (gerçek biçim) ----------------------------------------------------------
def test_baslik_atlanir_veri_satirlari_okunur():
    olaylar = kandilli.ayristir(ORNEK)
    assert len(olaylar) == 4
    kemah = olaylar[0]
    assert kemah == {
        "zaman": "2026-12-12T08:50:30", "buyukluk": 2.0, "buyukluk_turu": "ML", "derinlik_km": 5.0,
        "lat": 39.8333, "lon": 39.0043, "yer": "KEDEK-KEMAH (ERZINCAN)", "cozum_niteligi": "İlksel",
        "kaynak_kimligi": "KRDAE 2026.12.12 08:50:30",
    }


def test_mw_varsa_once_mw():
    ilic = kandilli.ayristir(ORNEK)[1]
    assert (ilic["buyukluk"], ilic["buyukluk_turu"]) == (3.0, "Mw")
    assert kandilli.ayristir(ORNEK)[2]["buyukluk"] == 4.2  # ML 4.0, Mw 4.2 -> Mw


def test_yer_adinda_bosluk_ve_revize_nitelik():
    olaylar = kandilli.ayristir(ORNEK)
    assert olaylar[2]["yer"] == "GIRIT ADASI (AKDENIZ)"
    assert olaylar[3]["cozum_niteligi"].startswith("REVIZE01")
    assert olaylar[3]["yer"] == "KIZILDERE-BUHARKENT (AYDIN)"


def test_pre_olmadan_duz_metin_ve_bozuk_satir():
    duz = ORNEK.split("<pre>")[1].split("</pre>")[0]
    assert len(kandilli.ayristir(duz)) == 4
    buyukluksuz = "2026.12.12 08:50:30  39.8 39.0 5.0 -.- -.- -.- YER  İlksel"
    assert kandilli.satiri_ayristir(buyukluksuz) is None
    assert kandilli.ayristir("sayfa değişti") == []


# --- etki alanı ve öneri ------------------------------------------------------------------
def test_etki_yaricapi():
    assert kandilli.etki_yaricapi_km(6.8) == pytest.approx(29.6, abs=0.1)
    assert kandilli.etki_yaricapi_km(4.0) == config.ETKI_YARICAPI_MIN_KM  # küçük depremde alt sınır
    assert kandilli.etki_yaricapi_km(7.5) > kandilli.etki_yaricapi_km(6.8)


def test_gercek_kemah_olayi_demo_bolgesi_disinda():
    kemah = kandilli.ayristir(ORNEK)[0]  # ~42 km uzakta, M2.0 -> yarıçap 10 km
    veri = kandilli.deprem_dosyasi(kemah, "kandilli")
    assert veri["demo_bolgesinde"] is False and veri["afet_ilani_onerisi"] is False
    assert veri["etkilenen_mahalleler"] == [] and "demo bölgesi dışında" in veri["aciklama"]
    dogrula("deprem.json", veri)


def test_merkezde_buyuk_deprem_afet_onerisi():
    veri = kandilli.deprem_dosyasi(_olay(6.8), "elle")
    assert veri["afet_ilani_onerisi"] is True and veri["demo_bolgesinde"] is True
    assert "Kızılay" in veri["etkilenen_mahalleler"]
    assert "ÖNERİLİR" in veri["aciklama"] and "görevlide" in veri["aciklama"]


def test_esik_altinda_oneri_yok():
    veri = kandilli.deprem_dosyasi(_olay(config.DEPREM_ALARM_ESIGI - 0.5), "elle")
    assert veri["demo_bolgesinde"] is True and veri["afet_ilani_onerisi"] is False
    assert "eşiğin" in veri["aciklama"]


def test_en_ilgili_olay_bolgeyi_etkileyen_en_buyuk():
    uzak_buyuk = _olay(7.2, lat=35.5, lon=23.8)
    yakin_kucuk = _olay(5.1)
    yakin_buyuk = _olay(6.0, zaman="2026-12-14T02:00:00")
    assert kandilli.en_ilgili_olay([uzak_buyuk, yakin_kucuk, yakin_buyuk]) is yakin_buyuk
    assert kandilli.en_ilgili_olay([uzak_buyuk]) is uzak_buyuk  # hiçbiri etkilemiyorsa en büyük
    assert kandilli.en_ilgili_olay([]) is None


# --- yedekler -------------------------------------------------------------------------------
def test_cekim_basarisizsa_mocka_duser(monkeypatch):
    yazilan = {}
    monkeypatch.setattr(kandilli, "son_depremler", lambda: None)
    monkeypatch.setattr(kandilli, "yaz_json", lambda ad, veri: yazilan.setdefault(ad, veri))
    veri = kandilli.main()
    assert veri["meta"]["kaynak"] == "mock" and veri["meta"]["sentetik"] is True
    assert yazilan["deprem.json"] is veri


def test_ag_hatasinda_none(monkeypatch):
    requests = pytest.importorskip("requests")

    def patla(*a, **k):
        raise requests.ConnectionError("internet yok")

    monkeypatch.setattr(requests, "get", patla)
    assert kandilli.son_depremler() is None


def test_kandilliden_gelirse_kaynak_kandilli(monkeypatch):
    monkeypatch.setattr(kandilli, "son_depremler", lambda: kandilli.ayristir(ORNEK))
    monkeypatch.setattr(kandilli, "yaz_json", lambda ad, veri: None)
    veri = kandilli.main()
    assert veri["meta"]["kaynak"] == "kandilli" and veri["meta"]["sentetik"] is False


def test_elle_giris(monkeypatch):
    monkeypatch.setattr(kandilli, "yaz_json", lambda ad, veri: None)
    veri = kandilli.main(elle={"buyukluk": 6.8, "lat": 39.75, "lon": 39.50})
    assert veri["meta"]["kaynak"] == "elle" and veri["meta"]["sentetik"] is True
    assert veri["olay"]["zaman"] == config.DEPREM_ZAMANI and veri["afet_ilani_onerisi"] is True


# --- sözleşme ---------------------------------------------------------------------------------
def test_mock_sozlesmeye_uyar_ve_demo_saatiyle_uyumlu():
    veri = json.loads((MOCK_DIR / "deprem.json").read_text(encoding="utf-8"))
    dogrula("deprem.json", veri)
    assert veri["meta"]["sentetik"] is True and veri["meta"]["kaynak"] == "mock"
    assert veri["olay"]["zaman"] == config.DEPREM_ZAMANI
    assert veri["afet_ilani_onerisi"] is True


def test_sema_sentetik_olmayan_mocku_reddeder():
    veri = json.loads((MOCK_DIR / "deprem.json").read_text(encoding="utf-8"))
    veri["meta"]["sentetik"] = False
    with pytest.raises(ValueError):
        dogrula("deprem.json", veri)

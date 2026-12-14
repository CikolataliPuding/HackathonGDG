"""Rol 3 toplanma modülü testleri. CI'da osmnx/geopandas yok; onlara bağlı testler atlanır."""
import pytest

import config
from modules.ortak.schemas import dogrula
from modules.toplanma import atama, osm, risk, sabitler, zemin


# --- zemin -------------------------------------------------------------------
def test_ad_normalizasyonu_turkce_harfler():
    assert zemin.normalize_ad("İnönü Mahallesi") == zemin.normalize_ad("inönü")
    assert zemin.normalize_ad("KIZILAY") == "kızılay"


def test_yuksek_duyarli_mahalle():
    z = zemin.zemin_bilgisi("Kızılay Mahallesi")
    assert z["zemin_duyarliligi"] == "yuksek"
    assert z["hasar_olasiligi"] == pytest.approx(config.TABAN_HASAR_OLASILIGI)


def test_listede_olmayan_mahalle_orta():
    z = zemin.zemin_bilgisi("Bilinmeyen")
    assert z["zemin_duyarliligi"] == "orta"
    assert z["hasar_olasiligi"] == pytest.approx(config.TABAN_HASAR_OLASILIGI * config.ZEMIN_AGIRLIGI["orta"])


# --- risk --------------------------------------------------------------------
def test_ruzgar_sogugu_bilinen_deger():
    # Kanada/ABD tablosu: -15 °C, 20 km/sa -> yaklaşık -24 °C
    assert risk.ruzgar_sogugu_c(-15, 20) == pytest.approx(-24.3, abs=0.2)


def test_ruzgar_sogugu_tanim_disi():
    assert risk.ruzgar_sogugu_c(15, 20) == 15
    assert risk.ruzgar_sogugu_c(-5, 2) == -5


def test_soguk_arttikca_puan_artar():
    sicak = risk.risk_puani(-5, 0.1, 0.35, 0.35)
    soguk = risk.risk_puani(-30, 0.1, 0.35, 0.35)
    assert soguk > sicak


def test_kademe_esikleri():
    assert risk.kademe(sabitler.KRITIK_ESIK) == "Kritik"
    assert risk.kademe(sabitler.YUKSEK_ESIK) == "Yüksek"
    assert risk.kademe(0.0) == "Orta"


# --- atama -------------------------------------------------------------------
def _merkez(mid, lat, lon, kapasite):
    return {"merkez_id": mid, "ad": mid, "tur": "okul", "lat": lat, "lon": lon, "kapasite": kapasite}


def _mahalle(ad, kademe, ihtiyac, lat=39.75, lon=39.49, puan=0.5):
    return {"mahalle": ad, "risk_kademesi": kademe, "risk_puani": puan, "barinma_ihtiyaci": ihtiyac,
            "lat": lat, "lon": lon}


def test_en_yakin_merkeze_gider():
    merkezler = [_merkez("YAKIN", 39.751, 39.49, 1000), _merkez("UZAK", 39.80, 39.49, 1000)]
    atamalar, _ = atama.ata([_mahalle("A", "Kritik", 50)], merkezler, {})
    assert [a["merkez_id"] for a in atamalar] == ["YAKIN"]


def test_kritik_once_atanir():
    merkezler = [_merkez("M1", 39.751, 39.49, 100)]  # eşik %90 -> 90 kişi
    mah = [_mahalle("Orta", "Orta", 80, puan=0.9), _mahalle("Kritik", "Kritik", 80, puan=0.1)]
    atamalar, uyarilar = atama.ata(mah, merkezler, {})
    assert atamalar[0]["mahalle"] == "Kritik" and atamalar[0]["kisi"] == 80
    assert any("yer kalmadı" in u for u in uyarilar)


def test_esik_asilinca_yonlendirme_ve_uyari():
    merkezler = [_merkez("M1", 39.751, 39.49, 100), _merkez("M2", 39.76, 39.49, 1000)]
    atamalar, uyarilar = atama.ata([_mahalle("A", "Kritik", 50)], merkezler, {"M1": 90})  # M1 zaten %90
    assert [a["merkez_id"] for a in atamalar] == ["M2"]
    assert any("M1" in u and "M2" in u for u in uyarilar)


def test_tasan_ihtiyac_bolunur():
    merkezler = [_merkez("M1", 39.751, 39.49, 100), _merkez("M2", 39.76, 39.49, 1000)]
    atamalar, _ = atama.ata([_mahalle("A", "Kritik", 150)], merkezler, {})
    assert {a["merkez_id"]: a["kisi"] for a in atamalar} == {"M1": 90, "M2": 60}


# --- uçtan uca (çevrimdışı) --------------------------------------------------
def test_run_cevrimdisi_sozlesmeye_uyar(monkeypatch):
    from modules.toplanma import run

    yazilan = {}
    monkeypatch.setattr(run, "yaz_json", lambda ad, veri: yazilan.setdefault(ad, veri))
    run.main(cevrimdisi=True)
    assert set(yazilan) == {"mahalleler.json", "merkezler.json", "atamalar.json"}
    for ad, veri in yazilan.items():
        dogrula(ad, veri)
        assert veri["meta"]["uretici"] == "rol3"
    assert yazilan["mahalleler.json"]["meta"]["sentetik"] is True  # mock'a düştü


# --- OSM ayrıştırma (geopandas varsa) ----------------------------------------
def test_osm_merkez_ayristirma(monkeypatch, tmp_path):
    gpd = pytest.importorskip("geopandas")
    pytest.importorskip("osmnx")
    from shapely.geometry import Point, box

    # ~ 40 m x 40 m bir okul binası (derece cinsinden kaba kutu) + 3 nokta
    gdf = gpd.GeoDataFrame(
        {
            "name": ["Test Okulu", None, "Kilise", "Spor"],
            "amenity": ["school", "place_of_worship", "place_of_worship", None],
            "religion": [None, None, "christian", None],
            "leisure": [None, None, None, "sports_hall"],
        },
        geometry=[box(39.490, 39.750, 39.4905, 39.7504), Point(39.49, 39.75), Point(39.49, 39.75),
                  Point(39.49, 39.75)],
        crs="EPSG:4326",
    )
    monkeypatch.setattr(osm, "_ozellikleri_cek", lambda etiketler: gdf)
    monkeypatch.setattr(osm, "MERKEZ_CACHE", tmp_path / "m.json")
    sonuc = osm.merkezleri_cek(yenile=True)
    turler = sorted(m["tur"] for m in sonuc)
    assert turler == ["cami", "okul", "spor_salonu"]  # kilise elendi
    okul = next(m for m in sonuc if m["tur"] == "okul")
    assert sabitler.KAPASITE_ALT <= okul["kapasite"] <= sabitler.KAPASITE_UST and okul["alan_m2"] > 0
    cami = next(m for m in sonuc if m["tur"] == "cami")
    assert cami["ad"] == "İsimsiz cami" and cami["kapasite"] == sabitler.VARSAYILAN_KAPASITE["cami"]
    assert (tmp_path / "m.json").exists()


# --- "Veri yoksa gri" (CLAUDE.md 5.2.6) --------------------------------------
def _binalar_dosyasi(afet=True):
    return {
        "meta": {"uretici": "rol2", "zaman": "x", "sentetik": True, "afet_ilani": afet},
        "binalar": [{"bina_id": "B1", "lat": 39.75, "lon": 39.49, "mahalle": "Kızılay", "daire_sayisi": 4,
                     "kisi_min": 10, "kisi_max": 20, "guven": 0.8, "hasar_olasiligi": 0.35}] if afet else [],
        "verisiz_binalar": [
            {"bina_id": f"V{i}", "lat": 39.75, "lon": 39.49, "mahalle": m, "daire_sayisi": 4,
             "hasar_olasiligi": 0.35, "neden": "sayac_verisi_yok"}
            for i, m in enumerate(["Kızılay Mahallesi", "Kızılay", "Atatürk"])
        ] if afet else [],
    }


def test_verisiz_binalar_sayilir_ve_sifir_sayilmaz(monkeypatch):
    from modules.toplanma import run

    monkeypatch.setattr(run, "oku_json", lambda ad: (_binalar_dosyasi(), "shared"))
    nufus, verisiz, kaynak = run.bina_ozeti()
    assert verisiz == {"kızılay": 2, "atatürk": 1}
    assert nufus == {"kızılay": 15}            # sadece tahminli bina; verisiz 0 diye eklenmedi
    assert "atatürk" not in nufus               # tamamen verisiz mahalle -> varsayılana düşer
    assert kaynak == "binalar_shared"


def test_mock_binalardan_nufus_alinmaz_ama_verisiz_sayilir(monkeypatch):
    from modules.toplanma import run

    monkeypatch.setattr(run, "oku_json", lambda ad: (_binalar_dosyasi(), "mock"))
    nufus, verisiz, kaynak = run.bina_ozeti()
    assert nufus == {} and kaynak == "varsayilan" and verisiz["kızılay"] == 2


def test_afet_yokken_bina_ozeti_bos(monkeypatch):
    from modules.toplanma import run

    monkeypatch.setattr(run, "oku_json", lambda ad: (_binalar_dosyasi(afet=False), "shared"))
    assert run.bina_ozeti() == ({}, {}, "varsayilan")


def test_run_veri_yok_uyarisi(monkeypatch):
    from modules.toplanma import run

    yazilan = {}
    monkeypatch.setattr(run, "yaz_json", lambda ad, veri: yazilan.setdefault(ad, veri))
    run.main(cevrimdisi=True)  # mock binalar.json'da verisiz binalar var
    uyarilar = yazilan["atamalar.json"]["uyarilar"]
    assert any("binada veri yok" in u and "0 sayılmadı" in u for u in uyarilar)
    kizilay = next(m for m in yazilan["mahalleler.json"]["mahalleler"] if m["mahalle"] == "Kızılay")
    assert kizilay["verisiz_bina_sayisi"] >= 1


# --- optimal atama (PuLP varsa) ----------------------------------------------
def _toplam_km(atamalar):
    return sum(a["kisi"] * a["mesafe_m"] for a in atamalar) / 1000


def test_optimal_acgozluden_kisa_ve_kritigi_korur():
    pytest.importorskip("pulp")
    from modules.toplanma.atama_optimal import ata_optimal

    # A ile B ikisi de M1'e yakın; A önce gelirse açgözlü M1'i doldurur, B uzak M2'ye gider.
    # Optimal, M1'i M1'e çok daha yakın olan B'ye bırakıp A'yı biraz uzağa gönderir.
    merkezler = [_merkez("M1", 39.750, 39.490, 100), _merkez("M2", 39.750, 39.530, 1000)]
    mah = [_mahalle("A", "Kritik", 90, lat=39.750, lon=39.505, puan=0.9),
           _mahalle("B", "Kritik", 90, lat=39.750, lon=39.480, puan=0.5)]
    acgozlu, _ = atama.ata(mah, merkezler, {})
    optimal, uyarilar = ata_optimal(mah, merkezler, {})
    assert sum(a["kisi"] for a in optimal) == 180  # herkes yerleşti
    assert _toplam_km(optimal) < _toplam_km(acgozlu)
    assert not any("yer kalmadı" in u for u in uyarilar)


def test_optimal_once_kritigi_yerlestirir():
    pytest.importorskip("pulp")
    from modules.toplanma.atama_optimal import ata_optimal

    merkezler = [_merkez("M1", 39.751, 39.49, 100)]  # 90 yer
    mah = [_mahalle("Orta", "Orta", 80, lat=39.7505), _mahalle("Kritik", "Kritik", 80, lat=39.70)]
    optimal, uyarilar = ata_optimal(mah, merkezler, {})
    assert {a["mahalle"]: a["kisi"] for a in optimal}["Kritik"] == 80  # uzak olsa da önce Kritik
    assert any("Orta: 70 kişi" in u for u in uyarilar)


def test_pulp_yoksa_none_doner(monkeypatch):
    import builtins

    from modules.toplanma.atama_optimal import ata_optimal

    gercek_import = builtins.__import__
    monkeypatch.setattr(builtins, "__import__",
                        lambda ad, *a, **k: (_ for _ in ()).throw(ImportError()) if ad == "pulp" else
                        gercek_import(ad, *a, **k))
    assert ata_optimal([_mahalle("A", "Kritik", 10)], [_merkez("M1", 39.75, 39.49, 100)], {}) is None


# --- mahalle sınırları (geopandas varsa) -------------------------------------
def test_osm_mahalle_sinirlari(monkeypatch, tmp_path):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point, box

    gdf = gpd.GeoDataFrame(
        {
            "name": ["Kızılay Mahallesi", "Erzincan", "Atatürk", "Nokta Mah"],
            "boundary": ["administrative", "administrative", None, None],
            "admin_level": ["10", "4", None, None],          # il sınırı (4) alınmaz
            "place": [None, None, "neighbourhood", "neighbourhood"],
        },
        geometry=[box(39.49, 39.75, 39.50, 39.76), box(38, 39, 40, 40), box(39.48, 39.74, 39.49, 39.75),
                  Point(39.5, 39.75)],                       # nokta poligon değil, alınmaz
        crs="EPSG:4326",
    )
    monkeypatch.setattr(osm, "_ozellikleri_cek", lambda etiketler: gdf)
    monkeypatch.setattr(osm, "SINIR_CACHE", tmp_path / "s.json")
    sinirlar = osm.mahalle_sinirlarini_cek(yenile=True)
    assert set(sinirlar) == {"Kızılay", "Atatürk"}
    assert sinirlar["Kızılay"]["type"] == "Polygon"


def test_sinir_mahalle_kaydina_eklenir(monkeypatch):
    from modules.toplanma import run

    poligon = {"type": "Polygon", "coordinates": [[[39.49, 39.75], [39.5, 39.75], [39.5, 39.76], [39.49, 39.75]]]}
    monkeypatch.setattr(osm, "mahalleleri_cek", lambda: [{"mahalle": "Kızılay", "lat": 39.75, "lon": 39.49}])
    monkeypatch.setattr(osm, "mahalle_sinirlarini_cek", lambda: {"Kızılay": poligon})
    liste, kaynak = run.mahalle_konumlari(cevrimdisi=False)
    kizilay = next(m for m in liste if m["mahalle"] == "Kızılay")
    assert kaynak == "osm" and kizilay["sinir"] == poligon
    assert all("sinir" not in m for m in liste if m["mahalle"] != "Kızılay")  # yoksa alan hiç yazılmaz

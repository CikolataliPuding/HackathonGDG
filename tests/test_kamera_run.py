"""modules/kamera/run.py için webcam ve YOLO gerektirmeyen testler (sahte kamera + sahte Sayac).

CI'da numpy ve cv2 kurulu değil; orada bu dosya atlanır, yerelde çalışır.
Çalıştırma: python -m pytest tests/test_kamera_run.py -q
"""
from __future__ import annotations

import json
import sys

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

from modules.kamera import gizlilik as g  # noqa: E402
from modules.kamera import run  # noqa: E402
from modules.ortak.schemas import dogrula  # noqa: E402

KISI = (200, 60, 320, 340)  # x1, y1, x2, y2 -> baş bölgesi y 60..129


class _SahteSayac:
    def __init__(self, sonuc=None, **_):
        self._sonuc = {
            "iceride": 3, "giren_toplam": 4, "cikan_toplam": 1,
            "cizgi_y": 180, "cizgi_yonu": "dikey", "cizgi_x": 320, "kutular": [KISI],
        } if sonuc is None else sonuc
        self.gelen_kareler = []
        self.son_kutular = []

    def guncelle(self, kare):
        self.gelen_kareler.append(kare.copy())
        return self._sonuc


@pytest.fixture(autouse=True)
def _durumu_sifirla(monkeypatch):
    monkeypatch.setattr(g, "_bulucu", None)
    monkeypatch.setattr(g, "_yapiskan", None)


# --- Kare işleme sırası ------------------------------------------------------------


def test_sira_yuz_sayim_bas():
    cagrilar = []
    sayac = _SahteSayac()
    sayac.guncelle = lambda kare: cagrilar.append("sayim") or sayac._sonuc

    def yuz(kare):
        cagrilar.append("yuz")
        return kare

    def bas(kare, kutular):
        cagrilar.append(("bas", tuple(kutular)))
        return kare

    run.kare_isle(np.zeros((360, 640, 3), np.uint8), sayac, yuz, bas)
    assert cagrilar == ["yuz", "sayim", ("bas", (KISI,))]


@pytest.mark.parametrize("sonuc", [{"giren_toplam": 1}, {"kutular": []}, None])
def test_kutular_yoksa_bas_sansuru_atlanir_cokmez(sonuc):
    sayac = _SahteSayac()
    sayac.guncelle = lambda kare: sonuc
    bas_cagrildi = []
    kare, donen = run.kare_isle(np.zeros((360, 640, 3), np.uint8), sayac, lambda k: k,
                                lambda k, kutular: bas_cagrildi.append(1) or k)
    assert not bas_cagrildi and isinstance(donen, dict)


def test_gizlilik_yuklenemezse_run_durur(monkeypatch):
    monkeypatch.setitem(sys.modules, "modules.kamera.gizlilik", None)
    with pytest.raises(SystemExit, match="ham görüntü gösterilmez"):
        run.gizlilik_fonksiyonlari()


# --- merkez_doluluk.json -------------------------------------------------------------


def test_doluluk_sozlesmeye_uyar_ve_sentetik_isaretlenir():
    sonuc = {"iceride": 3, "giren_toplam": 4, "cikan_toplam": 1, "kutular": [KISI]}
    digerleri = run.diger_merkezler("M01")
    veri = run.doluluk_verisi("M01", sonuc, digerleri, "2026-12-14T03:40:02")
    dogrula("merkez_doluluk.json", veri)
    assert veri["meta"]["sentetik"] is True, "sahte merkez varken genel etiket gizlenmemeli (CLAUDE.md 5.2.3)"
    kamera = veri["merkezler"][0]
    assert kamera == {"merkez_id": "M01", "iceride": 3, "giren_toplam": 4, "cikan_toplam": 1,
                      "guncelleme": "2026-12-14T03:40:02", "kaynak": "webcam", "sentetik": False}
    assert [m["merkez_id"] for m in veri["merkezler"]].count("M01") == 1
    assert all(m["kaynak"] == "sahte" and m["sentetik"] is True for m in veri["merkezler"][1:])
    assert "kutular" not in json.dumps(veri), "kişi kutuları dışarı çıkmamalı, sadece sayılar"


def test_hangi_merkez_gercek_hangisi_sentetik_acikca_yazilir():
    veri = run.doluluk_verisi("M01", {"giren_toplam": 1}, run.diger_merkezler("M01"), "2026-12-14T03:40:02")
    meta = veri["meta"]
    assert meta["gercek_merkezler"] == ["M01"]
    assert meta["sentetik_merkezler"] == [m["merkez_id"] for m in veri["merkezler"] if m["sentetik"]]
    assert "M01" not in meta["sentetik_merkezler"] and meta["sentetik_merkezler"], "mock'ta başka merkez var"
    assert meta["kaynak"] == "webcam+sahte"


def test_ekrandaki_paket_sadece_webcam_satiri():
    veri = run.doluluk_verisi("M01", {"giren_toplam": 2, "cikan_toplam": 1, "iceride": 1},
                              run.diger_merkezler("M01"), "2026-12-14T03:40:02")
    paket = run.kamera_paketi(veri)
    dogrula("merkez_doluluk.json", paket)
    assert paket["meta"]["sentetik"] is False and paket["meta"]["kaynak"] == "webcam"
    assert [m["merkez_id"] for m in paket["merkezler"]] == ["M01"]
    assert paket["merkezler"][0] == veri["merkezler"][0], "ekrandaki sayılar dosyadakiyle aynı olmalı"
    assert veri["meta"]["sentetik"] is True, "paket üretmek dosya verisini değiştirmemeli"
    notu = run.sentetik_notu(veri)
    assert "M01: canlı webcam" in notu
    assert all(m in notu for m in veri["meta"]["sentetik_merkezler"])


def test_sadece_kamera_sentetik_degil():
    veri = run.doluluk_verisi("M01", {}, [], "2026-12-14T03:40:02")
    dogrula("merkez_doluluk.json", veri)
    assert veri["meta"]["sentetik"] is False and len(veri["merkezler"]) == 1
    assert veri["meta"]["sentetik_merkezler"] == [] and veri["meta"]["kaynak"] == "webcam"
    assert veri["merkezler"][0]["iceride"] == 0 and veri["merkezler"][0]["sentetik"] is False
    assert run.sentetik_notu(veri) is None


def test_mock_yoksa_sadece_kamera(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "MOCK_DIR", tmp_path)
    assert run.diger_merkezler("M01") == []


# --- Uçtan uca: sahte kamera, sahte Sayac, gerçek gizlilik fonksiyonları ----------------


class _SahteKamera:
    def __init__(self, kareler, acik=True):
        self._kareler, self._acik = list(kareler), acik

    def isOpened(self):
        return self._acik

    def read(self):
        return (True, self._kareler.pop(0)) if self._kareler else (False, None)

    def release(self):
        pass


def test_kamera_acilamazsa_anlasilir_hata(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: _SahteKamera([], acik=False))
    with pytest.raises(SystemExit, match="Webcam açılamadı"):
        run.main(["--kamera", "3"])


def test_uctan_uca_ekrana_sansurlu_kare_dosyaya_sayilar(monkeypatch, tmp_path):
    ham = np.random.default_rng(0).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    sayaclar, gosterilen, yazilan = [], [], []

    def sahte_sayac(**kw):
        sayaclar.append(_SahteSayac())
        return sayaclar[-1]

    def sahte_yaz(ad, veri):
        yazilan.append((ad, veri))
        return tmp_path / ad

    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: _SahteKamera([ham.copy() for _ in range(3)]))
    monkeypatch.setattr("modules.kamera.sayim.Sayac", sahte_sayac)
    monkeypatch.setattr(cv2, "imshow", lambda ad, img: gosterilen.append(img.copy()))
    monkeypatch.setattr(cv2, "waitKey", lambda *a: -1)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda *a: 1)
    monkeypatch.setattr(cv2, "destroyAllWindows", lambda: None)
    monkeypatch.setattr(run, "yaz_json", sahte_yaz)
    # Sıralamayı sınıyoruz, dedektörü değil: MediaPipe modeli kuruluysa rastgele gürültüde "yüz" bulabiliyor.
    monkeypatch.setattr(g, "_bulucu", type("YuzYok", (), {"yontem": "haar", "bul": lambda self, kare: []})())

    run.main(["--sadece-kamera"])

    assert len(gosterilen) == 3, "her kare ekrana gitmeli"
    for gorunum in gosterilen:
        sol = gorunum[:360, :640]
        bas = np.any(sol[64:130, 202:318] != ham[64:130, 202:318], axis=2)  # kutu kenar çizgileri hariç
        assert bas.mean() > 0.95, "ekrandaki karede baş bölgesi sansürlü olmalı"
    # Sayac'a giden kare bellekte kalır; ama baş sansürü sayımdan sonra geldiği için o karede baş henüz net
    assert np.array_equal(sayaclar[0].gelen_kareler[0][64:130, 202:318], ham[64:130, 202:318])

    assert yazilan, "merkez_doluluk.json yazılmalı"
    ad, son = yazilan[-1]
    assert ad == "merkez_doluluk.json"
    dogrula(ad, son)
    assert (son["merkezler"][0]["giren_toplam"], son["merkezler"][0]["cikan_toplam"]) == (4, 1)
    assert son["meta"]["sentetik"] is False


def test_dogruluk_modunda_tuslar_isaretlenir_ve_rapor_yazilir(monkeypatch, tmp_path):
    from modules.kamera import dogruluk

    # büyük G: Caps Lock açıkken de işaretlenmeli; u çıkış, z son işareti (u) geri alır; c artık bir şey yapmaz
    tuslar = [ord("G"), ord("u"), ord("z"), ord("c"), -1]
    raporlar = []
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: _SahteKamera([np.zeros((360, 640, 3), np.uint8)] * 4))
    monkeypatch.setattr("modules.kamera.sayim.Sayac", lambda **kw: _SahteSayac())
    monkeypatch.setattr(cv2, "imshow", lambda *a: None)
    monkeypatch.setattr(cv2, "waitKey", lambda *a: tuslar.pop(0) if tuslar else -1)
    monkeypatch.setattr(cv2, "getWindowProperty", lambda *a: 1)
    monkeypatch.setattr(cv2, "destroyAllWindows", lambda: None)
    monkeypatch.setattr(run, "yaz_json", lambda ad, veri: tmp_path / ad)
    monkeypatch.setattr(g, "_bulucu", type("YuzYok", (), {"yontem": "haar", "bul": lambda self, kare: []})())
    monkeypatch.setattr(dogruluk.DogrulukTesti, "raporla", lambda self, ek=None, **kw: raporlar.append((self, ek)))

    run.main(["--sadece-kamera", "--dogruluk"])

    assert len(raporlar) == 1
    test, ek = raporlar[0]
    assert [o.yon for o in test.gercek] == ["giren"], "u geri alındı, g kaldı; c artık işaretlemez"
    assert [o.yon for o in test.sayilan] == ["giren"] * 4 + ["cikan"], "sahte sayacın toplamları olaya döner"
    assert ek["merkez_id"] == "M01"

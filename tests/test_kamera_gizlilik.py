"""modules/kamera/gizlilik.py için webcam gerektirmeyen testler (sahte kare + sahte kutular).

CI'da numpy ve cv2 kurulu değil; orada bu dosya atlanır, yerelde çalışır.
Çalıştırma: python -m pytest tests/test_kamera_gizlilik.py -q
"""
from __future__ import annotations

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

from modules.kamera import gizlilik as g  # noqa: E402


def _sahte_kare():
    return np.random.default_rng(0).integers(0, 255, (360, 640, 3), dtype=np.uint8)


def _degisen_maske(once, sonra):
    return np.any(once != sonra, axis=2)


class _SahteBulucu:
    """Gerçek dedektör yerine, her karede sıradaki kutu listesini döner."""

    yontem = "haar"

    def __init__(self, sira):
        self._sira = list(sira)

    def bul(self, kare):
        return [(k, "haar") for k in self._sira.pop(0)] if self._sira else []


@pytest.fixture(autouse=True)
def _durumu_sifirla(monkeypatch):
    """Modül düzeyindeki tekil dedektör ve yapışkan iz testler arasında taşınmasın."""
    monkeypatch.setattr(g, "_bulucu", None)
    monkeypatch.setattr(g, "_yapiskan", None)


# --- Baş bölgesi sansürü (Adım 1) -----------------------------------------------


def test_bas_bolgesi_sadece_ust_yuzde_25():
    orj = _sahte_kare()
    kare = orj.copy()
    sonuc = g.bas_bolgelerini_bulaniklastir(kare, [(100.4, 50.0, 200.6, 330.0)])  # boy 280 -> baş 70 px
    assert sonuc is kare, "kare yerinde değişmeli"
    beklenen = np.zeros(orj.shape[:2], bool)
    beklenen[50:120, 100:201] = True
    degisen = _degisen_maske(orj, kare)
    assert not degisen[~beklenen].any(), "kutu dışında piksel değişti"
    assert degisen[beklenen].mean() > 0.95, "baş bölgesi bulanıklaşmadı"


def test_kucuk_kutuda_en_az_40_px():
    orj = _sahte_kare()
    kare = orj.copy()
    g.bas_bolgelerini_bulaniklastir(kare, [(300, 200, 330, 280)])  # boy 80 -> %25 = 20, ama en az 40
    ys = np.nonzero(_degisen_maske(orj, kare))[0]
    assert (ys.min(), ys.max()) == (200, 239)


def test_tasan_bos_ve_bozuk_kutular_cokmez():
    orj = _sahte_kare()
    kare = orj.copy()
    g.bas_bolgelerini_bulaniklastir(kare, [])
    assert np.array_equal(kare, orj), "boş listede kare değişmemeli"
    g.bas_bolgelerini_bulaniklastir(kare, [(-50, -20, 700, 100), (10, 10, 10, 50), (400, 400, 500, 500)])
    ys = np.nonzero(_degisen_maske(orj, kare))[0]
    assert ys.max() < 40, "taşan kutu kareye kırpılmalı; kare dışı ve sıfır genişlikli kutu yok sayılmalı"


def test_pikselleme_guclu():
    bolge = _sahte_kare()[80:220, 280:420].copy()
    sonuc = g._bolgeyi_anonimlestir(bolge)
    assert sonuc.shape == bolge.shape
    assert sonuc.std() < bolge.std() / 10, "bölge yeterince bulanık değil"


# --- Yapışkan sansür (Adım 2) -----------------------------------------------------


def _kaynak_sirasi(monkeypatch, sira, kare_sayisi):
    monkeypatch.setattr(g, "_bulucu", _SahteBulucu(sira))
    orj = _sahte_kare()
    sonuc = []
    for _ in range(kare_sayisi):
        _, kutular = g.yuzleri_bulaniklastir(orj.copy())
        sonuc.append(sorted(k.kaynak for k in kutular))
    return sonuc


def test_yapiskan_kaybolan_yuz_tam_15_kare_bulanik_kalir(monkeypatch):
    sira = _kaynak_sirasi(monkeypatch, [[(300, 100, 100, 100)]], kare_sayisi=1 + g.YAPISKAN_KARE + 3)
    assert sira[0] == ["haar"]
    assert all(s == ["yapiskan"] for s in sira[1 : 1 + g.YAPISKAN_KARE])
    assert all(s == [] for s in sira[1 + g.YAPISKAN_KARE :]), "süre dolunca sansür kalkmalı"


def test_yapiskan_sure_parametresi(monkeypatch):
    monkeypatch.setattr(g, "YAPISKAN_KARE", 3)
    sira = _kaynak_sirasi(monkeypatch, [[(300, 100, 100, 100)]], kare_sayisi=6)
    assert [len(s) for s in sira] == [1, 1, 1, 1, 0, 0]


def test_yapiskan_kutu_genisletilir(monkeypatch):
    monkeypatch.setattr(g, "_bulucu", _SahteBulucu([[(300, 100, 100, 100)]]))
    orj = _sahte_kare()
    _, ilk = g.yuzleri_bulaniklastir(orj.copy())
    kare = orj.copy()
    _, sonraki = g.yuzleri_bulaniklastir(kare)
    assert sonraki[0].g > ilk[0].g and sonraki[0].h > ilk[0].h, "hatırlanan kutu büyümeli"
    ys, xs = np.nonzero(_degisen_maske(orj, kare))
    k = sonraki[0]
    assert (xs.min(), xs.max(), ys.min(), ys.max()) == (k.x, k.x + k.g - 1, k.y, k.y + k.h - 1)


def test_yapiskan_yuz_geri_gelince_tazelenir(monkeypatch):
    sira = _kaynak_sirasi(
        monkeypatch, [[(300, 100, 100, 100)], [], [], [(310, 105, 100, 100)]], kare_sayisi=5
    )
    assert sira[:4] == [["haar"], ["yapiskan"], ["yapiskan"], ["haar"]], "eski iz yeni tespitle birleşmeli"


def test_yapiskan_her_yuz_ayri_izlenir(monkeypatch):
    iki_yuz = [(50, 100, 80, 80), (450, 100, 80, 80)]
    sira = _kaynak_sirasi(monkeypatch, [iki_yuz, [iki_yuz[0]]], kare_sayisi=2)
    assert sira[1] == ["haar", "yapiskan"], "kaybolan ikinci yüz hatırlanmalı, ilki taze kalmalı"


def test_yuz_yoksa_kare_degismez(monkeypatch):
    monkeypatch.setattr(g, "_bulucu", _SahteBulucu([]))
    orj = _sahte_kare()
    assert np.array_equal(g.bulaniklastir(orj.copy()), orj)


# --- Profil desteği (Adım 2) --------------------------------------------------------


def _bulucu_kur(yontem):
    """Kurucu çalıştırılmadan (model ve cascade yüklemeden) bir _YuzBulucu."""
    b = g._YuzBulucu.__new__(g._YuzBulucu)
    b.yontem, b._mp_detector, b._haar_on, b._haar_profil = yontem, None, "on", "profil"
    return b


def test_profil_aynalanmis_kutu_geri_cevrilir(monkeypatch):
    # Sol yarısı siyah, sağ yarısı beyaz kare: aynalanınca sol taraf beyaz olur, böylece hangi
    # karenin aynalanmış olduğunu sahte dedektör ayırt edebilir.
    gri = np.zeros((360, 640), np.uint8)
    gri[:, 320:] = 255

    def sahte_haar(cascade, goruntu):
        return [(500, 100, 100, 100)] if goruntu[0, 0] == 255 else []

    monkeypatch.setattr(g, "_haar_calistir", sahte_haar)
    assert _bulucu_kur("haar")._profil_bul(gri) == [(640 - 500 - 100, 100, 100, 100)]


def test_haar_modunda_on_ve_profil_birlesir(monkeypatch):
    def sahte_haar(cascade, goruntu):
        if cascade == "on":
            return [(100, 100, 80, 80)]
        return [(110, 95, 85, 90)] if goruntu[0, 0] == 0 else [(400, 100, 60, 60)]

    monkeypatch.setattr(g, "_haar_calistir", sahte_haar)
    kare = np.zeros((360, 640, 3), np.uint8)
    kare[:, 320:] = 255  # aynalı kare sol üstü beyaz
    sonuc = _bulucu_kur("haar").bul(kare)
    assert sonuc == [((100, 95, 95, 90), "haar"), ((640 - 400 - 60, 100, 60, 60), "profil")]


def test_mediapipe_modunda_profil_de_calisir(monkeypatch):
    monkeypatch.setattr(g, "_haar_calistir", lambda cascade, goruntu: [(400, 100, 60, 60)])
    b = _bulucu_kur("mediapipe")
    monkeypatch.setattr(b, "_mediapipe_bul", lambda kare: [(100, 100, 80, 80)], raising=False)
    kaynaklar = [k for _, k in b.bul(np.zeros((360, 640, 3), np.uint8))]
    assert "mediapipe" in kaynaklar and "profil" in kaynaklar and "haar" not in kaynaklar


def test_profil_cascade_dosyasi_var():
    import cv2

    assert not cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml").empty()


# --- Demo görünümü (Adım 3) ----------------------------------------------------------

_JSON = '{\n  "merkezler": [\n    {"merkez_id": "M01", "iceride": 5}\n  ]\n}'


def _duz_kare(h=360, w=640):
    return np.full((h, w, 3), 100, np.uint8)


def test_demo_boyut_ve_girdi_degismez():
    kare = _duz_kare()
    once = kare.copy()
    gorunum = g.demo_ciz(kare, 180, 5, 7, 2, _JSON)
    assert gorunum.shape == (g.DEMO_MIN_YUKSEKLIK, 640 + g.DEMO_PANEL_GENISLIK, 3)
    assert np.array_equal(kare, once), "demo_ciz girdi kareyi değiştirmemeli"
    # Şeritler ve çizgi dışında sol taraf kareyle aynı kalmalı
    assert np.array_equal(gorunum[100:170, 50:600], kare[100:170, 50:600])


def test_demo_yatay_ve_dikey_cizgi():
    kirmizi = np.array(g.DEMO_CIZGI)
    yatay = g.demo_ciz(_duz_kare(), 200, 0, 0, 0, _JSON)
    assert (yatay[200, 10:630] == kirmizi).all()
    dikey = g.demo_ciz(_duz_kare(), 200, 0, 0, 0, _JSON, cizgi_yonu="dikey", cizgi_x=400)
    assert (dikey[g.DEMO_SAYAC_SERIDI : 360 - g.DEMO_NOT_SERIDI, 400] == kirmizi).all()
    assert not (dikey[200, 10:390] == kirmizi).all(axis=1).any(), "dikey modda yatay çizgi olmamalı"
    varsayilan = g.demo_ciz(_duz_kare(), 200, 0, 0, 0, _JSON, cizgi_yonu="dikey")
    assert (varsayilan[150, 320] == kirmizi).all(), "cizgi_x verilmezse kare ortası"


def test_demo_yazilar_cizilir():
    gorunum = g.demo_ciz(_duz_kare(), 180, 5, 7, 2, _JSON)
    panel = gorunum[:, 640:]
    assert len(np.unique(panel.reshape(-1, 3), axis=0)) > 3, "sağ panelde yazı yok"
    sayac = gorunum[: g.DEMO_SAYAC_SERIDI, :640]
    assert len(np.unique(sayac.reshape(-1, 3), axis=0)) > 3, "sayaç şeridinde yazı yok"


def test_demo_uzun_kare_ve_uzun_json():
    uzun_json = "{\n" + "\n".join(f'  "alan_{i}": "{"x" * 80}",' for i in range(100)) + "\n}"
    gorunum = g.demo_ciz(_duz_kare(h=600), 300, 1, 1, 0, uzun_json)
    assert gorunum.shape[0] == 600, "kare uzunsa pencere kare boyunda olmalı"
    satirlar = g._json_satirlari(uzun_json, 40, 10)
    assert len(satirlar) == 10 and satirlar[-1] == "…" and all(len(s) <= 40 for s in satirlar)


def test_demo_pillow_yoksa_ascii_ile_cizer(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "PIL", None)
    monkeypatch.setattr(g, "_panel_onbellek", {})
    gorunum = g.demo_ciz(_duz_kare(), 180, 5, 7, 2, _JSON)
    assert len(np.unique(gorunum[: g.DEMO_SAYAC_SERIDI, :640].reshape(-1, 3), axis=0)) > 3


# --- Gizlilik modülü yüklenemezse ham görüntüye düşülmez (PR #3 incelemesi) ----------------


def test_gizlilik_yuklenemezse_sayim_durur(monkeypatch):
    import sys

    from modules.kamera import sayim

    monkeypatch.setitem(sys.modules, "modules.kamera.gizlilik", None)  # import'u boz
    with pytest.raises(SystemExit) as hata:
        sayim._gizlilik_fonksiyonlari()
    assert "ham görüntü gösterilmez" in str(hata.value)


def test_gizlilik_yuklenince_gercek_fonksiyonlar_doner():
    from modules.kamera import sayim

    bulaniklastir, bas_bulaniklastir = sayim._gizlilik_fonksiyonlari()
    assert bulaniklastir is g.bulaniklastir
    assert bas_bulaniklastir is g.bas_bolgelerini_bulaniklastir

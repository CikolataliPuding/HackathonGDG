"""modules/kamera/sayim.py sayım mantığı: YOLO ve webcam gerektirmeyen testler.

YOLO yüklenmez; Sayac._tespit yerine her tespit turunda sıradaki sahte kutuyu döndüren bir fonksiyon konur.
CI'da numpy kurulu değil; orada bu dosya atlanır, yerelde çalışır.
Çalıştırma: python -m pytest tests/test_kamera_sayim.py -q
"""
from __future__ import annotations

import pytest

np = pytest.importorskip("numpy")

from modules.kamera import sayim  # noqa: E402

KARE = np.zeros((360, 640, 3), np.uint8)  # dikey çizgi x=320, ölü bölge 305..335
SAG, SOL = 500, 140  # kutu merkezinin x'i: sağ = içeri, sol = dışarı


@pytest.fixture
def sayac(monkeypatch):
    monkeypatch.setattr(sayim, "_yolo_yukle", lambda: None)
    monkeypatch.setattr(sayim, "_takip_kullanilabilir", lambda: True)
    return sayim.Sayac(cizgi_yonu="dikey")


def _yuru(sayac, monkeypatch, merkez_xler: list[int]) -> list[tuple[int, int, int]]:
    """Tek kişi (ID 1) sırayla verilen x'lerde görünür. Her tespit turundan sonra (giren, cikan, iceride)."""
    sira = list(merkez_xler)

    def sahte_tespit(kare):
        cx = sira.pop(0)
        return [(cx - 50, 80, cx + 50, 300, 0.9, 1)]  # 100x220: kenara değmez, yeterince büyük, güven yüksek

    monkeypatch.setattr(sayac, "_tespit", sahte_tespit)
    durumlar = []
    while sira:
        for _ in range(sayim.TESPIT_ARALIGI):  # tespit her TESPIT_ARALIGI karede bir yapılır
            sonuc = sayac.guncelle(KARE)
        assert sonuc["iceride"] >= 0, "içeride asla eksiye düşmemeli"
        durumlar.append((sonuc["giren_toplam"], sonuc["cikan_toplam"], sonuc["iceride"]))
    return durumlar


def test_iceriden_baslayan_git_gel_iceride_0_ile_1_arasinda_degisir(sayac, monkeypatch):
    # Sağda (içeride) başla -> sola çık -> sağa gir -> sola çık -> sağa gir
    durumlar = _yuru(sayac, monkeypatch, [SAG, SOL, SAG, SOL, SAG])
    assert durumlar == [
        (0, 0, 0),  # ilk görülme: sayılmaz
        (0, 1, 0),  # kamera açılmadan içerideydi, çıktı: içeride eksiye inmez
        (1, 1, 1),  # girdi: eski hatada burada 0 kalıyordu
        (1, 2, 0),
        (2, 2, 1),
    ]


def test_disaridan_baslayan_git_gel(sayac, monkeypatch):
    durumlar = _yuru(sayac, monkeypatch, [SOL, SAG, SOL, SAG])
    assert [d[2] for d in durumlar] == [0, 1, 0, 1]
    assert durumlar[-1][:2] == (2, 1)


def test_ust_uste_cikislar_borc_birakmaz(sayac, monkeypatch):
    # İki farklı kişi kamera açılmadan içerideydi, ikisi de çıkıyor; sonra biri giriyor.
    sira = [[(SAG, 1), (SAG, 2)], [(SOL, 1), (SOL, 2)], [(SOL, 1)], [(SAG, 1)]]

    def sahte_tespit(kare):
        return [(cx - 50, 80, cx + 50, 300, 0.9, kid) for cx, kid in sira.pop(0)]

    monkeypatch.setattr(sayac, "_tespit", sahte_tespit)
    icerideler = []
    while sira:
        for _ in range(sayim.TESPIT_ARALIGI):
            sonuc = sayac.guncelle(KARE)
        icerideler.append(sonuc["iceride"])
    assert icerideler == [0, 0, 0, 1], "iki çıkış sonraki girişi yutmamalı"
    assert (sonuc["giren_toplam"], sonuc["cikan_toplam"]) == (1, 2), "toplamlar olduğu gibi raporlanır"


def test_olu_bolgede_titreme_sayilmaz(sayac, monkeypatch):
    durumlar = _yuru(sayac, monkeypatch, [SOL, 318, 322, 316, 324, SOL])
    assert durumlar[-1] == (0, 0, 0)


# --- Yan profil: yana dönen kişi gri olmamalı, kutusu kaybolmamalı -------------------------------


def _turlar(sayac, monkeypatch, turlar):
    """turlar: her tespit turunda [(merkez_x, guven, kimlik), ...]. Her turdan sonra (sonuc, son_kutular)."""
    sira = list(turlar)

    def sahte_tespit(kare):
        return [(cx - 50, 80, cx + 50, 300, guven, kid) for cx, guven, kid in sira.pop(0)]

    monkeypatch.setattr(sayac, "_tespit", sahte_tespit)
    cikti = []
    while sira:
        for _ in range(sayim.TESPIT_ARALIGI):
            sonuc = sayac.guncelle(KARE)
        cikti.append((sonuc, list(sayac.son_kutular)))
    return cikti


def test_onayli_iz_yana_donunce_gri_olmaz_ve_gecisi_sayilir(sayac, monkeypatch):
    # Karşıdan bakarken (0.85) onaylanır; yana dönünce güven 0.30'a, tam profilde 0.15'e düşer.
    cikti = _turlar(sayac, monkeypatch, [[(SOL, 0.85, 1)], [(SOL, 0.30, 1)], [(SAG, 0.15, 1)]])
    assert [k.neden for _, ks in cikti for k in ks] == [None, None, None], "onaylı iz gri olmamalı"
    assert cikti[-1][0]["giren_toplam"] == 1, "yandan geçiş sayılmalı"


def test_hic_05e_cikmayan_yandan_yuruyen_kisi_birkac_turda_onaylanir(sayac, monkeypatch):
    # 2-3 m'den yan yürüyerek geçen kişi: güven hiç conf_esigi'ne (0.5) çıkmıyor.
    turlar = [[(SOL - 40, 0.35, 7)], [(SOL - 20, 0.38, 7)], [(SOL, 0.36, 7)], [(SAG, 0.33, 7)]]
    cikti = _turlar(sayac, monkeypatch, turlar)
    nedenler = [ks[0].neden for _, ks in cikti]
    assert nedenler[: sayim.ONAY_TESPIT - 1] == [sayim.NEDEN_DUSUK_CONF] * (sayim.ONAY_TESPIT - 1)
    assert nedenler[sayim.ONAY_TESPIT - 1 :] == [None] * (len(turlar) - sayim.ONAY_TESPIT + 1)
    assert cikti[-1][0]["giren_toplam"] == 1


def test_tek_seferlik_zayif_tespit_gri_kalir_sayilmaz(sayac, monkeypatch):
    # Her turda başka ID ile zayıf "kişi" (ör. askıdaki mont): hiçbiri onaylanmaz.
    cikti = _turlar(sayac, monkeypatch, [[(SOL, 0.30, 11)], [(SAG, 0.30, 12)], [(SOL, 0.30, 13)]])
    assert all(k.neden == sayim.NEDEN_DUSUK_CONF for _, ks in cikti for k in ks)
    assert (cikti[-1][0]["giren_toplam"], cikti[-1][0]["cikan_toplam"]) == (0, 0)


def test_gri_kutu_da_bas_sansuru_icin_kutular_listesinde(sayac, monkeypatch):
    # Gizlilik: sayılmayan kutu da "kutular"a girer; baş bandı ona da uygulanır.
    cikti = _turlar(sayac, monkeypatch, [[(SOL, 0.30, 21)]])
    assert cikti[0][1][0].neden == sayim.NEDEN_DUSUK_CONF
    assert cikti[0][0]["kutular"] == [(SOL - 50, 80, SOL + 50, 300)]


class _Dizi:
    def __init__(self, veri):
        self._v = np.asarray(veri)

    def cpu(self):
        return self

    def numpy(self):
        return self._v

    def int(self):
        return _Dizi(self._v.astype(int))

    def tolist(self):
        return self._v.tolist()


class _SahteKutular:
    """ultralytics Boxes taklidi: xyxy, conf, id (iz yoksa None)."""

    def __init__(self, kutular):  # kutular: [(x1, y1, x2, y2, guven, kimlik|None)]
        self._n = len(kutular)
        self.xyxy = _Dizi([k[:4] for k in kutular])
        self.conf = _Dizi([k[4] for k in kutular])
        kimlikler = [k[5] for k in kutular]
        self.id = None if all(k is None for k in kimlikler) else _Dizi(kimlikler)

    def __len__(self):
        return self._n


class _SahteSonuc:
    def __init__(self, kutular):
        self.boxes = _SahteKutular(kutular)


class _SahteModel:
    def __init__(self, kutular):
        self.kutular, self.cagrilar = kutular, []

    def track(self, kare, **kw):
        self.cagrilar.append(("track", kw["conf"]))
        return [_SahteSonuc(self.kutular)]

    def predict(self, kare, **kw):
        self.cagrilar.append(("predict", kw["conf"]))
        return [_SahteSonuc(self.kutular)]


def test_track_modunda_bytetrack_ikinci_asamasi_icin_dusuk_guven_verilir(sayac):
    sayac._model = _SahteModel([(10, 10, 110, 300, 0.12, 4)])  # izi süren zayıf tespit
    kutular = sayac._tespit(KARE)
    assert sayac._model.cagrilar == [("track", sayim.TAKIP_ALT_CONF)]
    assert kutular == [(10, 10, 110, 300, pytest.approx(0.12), 4)], "izi olan zayıf kutu düşürülmemeli"


def test_izi_olmayan_zayif_kutu_gosterilmez(sayac):
    # Tracker hiç iz döndürmediyse ham tespitler ID'siz gelir: TESPIT_TABAN_CONF altı olanlar atılır.
    sayac._model = _SahteModel([(10, 10, 110, 300, 0.12, None), (200, 10, 300, 300, 0.40, None)])
    assert [k[4] for k in sayac._tespit(KARE)] == [pytest.approx(0.40)]


def test_predict_yedeginde_taban_guven_kullanilir(sayac):
    sayac.yontem = "predict+centroid"
    sayac._model = _SahteModel([(10, 10, 110, 300, 0.40, None)])
    sayac._tespit(KARE)
    assert sayac._model.cagrilar == [("predict", sayim.TESPIT_TABAN_CONF)]

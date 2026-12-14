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

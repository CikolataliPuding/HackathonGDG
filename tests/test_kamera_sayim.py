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


# --- Geçiş anında kimlik değişirse (kutu bozuldu, ByteTrack yeni ID verdi) geçiş kaybolmamalı ---------


def test_gecis_aninda_kimlik_degisirse_gecis_sayilir(sayac, monkeypatch):
    # #1 solda ve çizgiye yaklaşıyor; çizgiyi geçerken kutu bozuluyor ve sağda #2 olarak çıkıyor.
    cikti = _turlar(sayac, monkeypatch, [[(SOL, 0.9, 1)], [(260, 0.9, 1)], [(380, 0.9, 2)]])
    assert cikti[-1][0]["giren_toplam"] == 1, "kimlik değişse de geçiş sayılmalı"
    assert cikti[-1][1][0].neden is None, "devralan kutu yeşil kalmalı"


def test_kimlik_birkac_tur_kaybolup_degisirse_de_sayilir(sayac, monkeypatch):
    turlar = [[(SOL, 0.9, 1)], [(260, 0.9, 1)], [], [], [(380, 0.9, 5)]]
    assert _turlar(sayac, monkeypatch, turlar)[-1][0]["giren_toplam"] == 1


def test_devralan_iz_onayini_da_alir(sayac, monkeypatch):
    # Yeni kimliğin güveni düşük (yana dönük); onaylı izi devraldığı için gri olmamalı.
    cikti = _turlar(sayac, monkeypatch, [[(260, 0.9, 1)], [(380, 0.30, 2)]])
    assert cikti[-1][1][0].neden is None
    assert cikti[-1][0]["giren_toplam"] == 1


def test_hala_gorunen_iz_devredilmez(sayac, monkeypatch):
    # Yan yana iki kişi: #1 görünmeye devam ederken sağda #2 belirir; #2 #1'in yerine geçmemeli.
    cikti = _turlar(sayac, monkeypatch, [[(260, 0.9, 1)], [(260, 0.9, 1), (380, 0.9, 2)]])
    assert cikti[-1][0]["giren_toplam"] == 0


def test_uzakta_beliren_yeni_kimlik_devralmaz(sayac, monkeypatch):
    # #1 solda kayboldu, sağ kenarda başka biri belirdi: aynı kişi değil.
    cikti = _turlar(sayac, monkeypatch, [[(SOL, 0.9, 1)], [(SAG, 0.9, 2)]])
    assert cikti[-1][0]["giren_toplam"] == 0


def test_cok_once_kaybolan_iz_devredilmez(sayac, monkeypatch):
    bekleme = max(sayim.DEVRALMA_TUR, sayim.DEVRALMA_KARSI_TUR) + 1
    turlar = [[(260, 0.9, 1)]] + [[]] * bekleme + [[(380, 0.9, 2)]]
    assert _turlar(sayac, monkeypatch, turlar)[-1][0]["giren_toplam"] == 0


def test_bir_kayip_iz_tek_yeni_kimlige_devredilir(sayac, monkeypatch):
    # #1 kayboldu; yakınında iki yeni kimlik çıktı: sadece biri devralır, giriş bir kez sayılır.
    cikti = _turlar(sayac, monkeypatch, [[(260, 0.9, 1)], [(380, 0.9, 2), (390, 0.9, 3)]])
    assert cikti[-1][0]["giren_toplam"] == 1


# --- Tanı kaydı (doğruluk testi): her sayımın nedeni kaydedilir, sadece sayılar ----------------------


def test_izleme_kapaliyken_kayit_tutulmaz(sayac, monkeypatch):
    _turlar(sayac, monkeypatch, [[(SOL, 0.9, 1)], [(SAG, 0.9, 1)]])
    assert sayac.izleme is None


def test_izleme_sayim_ve_devralmayi_kaydeder(sayac, monkeypatch):
    sayac.izleme = []
    _turlar(sayac, monkeypatch, [[(SOL, 0.9, 1)], [(260, 0.9, 1)], [(380, 0.9, 2)]])
    assert len(sayac.izleme) == 3, "her tespit turu bir kayıt"
    son = sayac.izleme[-1]
    assert son["olaylar"][0][:3] == ["devralma", 1, 2]
    assert son["olaylar"][1][:3] == ["sayim", 2, "giren"]
    kimlik, guven, cx, cy, gen, yuk, taraf, neden = son["kutular"][0]
    assert (kimlik, cx, gen, yuk, taraf, neden) == (2, 380, 100, 220, 1, None)
    for tur in sayac.izleme:  # sadece sayılar ve kısa etiketler
        assert set(tur) == {"t", "kutular", "olaylar"}


# --- Devralma mesafesi kayıp kalınan süreyle büyür (gerçek iz kaydından: dizüstünde ~3 tespit turu/sn) ---


def test_hizli_cikista_iki_tur_kaybolup_uzakta_cikan_kisi_sayilir(sayac, monkeypatch):
    # 17:45 iz kaydı: #9 sağda x=516; 2 tur hiç kutu yok; sol tarafta #12 olarak x=267'de çıkıyor (249 px).
    # Sabit %20 (128 px) sınırı bu çıkışı kaçırıyor, içeride +1 kalıyordu.
    turlar = [[(SOL, 0.9, 9)], [(516, 0.9, 9)], [], [], [(267, 0.6, 12)]]
    cikti = _turlar(sayac, monkeypatch, turlar)
    assert (cikti[-1][0]["giren_toplam"], cikti[-1][0]["cikan_toplam"], cikti[-1][0]["iceride"]) == (1, 1, 0)


def test_tek_turda_cok_uzakta_beliren_devralmaz(sayac, monkeypatch):
    # Bir turda %20'den fazla yer değiştiren "aynı kişi" değildir.
    cikti = _turlar(sayac, monkeypatch, [[(200, 0.9, 1)], [(200 + 140, 0.9, 2)]])
    assert cikti[-1][0]["giren_toplam"] == 0


def test_karsiya_gecis_cikariminda_hiz_siniri(sayac, monkeypatch):
    # 2 turda (~0,6 sn) 470 px: yürüyen bir insan için fazla hızlı, aynı kişi değil.
    turlar = [[(90, 0.9, 1)], [], [(560, 0.9, 2)]]
    cikti = _turlar(sayac, monkeypatch, turlar)
    assert cikti[-1][0]["giren_toplam"] == 0


# --- Görünmeden karşıya geçiş (17:49 iz kaydı: çıkışta 8 tur hiç kutu yok, kişi ilk kez dışarıda görünüyor) ---


def test_gorunmeden_karsiya_gecen_cikis_sayilir(sayac, monkeypatch):
    # #17 içeride x=540 (kenara değmiyor), 8 tur kutu yok, #20 dışarıda x=172'de beliriyor (368 px).
    turlar = [[(SOL, 0.9, 17)], [(540, 0.9, 17)]] + [[]] * 8 + [[(172, 0.86, 20)]]
    son = _turlar(sayac, monkeypatch, turlar)[-1][0]
    assert (son["giren_toplam"], son["cikan_toplam"], son["iceride"]) == (1, 1, 0)


def test_kenardan_kadraji_terk_eden_karsiya_gecmis_sayilmaz(sayac, monkeypatch):
    # İçeride sağ kenardan çıkan kişi kadrajı terk etmiştir; dışarıda beliren başka biridir.
    turlar = [[(SOL, 0.9, 1)], [(500, 0.9, 1)], [(600, 0.9, 1)], [], [], [(172, 0.9, 2)]]  # 600±50: sağ kenarda
    son = _turlar(sayac, monkeypatch, turlar)[-1][0]
    assert (son["giren_toplam"], son["cikan_toplam"], son["iceride"]) == (1, 0, 1)


def test_kenarda_beliren_disaridan_gelmistir(sayac, monkeypatch):
    # Dışarıda kenara değerek beliren yeni kutu kadraja dışarıdan girmiştir: içerideki kayıp izi devralmaz.
    turlar = [[(SOL, 0.9, 1)], [(500, 0.9, 1)], [], [], [(40, 0.9, 2)]]  # 40-50 < 0: sol kenarda
    son = _turlar(sayac, monkeypatch, turlar)[-1][0]
    assert (son["giren_toplam"], son["cikan_toplam"]) == (1, 0)


def test_karsiya_gecis_cikarimi_sure_siniri(sayac, monkeypatch):
    # Çok uzun süre (DEVRALMA_KARSI_TUR'dan fazla) görünmeyen iz karşıya geçmiş sayılmaz.
    turlar = [[(SOL, 0.9, 1)], [(500, 0.9, 1)]] + [[]] * (sayim.DEVRALMA_KARSI_TUR + 1) + [[(172, 0.9, 2)]]
    son = _turlar(sayac, monkeypatch, turlar)[-1][0]
    assert son["cikan_toplam"] == 0

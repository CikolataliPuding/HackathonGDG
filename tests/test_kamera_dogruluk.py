"""modules/kamera/dogruluk.py: gerçek geçişlerle sistemin saydıklarının eşleştirilmesi.

numpy/cv2 gerektirmez; CI'da da çalışır.
"""
from __future__ import annotations

import json

import pytest

from modules.kamera import run
from modules.kamera.dogruluk import DogrulukTesti, Olay, eslestir, rapor_metni

G, C = "giren", "cikan"


def _o(*ciftler):
    return [Olay(t, y) for t, y in ciftler]


def test_hepsi_dogru():
    s = eslestir(_o((1, G), (5, C), (9, G)), _o((1.4, G), (5.8, C), (8.5, G)))
    assert (s["dogru"], s["kacirilan"], s["fazladan"], s["yon_hatasi"]) == (3, 0, 0, 0)
    assert s["duyarlilik"] == s["kesinlik"] == 1.0


def test_kacirilan_gecis():
    s = eslestir(_o((1, G), (5, G)), _o((1.2, G)))
    assert (s["dogru"], s["kacirilan"], s["fazladan"]) == (1, 1, 0)
    assert s["duyarlilik"] == 0.5 and s["kesinlik"] == 1.0


def test_cift_sayim_fazladan_olur():
    s = eslestir(_o((1, G)), _o((1.1, G), (1.6, G)))
    assert (s["dogru"], s["kacirilan"], s["fazladan"]) == (1, 0, 1)
    assert s["kesinlik"] == 0.5
    assert s["toplam_farki"] == {G: 1, C: 0}


def test_pencere_disindaki_sayim_eslesmez():
    s = eslestir(_o((1, G)), _o((4, G)), pencere=2.0)
    assert (s["dogru"], s["kacirilan"], s["fazladan"]) == (0, 1, 1)


def test_ters_yonde_sayim_yon_hatasi():
    s = eslestir(_o((1, G)), _o((1.3, C)))
    assert (s["dogru"], s["kacirilan"], s["fazladan"], s["yon_hatasi"]) == (0, 0, 0, 1)


def test_en_yakin_sayimla_eslesir_her_sayim_bir_kez_kullanilir():
    # İki kişi art arda girdi; sistem ikisini de saydı. Her gerçek geçiş kendi sayımına eşlenmeli.
    s = eslestir(_o((1.0, G), (2.0, G)), _o((1.9, G), (2.6, G)))
    assert (s["dogru"], s["kacirilan"], s["fazladan"]) == (2, 0, 0)


def test_bos_testte_oran_yok():
    s = eslestir([], [])
    assert s["duyarlilik"] is None and s["kesinlik"] is None
    assert "Duyarlılık   : -" in rapor_metni(s)


def test_sayac_artislari_olay_olur():
    t = DogrulukTesti(baslangic=100.0)
    t.sayac_guncelle({"giren_toplam": 0, "cikan_toplam": 0}, 100.5)
    t.sayac_guncelle({"giren_toplam": 2, "cikan_toplam": 0}, 103.0)  # bir turda iki giriş
    t.sayac_guncelle({"giren_toplam": 2, "cikan_toplam": 1}, 104.0)
    t.sayac_guncelle({}, 105.0)  # sonuç boşsa değişiklik yok
    assert t.sayilan == _o((3.0, G), (3.0, G), (4.0, C))


def test_gercek_isaret_ve_geri_alma():
    t = DogrulukTesti(baslangic=10.0)
    t.gercek_ekle(G, 12.0)
    t.gercek_ekle(C, 13.0)
    assert t.geri_al() == Olay(3.0, C)
    assert t.gercek == _o((2.0, G))
    assert "giren 1, çıkan 0" in t.ekran_notu()
    with pytest.raises(ValueError):
        t.gercek_ekle("yukari", 14.0)


def test_rapor_sadece_sayi_ve_zaman_icerir(tmp_path):
    t = DogrulukTesti(baslangic=0.0)
    t.gercek_ekle(G, 1.0)
    t.sayac_guncelle({"giren_toplam": 1, "cikan_toplam": 0}, 1.5)
    yol = t.raporla({"merkez_id": "M01"}, klasor=tmp_path)
    veri = json.loads(open(yol, encoding="utf-8").read())
    assert veri["sonuc"]["dogru"] == 1 and veri["meta"]["merkez_id"] == "M01"
    assert set(veri["olaylar"]["gercek"][0]) == {"zaman", "yon"}, "görüntüye ait alan olmamalı"


def test_dogruluk_secenegi():
    assert run._argumanlar(["--dogruluk"]).dogruluk is True
    assert run._argumanlar([]).dogruluk is False


# --- #51: yön bazında oranlar ve güven aralığı ------------------------------------------------


def test_wilson_araligi_orani_kapsar_ve_ornek_buyudukce_daralir():
    from modules.kamera.dogruluk import wilson

    kucuk, buyuk = wilson(9, 10), wilson(90, 100)
    assert kucuk[0] <= 0.9 <= kucuk[1] and buyuk[0] <= 0.9 <= buyuk[1]
    assert buyuk[1] - buyuk[0] < kucuk[1] - kucuk[0], "çok geçişte aralık daralmalı"
    assert wilson(0, 0) is None
    assert wilson(10, 10)[1] == 1.0 and wilson(10, 10)[0] < 1.0, "hepsi doğru olsa da alt sınır %100 değil"
    assert wilson(9, 10, guven=0.95)[0] < kucuk[0], "daha yüksek güven daha geniş aralık"


def test_wilson_bilinen_deger():
    # 9/10, %80 (z = 1.28155, z² = 1.6424): payda 1.16424, merkez 0.98212 / 1.16424 = 0.84357,
    # yarı genişlik 1.28155 * sqrt(0.009 + 0.004106) / 1.16424 = 0.12602 -> [0.7176, 0.9696]
    from modules.kamera.dogruluk import wilson

    assert wilson(9, 10) == pytest.approx([0.718, 0.970], abs=0.001)


def test_yon_bazinda_ayri_oranlar():
    # Girişler hep doğru; çıkışlardan biri kaçırıldı, biri çift sayıldı.
    gercek = _o((1, G), (5, G), (9, C), (13, C), (17, C))
    sayilan = _o((1.2, G), (5.3, G), (9.2, C), (9.8, C), (13.1, C))
    s = eslestir(gercek, sayilan)
    giris, cikis = s["yon"][G], s["yon"][C]
    assert (giris["dogru"], giris["kacirilan"], giris["fazladan"]) == (2, 0, 0)
    assert (cikis["gercek"], cikis["sayilan"], cikis["dogru"]) == (3, 3, 2)
    assert (cikis["kacirilan"], cikis["fazladan"]) == (1, 1)
    assert giris["duyarlilik"] == 1.0 and cikis["duyarlilik"] == pytest.approx(0.667, abs=0.001)


def test_yon_hatasi_gercek_yonde_kacirilmis_sayilan_yonde_fazladan():
    s = eslestir(_o((1, G)), _o((1.2, C)))
    assert s["yon"][G]["kacirilan"] == 1 and s["yon"][C]["fazladan"] == 1


def test_gercek_katsayi_araligi_kesinlik_bolu_duyarlilik():
    gercek = _o(*[(i * 5, G) for i in range(10)])
    sayilan = _o(*[(i * 5 + 0.3, G) for i in range(9)])  # 1 kaçırıldı, fazladan yok
    k = eslestir(gercek, sayilan)["yon"][G]["gercek_katsayi"]
    assert k[0] < 10 / 9 < k[1], "nokta tahmini (1 / 0.9) aralığın içinde olmalı"
    assert k[0] <= 1.0, "fazladan sayım ihtimali de aralıkta kalır"


def test_hic_dogru_yoksa_katsayi_yok_ve_rapor_cokmez():
    s = eslestir(_o((1, G)), [])
    assert s["yon"][G]["gercek_katsayi"] is None
    assert "UYARI" in rapor_metni(s), "az örnek uyarısı yazılmalı"


def test_rapora_izleme_ve_tespit_hizi_girer(tmp_path):
    t = DogrulukTesti(baslangic=100.0)
    izleme = [{"t": 100.0 + i * 0.25, "kutular": [], "olaylar": []} for i in range(9)]  # 2 sn'de 8 aralık
    veri = json.loads(open(t.raporla(klasor=tmp_path, izleme=izleme), encoding="utf-8").read())
    assert veri["meta"]["tespit_hizi_tur_sn"] == 4.0
    assert veri["izleme"][0]["t"] == 0.0 and veri["izleme"][-1]["t"] == 2.0, "zaman testin başına göre"

"""Rol 1 — Sayım doğruluğu testi: çizgiden gerçekten geçenleri sistemin ne kadar doğru saydığı.

Yöntem (webcam ile, elle doğru cevap):
- python -m modules.kamera.run --dogruluk
- Bir kişi (gözlemci) her GERÇEK geçişte tuşa basar: g = gerçek giriş, u = gerçek çıkış, z = son işareti geri al.
- Sistem kendi saydığı geçişleri zamanıyla kaydeder (giren_toplam / cikan_toplam artışları).
- Çıkışta iki liste eşleştirilir: aynı yönde ve en fazla PENCERE_SN saniye arayla olan bir çift "doğru" sayılır.
  Eşleşmeyen gerçek geçiş "kaçırılan", eşleşmeyen sayım "fazladan" (ör. çift sayım, yanlış alarm), pencere içinde
  ters yönde eşleşen çift "yön hatası" olur.

Yön bazında (#51): giriş ve çıkış için ayrı duyarlılık ve kesinlik, her biri config.GUVEN_DUZEYI (%80) Wilson
güven aralığıyla. Az geçişle ölçülen oran belirsizdir; aralık bunu gösterir ve sayımın aralıkla verilmesinin
(iceride_min / iceride_max) girdisidir. "gercek_katsayi": sistemin saydığı 1 geçişe karşılık gelen tahmini
gerçek geçiş (kesinlik / duyarlılık), aralık olarak.

Gizlilik: sadece zamanlar ve sayılar tutulur; görüntüye ait hiçbir şey yok. Rapor data/raw/cache/ altına
(repoya girmez) JSON olarak yazılır.

Sınır: Doğru cevap gözlemcinin tuşuna dayanır; geç ya da yanlış basılan tuş sonucu etkiler. Pencere bu yüzden
birkaç saniye geniştir. Sonuç bu kamera, bu açı ve bu ışık için geçerlidir; genel bir doğruluk iddiası değildir.
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import NamedTuple

import config
from modules.ortak.io import CACHE_DIR, simdi_iso, yaz_json

PENCERE_SN = 2.0  # gerçek geçiş ile sayım arasındaki en büyük zaman farkı (tuş gecikmesi + ölü bölge)
YONLER = ("giren", "cikan")
YON_ADI = {"giren": "Giriş", "cikan": "Çıkış"}
ORNEK_UYARI = 20  # bir yönde bundan az gerçek geçiş varsa raporda "örnek az" uyarısı


class Olay(NamedTuple):
    zaman: float  # saniye (time.monotonic ya da testin başından beri)
    yon: str  # "giren" | "cikan"


def _acgozlu_esle(a: list[Olay], b: list[Olay], ayni_yon: bool, pencere: float) -> list[tuple[int, int]]:
    """Zaman farkı en küçük çiftten başlayarak, her olay en fazla bir kez kullanılarak eşleştirir."""
    adaylar = sorted(
        (abs(x.zaman - y.zaman), i, j)
        for i, x in enumerate(a)
        for j, y in enumerate(b)
        if (x.yon == y.yon) == ayni_yon and abs(x.zaman - y.zaman) <= pencere
    )
    kullanilan_a: set[int] = set()
    kullanilan_b: set[int] = set()
    ciftler = []
    for _, i, j in adaylar:
        if i in kullanilan_a or j in kullanilan_b:
            continue
        kullanilan_a.add(i)
        kullanilan_b.add(j)
        ciftler.append((i, j))
    return ciftler


def _say(olaylar: list[Olay]) -> dict:
    return {yon: sum(o.yon == yon for o in olaylar) for yon in YONLER} | {"toplam": len(olaylar)}


def _oran(pay: int, payda: int) -> float | None:
    return round(pay / payda, 3) if payda else None


def wilson(k: int, n: int, guven: float | None = None) -> list[float] | None:
    """k/n oranı için Wilson güven aralığı [alt, üst]; n = 0 ise None. Küçük örnekte normal yaklaşımdan güvenilir."""
    if n <= 0:
        return None
    z = NormalDist().inv_cdf(0.5 + (config.GUVEN_DUZEYI if guven is None else guven) / 2)
    p = k / n
    payda = 1 + z * z / n
    merkez = (p + z * z / (2 * n)) / payda
    yari = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / payda
    return [round(max(0.0, merkez - yari), 3), round(min(1.0, merkez + yari), 3)]


def _katsayi(kesinlik_araligi: list[float] | None, duyarlilik_araligi: list[float] | None) -> list[float] | None:
    """Sayılan 1 geçiş için tahmini gerçek geçiş aralığı: kesinlik / duyarlılık (en kötü uçlarla)."""
    if not kesinlik_araligi or not duyarlilik_araligi or duyarlilik_araligi[0] <= 0:
        return None  # hiç doğru sayım yoksa üst sınır belirsiz
    (kes_alt, kes_ust), (duy_alt, duy_ust) = kesinlik_araligi, duyarlilik_araligi
    return [round(kes_alt / duy_ust, 3), round(kes_ust / duy_alt, 3)]


def _yon_ozeti(yon: str, gercek: list[Olay], sayilan: list[Olay], dogru: list[tuple[int, int]]) -> dict:
    """Bir yön için: yön hatası, gerçek yönünde kaçırılmış, sayılan yönünde fazladan sayılır."""
    n_gercek = sum(o.yon == yon for o in gercek)
    n_sayilan = sum(o.yon == yon for o in sayilan)
    k = sum(gercek[i].yon == yon for i, _ in dogru)
    duy, kes = wilson(k, n_gercek), wilson(k, n_sayilan)
    return {
        "gercek": n_gercek,
        "sayilan": n_sayilan,
        "dogru": k,
        "kacirilan": n_gercek - k,
        "fazladan": n_sayilan - k,
        "duyarlilik": _oran(k, n_gercek),
        "duyarlilik_araligi": duy,
        "kesinlik": _oran(k, n_sayilan),
        "kesinlik_araligi": kes,
        "gercek_katsayi": _katsayi(kes, duy),
    }


def eslestir(gercek: list[Olay], sayilan: list[Olay], pencere: float = PENCERE_SN) -> dict:
    """Gerçek geçişlerle sistemin saydıklarını karşılaştırır; sadece sayılar döner."""
    dogru = _acgozlu_esle(gercek, sayilan, ayni_yon=True, pencere=pencere)
    kalan_g = [o for i, o in enumerate(gercek) if i not in {i for i, _ in dogru}]
    kalan_s = [o for j, o in enumerate(sayilan) if j not in {j for _, j in dogru}]
    yon_hatasi = _acgozlu_esle(kalan_g, kalan_s, ayni_yon=False, pencere=pencere)
    kacirilan = len(kalan_g) - len(yon_hatasi)
    fazladan = len(kalan_s) - len(yon_hatasi)
    g, s = _say(gercek), _say(sayilan)
    return {
        "pencere_sn": pencere,
        "gercek": g,
        "sayilan": s,
        "dogru": len(dogru),
        "kacirilan": kacirilan,
        "fazladan": fazladan,
        "yon_hatasi": len(yon_hatasi),
        # Duyarlılık: gerçek geçişlerin ne kadarı doğru sayıldı. Kesinlik: sayılanların ne kadarı gerçekti.
        "duyarlilik": _oran(len(dogru), g["toplam"]),
        "kesinlik": _oran(len(dogru), s["toplam"]),
        # Toplamdaki sapma (yanlışlar birbirini götürebilir; asıl ölçü duyarlılık ve kesinlik)
        "toplam_farki": {yon: s[yon] - g[yon] for yon in YONLER},
        "guven_duzeyi": config.GUVEN_DUZEYI,
        "yon": {yon: _yon_ozeti(yon, gercek, sayilan, dogru) for yon in YONLER},
    }


def _yuzde(oran: float | None) -> str:
    return "-" if oran is None else f"%{oran * 100:.0f}"


def _aralik(aralik: list[float] | None) -> str:
    return "" if not aralik else f" (%{aralik[0] * 100:.0f}–%{aralik[1] * 100:.0f})"


def _yon_satirlari(sonuc: dict) -> list[str]:
    satirlar = [f"--- Yön bazında (%{sonuc['guven_duzeyi'] * 100:.0f} güven aralığı) ---"]
    for yon in YONLER:
        y = sonuc["yon"][yon]
        satirlar.append(
            f"{YON_ADI[yon]:<6}: gerçek {y['gercek']}, sayılan {y['sayilan']}, doğru {y['dogru']} | "
            f"duyarlılık {_yuzde(y['duyarlilik'])}{_aralik(y['duyarlilik_araligi'])}, "
            f"kesinlik {_yuzde(y['kesinlik'])}{_aralik(y['kesinlik_araligi'])}"
        )
        if y["gercek_katsayi"]:
            alt, ust = y["gercek_katsayi"]
            satirlar.append(f"        sayılan 100 {YON_ADI[yon].lower()} ≈ gerçekte {alt * 100:.0f}–{ust * 100:.0f}")
        if y["gercek"] < ORNEK_UYARI:
            satirlar.append(f"        UYARI: {y['gercek']} gerçek geçiş az (en az {ORNEK_UYARI}); aralık geniş")
    return satirlar


def rapor_metni(sonuc: dict) -> str:
    g, s = sonuc["gercek"], sonuc["sayilan"]
    return "\n".join([
        "=== Sayım doğruluğu ===",
        f"Gerçek geçiş : {g['toplam']} (giren {g['giren']}, çıkan {g['cikan']})",
        f"Sistem saydı : {s['toplam']} (giren {s['giren']}, çıkan {s['cikan']})",
        f"Doğru        : {sonuc['dogru']}  (aynı yön, ±{sonuc['pencere_sn']:g} sn)",
        f"Kaçırılan    : {sonuc['kacirilan']}",
        f"Fazladan     : {sonuc['fazladan']}",
        f"Yön hatası   : {sonuc['yon_hatasi']}",
        f"Duyarlılık   : {_yuzde(sonuc['duyarlilik'])}  (gerçek geçişlerin doğru sayılanı)",
        f"Kesinlik     : {_yuzde(sonuc['kesinlik'])}  (sayımların gerçek olanı)",
        *(_yon_satirlari(sonuc) if "yon" in sonuc else []),
    ])


class DogrulukTesti:
    """run.py döngüsünde kullanılır: gerçek işaretleri ve sistemin sayım artışlarını zamanıyla toplar."""

    def __init__(self, baslangic: float) -> None:
        self.baslangic = baslangic
        self.gercek: list[Olay] = []
        self.sayilan: list[Olay] = []
        self._onceki = {"giren": 0, "cikan": 0}

    def gercek_ekle(self, yon: str, zaman: float) -> None:
        if yon not in YONLER:
            raise ValueError(yon)
        self.gercek.append(Olay(zaman - self.baslangic, yon))

    def geri_al(self) -> Olay | None:
        return self.gercek.pop() if self.gercek else None

    def sayac_guncelle(self, sonuc: dict, zaman: float) -> None:
        """Sayac sonucundaki toplam artışlarını olay olarak kaydeder (bir turda birden fazla artış olabilir)."""
        for yon, alan in (("giren", "giren_toplam"), ("cikan", "cikan_toplam")):
            simdi = int(sonuc.get(alan, self._onceki[yon]))
            for _ in range(max(0, simdi - self._onceki[yon])):
                self.sayilan.append(Olay(zaman - self.baslangic, yon))
            self._onceki[yon] = simdi

    def ekran_notu(self) -> str:
        g = _say(self.gercek)
        return (
            f"DOĞRULUK TESTİ · g: gerçek giriş, u: gerçek çıkış, z: geri al · "
            f"işaretlenen giren {g['giren']}, çıkan {g['cikan']}"
        )

    def sonuc(self) -> dict:
        return eslestir(self.gercek, self.sayilan)

    def raporla(self, ek: dict | None = None, klasor=CACHE_DIR, izleme: list[dict] | None = None) -> str:
        """Raporu ekrana yazar, data/raw/cache/ altına JSON kaydeder; JSON yolunu döner.

        izleme: Sayac.izleme (tur başına kutu özeti ve sayım/devralma olayları); zamanı testin başına göre yazılır.
        """
        sonuc = self.sonuc()
        print(rapor_metni(sonuc))
        veri = {
            "meta": {"uretici": "rol1", "zaman": simdi_iso(), "test": "sayim_dogrulugu", **(ek or {})},
            "sonuc": sonuc,
            "olaylar": {
                "gercek": [o._asdict() for o in self.gercek],
                "sayilan": [o._asdict() for o in self.sayilan],
            },
        }
        if izleme:
            sure = izleme[-1]["t"] - izleme[0]["t"]
            veri["meta"]["tespit_hizi_tur_sn"] = round((len(izleme) - 1) / sure, 1) if sure > 0 else None
            veri["izleme"] = [{**tur, "t": round(tur["t"] - self.baslangic, 2)} for tur in izleme]
            print(f"[dogruluk] Tespit hızı: {veri['meta']['tespit_hizi_tur_sn']} tur/sn")
        ad = f"sayim_dogrulugu_{veri['meta']['zaman'].replace(':', '').replace('-', '')}.json"
        yol = yaz_json(ad, veri, klasor=klasor)
        print(f"[dogruluk] Rapor: {yol}")
        return str(yol)

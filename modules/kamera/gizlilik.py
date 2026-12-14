"""Rol 1 — KVKK uyumlu kamera yardımcıları.

Kural (CLAUDE.md 5.1): kare yalnızca bellekte işlenir; diske yazılmaz, ağa gönderilmez.
Dışarı çıkan tek şey sayılardır. Bulanıklaştırma kareye yapılan ilk işlemdir.

Yüz tespiti (sonuçlar birleştirilir):
- Birincil: MediaPipe Tasks FaceDetector (blaze_face_short_range, data/raw/models/ altında).
  Model yoksa ya da yüklenemezse OpenCV Haar frontalface (internet gerektirmez).
- Her iki durumda da Haar profileface; kare yatay aynalanıp ikinci kez çalıştırılarak iki yön de yakalanır.
- Yapışkan sansür: bir yüz kaybolursa son kutusu YAPISKAN_KARE kare boyunca genişletilerek bulanık kalır.

Tek başına test: python -m modules.kamera.gizlilik   (q: çıkış, k: kutuları aç/kapat)
"""
from __future__ import annotations

import textwrap
import weakref
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

HEDEF_GENISLIK = 640

KOK = Path(__file__).resolve().parents[2]
MODEL_YOLU = KOK / "data" / "raw" / "models" / "blaze_face_short_range.tflite"
MP_MIN_GUVEN = 0.3  # düşük tutuldu: gizlilikte bir yüzü kaçırmak, fazladan bulanıklaştırmaktan kötü

HAAR_OLCEK = 1.1  # detectMultiScale scaleFactor
HAAR_KOMSU = 5  # minNeighbors; düşürmek daha çok yakalar ama yanlış alarm artar
HAAR_MIN_BOYUT = 30  # piksel; 640 px karede bundan küçük yüz aranmaz
BIRLESTIRME_IOU = 0.2  # bu kadar örtüşen kutular (ör. ön + profil) tek kutuda birleşir
AYNI_YUZ_IOU = 0.3  # MediaPipe ile bu kadar örtüşen profil kutusu aynı yüz sayılır ve atılır

YAPISKAN_KARE = 15  # kaybolan yüz kaç kare daha bulanık tutulur (~0,5 sn @30 fps). Tracker kurulurken okunur.
YAPISKAN_GENISLETME = 0.25  # hatırlanan kutu, baş hareket etmiş olabileceği için her yönde bu oranda büyütülür

KUTU_GENISLETME = 0.20  # yüz kutusu her yönde %20 büyütülür (saç, kulak, çene kalsın)
PIKSEL_BLOK_SAYISI = 8  # bölge en fazla 8x8 bloğa küçültülüp geri büyütülür (yüz hatları seçilmesin)
GAUSS_MIN_CEKIRDEK = 31  # Gauss çekirdeği en az bu; büyük bölgelerde bölge boyunun 1/4'üne çıkar
BAS_ORANI = 0.25  # kişi kutusunun üstten bu oranı baş bölgesi sayılır
BAS_MIN_YUKSEKLIK = 40  # piksel; uzaktaki (küçük) kişilerde baş bölgesi bundan kısa olmaz

# Demo görünümü (renkler BGR)
DEMO_PANEL_GENISLIK = 420  # sağdaki "Sunucuya giden veri" paneli
DEMO_MIN_YUKSEKLIK = 480  # kare daha kısaysa pencere bu yüksekliğe tamamlanır (JSON sığsın)
DEMO_KENAR = 16
DEMO_SAYAC_SERIDI = 64  # üstteki sayaç şeridinin yüksekliği
DEMO_NOT_SERIDI = 28  # alttaki gizlilik notu şeridinin yüksekliği
DEMO_ARKA = (32, 27, 24)
DEMO_PANEL_ARKA = (48, 40, 34)
DEMO_YAZI = (240, 240, 240)
DEMO_SOLUK = (170, 170, 170)
DEMO_JSON = (160, 230, 160)
DEMO_CIZGI = (0, 0, 255)
DEMO_GIREN = (120, 220, 120)
DEMO_CIKAN = (120, 160, 255)
DEMO_ICERIDE = (255, 210, 120)
JSON_PUNTO = 15
JSON_SATIR = 17
DEMO_NOT = (90, 200, 255)  # sentetik notu: amber
NOT_PUNTO = 14
NOT_SATIR = 18
NOT_SATIR_KARAKTER = 50  # orantılı fontta panele sığan yaklaşık harf sayısı

Kutu = tuple[int, int, int, int]  # x, y, genişlik, yükseklik


class SansurKutusu(NamedTuple):
    """Bulanıklaştırılan bölge. kaynak: "mediapipe" | "haar" | "profil" | "yapiskan"."""

    x: int
    y: int
    g: int
    h: int
    kaynak: str


# --- Kutu yardımcıları -------------------------------------------------------


def _buyut(kutu: Kutu, oran: float) -> Kutu:
    x, y, g, h = kutu
    dx, dy = int(g * oran), int(h * oran)
    return x - dx, y - dy, g + 2 * dx, h + 2 * dy


def _kirp(kutu: Kutu, kare_g: int, kare_y: int) -> Kutu:
    x, y, g, h = kutu
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(kare_g, x + g), min(kare_y, y + h)
    return x0, y0, x1 - x0, y1 - y0


def _kesisim(a: Kutu, b: Kutu) -> int:
    g = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, g) * max(0, h)


def _iou(a: Kutu, b: Kutu) -> float:
    ortak = _kesisim(a, b)
    return ortak / (a[2] * a[3] + b[2] * b[3] - ortak + 1e-9)


def _birlesim(a: Kutu, b: Kutu) -> Kutu:
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x0, y0, x1 - x0, y1 - y0


def _ayni_yuz(a: Kutu, b: Kutu) -> bool:
    """İki tespit aynı yüz mü: belirgin örtüşme ya da birinin merkezi ötekinin içinde."""
    cx, cy = a[0] + a[2] / 2, a[1] + a[3] / 2
    return _iou(a, b) > AYNI_YUZ_IOU or (b[0] <= cx <= b[0] + b[2] and b[1] <= cy <= b[1] + b[3])


def _birlestir(adaylar: list[tuple[Kutu, str]]) -> list[tuple[Kutu, str]]:
    """Örtüşen tespitleri (ör. aynı yüz için ön + profil) kapsayan tek kutuya indirger."""
    sonuc: list[tuple[Kutu, str]] = []
    for kutu, kaynak in adaylar:
        for i, (mevcut, mevcut_kaynak) in enumerate(sonuc):
            if _iou(kutu, mevcut) > BIRLESTIRME_IOU:
                sonuc[i] = (_birlesim(kutu, mevcut), mevcut_kaynak)
                break
        else:
            sonuc.append((kutu, kaynak))
    return sonuc


# --- Yüz tespiti --------------------------------------------------------------


def _cascade_yukle(dosya: str) -> cv2.CascadeClassifier:
    """Haar cascade yükler; yüklenemezse RuntimeError.

    OpenCV 5'te cv2.CascadeClassifier ana modülde yok (#8); AttributeError da aynı hataya çevrilir.
    """
    try:
        yol = cv2.data.haarcascades + dosya
        cascade = cv2.CascadeClassifier(yol)
    except AttributeError as hata:
        raise RuntimeError(f"bu OpenCV sürümünde ({cv2.__version__}) Haar cascade yok: {hata}") from hata
    if cascade.empty():
        raise RuntimeError(f"Haar cascade yüklenemedi: {yol}")
    return cascade


def _yuz_tespiti_yok(neden: str) -> SystemExit:
    # Gizlilik: hiçbir yüz dedektörü yoksa çalışmayı reddederiz; yüzü sansürsüz bırakan bir yol yok.
    return SystemExit(f"Yüz tespiti kullanılamıyor, ham görüntü gösterilmez: {neden}")


def _haar_calistir(cascade: cv2.CascadeClassifier, gri: np.ndarray) -> list[Kutu]:
    kutular = cascade.detectMultiScale(
        gri, scaleFactor=HAAR_OLCEK, minNeighbors=HAAR_KOMSU, minSize=(HAAR_MIN_BOYUT, HAAR_MIN_BOYUT)
    )
    return [tuple(int(v) for v in k) for k in kutular]


class _YuzBulucu:
    """MediaPipe (yoksa Haar ön) + Haar profil (iki yön). İlk kullanımda bir kez kurulur.

    Haar yüklenemezse (ör. OpenCV 5, #8) MediaPipe ile devam edilir, profil katmanı atlanır.
    Ne MediaPipe ne Haar ön yüklenebiliyorsa SystemExit: yüz katmanı olmadan çalışılmaz.
    """

    def __init__(self) -> None:
        self._mp_detector = None
        self._haar_on = None
        self._haar_profil = None
        try:
            self._haar_profil = _cascade_yukle("haarcascade_profileface.xml")
            profil = " + Haar profil"
        except RuntimeError as hata:
            profil = f" (Haar profil yok: {hata})"
        try:
            self._mediapipe_kur()
            self.yontem = "mediapipe"
            print(f"[kamera] Yüz tespiti: MediaPipe Tasks FaceDetector ({MODEL_YOLU.name}){profil}")
        except Exception as mp_hata:  # model yok, paket yok ya da yüklenemedi
            try:
                self._haar_on = _cascade_yukle("haarcascade_frontalface_default.xml")
            except RuntimeError as haar_hata:
                raise _yuz_tespiti_yok(f"MediaPipe: {mp_hata}; Haar: {haar_hata}") from haar_hata
            self.yontem = "haar"
            print(f"[kamera] Yüz tespiti: OpenCV Haar ön{profil} (MediaPipe kullanılamadı: {mp_hata})")

    def _mediapipe_kur(self) -> None:
        if not MODEL_YOLU.exists():
            raise FileNotFoundError(f"model yok: {MODEL_YOLU.relative_to(KOK)}")
        from mediapipe.tasks.python import BaseOptions, vision

        # Dosya yolu yerine bayt veriyoruz: Windows'ta Türkçe karakterli yollarda sorun çıkmasın.
        secenekler = vision.FaceDetectorOptions(
            base_options=BaseOptions(model_asset_buffer=MODEL_YOLU.read_bytes()),
            running_mode=vision.RunningMode.IMAGE,
            min_detection_confidence=MP_MIN_GUVEN,
        )
        self._mp_detector = vision.FaceDetector.create_from_options(secenekler)

    def bul(self, kare: np.ndarray) -> list[tuple[Kutu, str]]:
        adaylar: list[tuple[Kutu, str]] = []
        if self.yontem == "mediapipe":
            try:
                adaylar += [(k, "mediapipe") for k in self._mediapipe_bul(kare)]
            except Exception as hata:  # çalışırken bozulursa demo durmasın
                print(f"[kamera] MediaPipe hata verdi, Haar ön'e geçiliyor: {hata}")
                try:
                    self._haar_on = _cascade_yukle("haarcascade_frontalface_default.xml")
                except RuntimeError as haar_hata:
                    raise _yuz_tespiti_yok(f"MediaPipe: {hata}; Haar: {haar_hata}") from haar_hata
                self.yontem = "haar"

        gri = cv2.equalizeHist(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY))
        if self.yontem == "haar":
            adaylar += [(k, "haar") for k in _haar_calistir(self._haar_on, gri)]
        profiller = self._profil_bul(gri) if self._haar_profil is not None else []
        if self.yontem == "mediapipe":
            # MediaPipe kutusu yüze sıkı oturur; onunla büyük ölçüde örtüşen profil kutusu AYNI yüzdür ve birleşime
            # girerse sansürü gereksiz büyütür, o yüzden atılır. Sadece kenardan değen profil ise yandaki başka bir
            # kişinin (ör. kapıda üst üste binen, yana dönük) yüzü olabilir: kalır ve sansürlenir.
            mp_kutulari = [k for k, _ in adaylar]
            profiller = [p for p in profiller if not any(_ayni_yuz(p, m) for m in mp_kutulari)]
        adaylar += [(k, "profil") for k in profiller]
        return _birlestir(adaylar)

    def _mediapipe_bul(self, kare: np.ndarray) -> list[Kutu]:
        import mediapipe as mp

        rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
        sonuc = self._mp_detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        return [
            (d.bounding_box.origin_x, d.bounding_box.origin_y, d.bounding_box.width, d.bounding_box.height)
            for d in sonuc.detections
        ]

    def _profil_bul(self, gri: np.ndarray) -> list[Kutu]:
        # Haar profil modeli tek yöne bakan yüzü tanır; diğer yön için kareyi aynalayıp kutuyu geri çeviriyoruz.
        kare_g = gri.shape[1]
        kutular = _haar_calistir(self._haar_profil, gri)
        for x, y, g, h in _haar_calistir(self._haar_profil, cv2.flip(gri, 1)):
            kutular.append((kare_g - x - g, y, g, h))
        return kutular


class _YapiskanSansur:
    """Kaybolan yüzün kutusunu `sure` kare boyunca, genişletilmiş hâliyle bulanık tutar."""

    def __init__(self, sure: int) -> None:
        self.sure = sure
        self._izler: list[tuple[Kutu, str, int]] = []  # (kutu, kaynak, kaç karedir görülmedi)

    def guncelle(self, tespitler: list[tuple[Kutu, str]]) -> list[tuple[Kutu, str]]:
        yeni = [(kutu, kaynak, 0) for kutu, kaynak in tespitler]
        for kutu, kaynak, yas in self._izler:
            # Bu karede aynı yerde bir tespit varsa iz yenilenmiş sayılır; yoksa yaşlanarak hatırlanır.
            if yas < self.sure and not any(_kesisim(kutu, t) > 0 for t, _ in tespitler):
                yeni.append((kutu, kaynak, yas + 1))
        self._izler = yeni
        return [
            (kutu, kaynak) if yas == 0 else (_buyut(kutu, YAPISKAN_GENISLETME), "yapiskan")
            for kutu, kaynak, yas in yeni
        ]


_bulucu: _YuzBulucu | None = None
_yapiskan: _YapiskanSansur | None = None


def _yuz_bulucu() -> _YuzBulucu:
    global _bulucu
    if _bulucu is None:
        _bulucu = _YuzBulucu()
    return _bulucu


def _yapiskan_sansur() -> _YapiskanSansur:
    global _yapiskan
    if _yapiskan is None:
        _yapiskan = _YapiskanSansur(YAPISKAN_KARE)
    return _yapiskan


def tespit_yontemi() -> str:
    """Çalışan birincil yüz tespit yöntemi: "mediapipe" ya da "haar" (profil her zaman eklenir)."""
    return _yuz_bulucu().yontem


# --- Sözleşme fonksiyonları -----------------------------------------------------


def kare_al(cap: cv2.VideoCapture) -> np.ndarray | None:
    """Webcam'den bir kare alır ve 640 px genişliğe ölçekler. Kare alınamazsa None."""
    ok, kare = cap.read()
    if not ok or kare is None:
        return None
    y, g = kare.shape[:2]
    if g != HEDEF_GENISLIK:
        yeni_y = round(y * HEDEF_GENISLIK / g)
        kare = cv2.resize(kare, (HEDEF_GENISLIK, yeni_y), interpolation=cv2.INTER_AREA)
    return kare


def _bolgeyi_anonimlestir(bolge: np.ndarray) -> np.ndarray:
    h, g = bolge.shape[:2]
    # INTER_AREA blok içini ortalar: her blok tek renk olur, yüz hattı bilgisi kalmaz.
    kucuk = cv2.resize(bolge, (min(PIKSEL_BLOK_SAYISI, g), min(PIKSEL_BLOK_SAYISI, h)), interpolation=cv2.INTER_AREA)
    pikselli = cv2.resize(kucuk, (g, h), interpolation=cv2.INTER_NEAREST)
    cekirdek = max(GAUSS_MIN_CEKIRDEK, max(g, h) // 4) | 1  # | 1: çekirdek tek sayı olmalı
    return cv2.GaussianBlur(pikselli, (cekirdek, cekirdek), 0)


_KAYNAK_ONCELIGI = ("mediapipe", "haar", "profil", "yapiskan")


def _kesisenleri_birlestir(bolgeler: list[tuple[Kutu, frozenset[str]]]) -> list[tuple[Kutu, frozenset[str]]]:
    """Kesişen bölgeleri, hepsini kapsayan tek dikdörtgende toplar (birleşen yeni kesişim kalmayana kadar).

    Üst üste binen iki bölge ayrı ayrı pikselleştirilirse blok ızgaraları kayar ve yüz yamalı görünür;
    birleşik bölge tek seferde anonimleştirilince sansür tek ve düzgün olur. Kaynak kümeleri de birleşir.
    """
    bolgeler = list(bolgeler)
    degisti = True
    while degisti:
        degisti = False
        for i in range(len(bolgeler)):
            for j in range(i + 1, len(bolgeler)):
                (a, ka), (b, kb) = bolgeler[i], bolgeler[j]
                if _kesisim(a, b) > 0:
                    bolgeler[i] = (_birlesim(a, b), ka | kb)
                    del bolgeler[j]
                    degisti = True
                    break
            if degisti:
                break
    return bolgeler


# Bu karede yüz katmanının bulanıklaştırdığı bölgeler. bas_bolgelerini_bulaniklastir() aynı karede (aynı dizi
# nesnesi) bunlarla kesişen baş bölgesini tek bölge olarak yeniden anonimleştirir. weakref: kare bellekten
# silinince kayıt da geçersiz olur; başka bir karenin yüz kutuları yanlışlıkla kullanılmaz.
_son_yuz_bolgeleri: tuple[weakref.ref, list[Kutu]] | None = None


def _bu_karenin_yuz_bolgeleri(kare: np.ndarray) -> list[Kutu]:
    if _son_yuz_bolgeleri is None or _son_yuz_bolgeleri[0]() is not kare:
        return []
    return _son_yuz_bolgeleri[1]


def yuzleri_bulaniklastir(kare: np.ndarray) -> tuple[np.ndarray, list[SansurKutusu]]:
    """bulaniklastir() ile aynı; ek olarak bulanıklaştırılan bölgeleri ve kaynaklarını da döner.

    Kesişen yüz kutuları (ör. MediaPipe + profil, yapışkan + yeni tespit) tek bölgede birleştirilir.
    """
    global _son_yuz_bolgeleri
    kare_y, kare_g = kare.shape[:2]
    adaylar = []
    for kutu, kaynak in _yapiskan_sansur().guncelle(_yuz_bulucu().bul(kare)):
        kirpik = _kirp(_buyut(kutu, KUTU_GENISLETME), kare_g, kare_y)
        if kirpik[2] > 0 and kirpik[3] > 0:
            adaylar.append((kirpik, frozenset({kaynak})))
    kutular: list[SansurKutusu] = []
    for (x, y, g, h), kaynaklar in _kesisenleri_birlestir(adaylar):
        # Yerinde değiştiriyoruz: bellekte yüzün net hâli kalmasın. Karenin geri kalanına dokunulmaz.
        kare[y : y + h, x : x + g] = _bolgeyi_anonimlestir(kare[y : y + h, x : x + g])
        baskin = next(k for k in _KAYNAK_ONCELIGI if k in kaynaklar)
        kutular.append(SansurKutusu(x, y, g, h, baskin))
    _son_yuz_bolgeleri = (weakref.ref(kare), [(k.x, k.y, k.g, k.h) for k in kutular])
    return kare, kutular


def bulaniklastir(kare: np.ndarray) -> np.ndarray:
    """Yüzleri bulur, kutuyu %20 genişletip pikselleştirme + Gauss uygular.

    Sadece yüz bölgeleri değişir, geri kalan net kalır. Yüz yoksa (ve hatırlanan yüz yoksa) kare aynen döner.
    Kare yerinde değiştirilir ve bellekte kalır.
    """
    return yuzleri_bulaniklastir(kare)[0]


def _yuzu_bulunan_kisiler(bantlar: list[Kutu], yuzler: list[Kutu]) -> set[int]:
    """Yüzü bu karede zaten sansürlenmiş kişilerin (bant) indeksleri.

    Her yüz EN FAZLA BİR kişiye verilir: bandıyla kesişen ve yüz merkezi kişinin genişliği içinde kalan
    adaylardan, bant merkezi yüz merkezine en yakın olana. Göğüste çıkan yanlış bir yüz bandla kesişmediği
    için kimseye sayılmaz. Kapıda üst üste binen iki kişide öndekinin yüzü sadece öndekine sayılır; yana dönük
    arkadakinin yüzü bulunamadıysa onun bandı uygulanmaya devam eder.
    """
    sahipli: set[int] = set()
    for yuz in yuzler:
        cx, cy = yuz[0] + yuz[2] / 2, yuz[1] + yuz[3] / 2
        adaylar = [
            (abs(cx - (bx + bg / 2)) + abs(cy - (by + bh / 2)), i)
            for i, (bx, by, bg, bh) in enumerate(bantlar)
            if bx <= cx <= bx + bg and _kesisim((bx, by, bg, bh), yuz) > 0
        ]
        if adaylar:
            sahipli.add(min(adaylar)[1])
    return sahipli


def bas_bolgelerini_bulaniklastir(kare: np.ndarray, kisi_kutulari) -> np.ndarray:
    """Her kişi kutusunun (x1, y1, x2, y2) üst %25'ini (en az 40 px) aynı yöntemle bulanıklaştırır.

    Yüz katmanının kaçırdığı yan dönük ve uzak yüzler için emniyet. Genişliğin tamamı alınır. Kare yerinde değişir.
    - Kişinin KENDİ yüzü bu karede yüz katmanınca zaten bulanıklaştırıldıysa bant uygulanmaz: kameraya yakın
      kişide kutu omuzları da kapsadığı için bant yüzden çok daha geniş olur ("gereğinden fazla sansür").
      Her yüz en fazla bir kişiye sayılır (_yuzu_bulunan_kisiler); üst üste binen iki kişide öndekinin yüzü
      arkadakinin bandını iptal etmez.
    - Bant, başka bir yüz bölgesiyle kesişirse ikisi tek bölge olarak bir kez anonimleştirilir (yamalı görüntü olmaz).
    """
    kare_y, kare_g = kare.shape[:2]
    yuzler = _bu_karenin_yuz_bolgeleri(kare)
    bantlar: list[Kutu] = []
    for x1, y1, x2, y2 in kisi_kutulari:
        # Kırpmadan önce, kutunun gerçek boyuna göre. Kutu 40 px'ten kısaysa bile 40 px kapatılır (gizlilik lehine).
        bas_yuksekligi = max(BAS_MIN_YUKSEKLIK, (float(y2) - float(y1)) * BAS_ORANI)
        bas_alt = float(y1) + bas_yuksekligi
        x1, x2 = max(0, int(x1)), min(kare_g, int(round(float(x2))))
        y1, y2 = max(0, int(y1)), min(kare_y, int(round(bas_alt)))
        if x2 > x1 and y2 > y1:
            bantlar.append((x1, y1, x2 - x1, y2 - y1))
    sansurlu = _yuzu_bulunan_kisiler(bantlar, yuzler)
    bas_bolgeleri = [b for i, b in enumerate(bantlar) if i not in sansurlu]
    if not bas_bolgeleri:
        return kare
    adaylar = [(b, frozenset({"bas"})) for b in bas_bolgeleri]
    adaylar += [(y, frozenset({"yuz"})) for y in yuzler]
    for (x, y, g, h), kaynaklar in _kesisenleri_birlestir(adaylar):
        if "bas" in kaynaklar:  # sadece yüz olan bölgeler zaten bulanık; dokunulmaz
            kare[y : y + h, x : x + g] = _bolgeyi_anonimlestir(kare[y : y + h, x : x + g])
    return kare


# --- Demo görünümü ----------------------------------------------------------------------


class _Yazi(NamedTuple):
    metin: str
    konum: tuple[int, int]  # sol üst köşe
    punto: int
    renk: tuple[int, int, int]  # BGR
    sabit_genislik: bool = False


_FONT_ADAYLARI = {
    True: ("consola.ttf", "DejaVuSansMono.ttf", "cour.ttf"),
    False: ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"),
}
_font_onbellek: dict[tuple[int, bool], object] = {}


def _font(punto: int, sabit_genislik: bool):
    anahtar = (punto, sabit_genislik)
    if anahtar not in _font_onbellek:
        from PIL import ImageFont

        for ad in _FONT_ADAYLARI[sabit_genislik]:
            try:
                _font_onbellek[anahtar] = ImageFont.truetype(ad, punto)
                break
            except OSError:
                continue
        else:
            _font_onbellek[anahtar] = ImageFont.load_default(size=punto)
    return _font_onbellek[anahtar]


_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ·", "cgiosuCGIOSU-")


def _yazilari_ciz(tuval: np.ndarray, yazilar: list[_Yazi]) -> np.ndarray:
    """Türkçe karakterler için Pillow ile yazar; Pillow yoksa ASCII'ye çevirip cv2.putText kullanır."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        for y in yazilar:
            x, ust = y.konum
            cv2.putText(tuval, y.metin.translate(_ASCII), (x, ust + y.punto), cv2.FONT_HERSHEY_SIMPLEX,
                        y.punto / 30, y.renk, 1, cv2.LINE_AA)
        return tuval
    resim = Image.fromarray(np.ascontiguousarray(tuval[:, :, ::-1]))
    kalem = ImageDraw.Draw(resim)
    for y in yazilar:
        kalem.text(y.konum, y.metin, font=_font(y.punto, y.sabit_genislik), fill=y.renk[::-1])
    return np.ascontiguousarray(np.asarray(resim)[:, :, ::-1])


def _json_satirlari(json_metni: str, maks_karakter: int, maks_satir: int) -> list[str]:
    satirlar: list[str] = []
    for satir in json_metni.splitlines() or [""]:
        girinti = len(satir) - len(satir.lstrip())
        while len(satir) > maks_karakter:  # uzun satırı, girintisini koruyarak böl
            satirlar.append(satir[:maks_karakter])
            satir = " " * (girinti + 2) + satir[maks_karakter:]
        satirlar.append(satir)
    if len(satirlar) > maks_satir:
        satirlar = satirlar[: maks_satir - 1] + ["…"]
    return satirlar


def demo_ciz(
    bulanik_kare: np.ndarray,
    cizgi_y: int,
    iceride: int,
    giren: int,
    cikan: int,
    json_metni: str,
    *,
    cizgi_yonu: str = "yatay",
    cizgi_x: int | None = None,
    not_metni: str | None = None,
) -> np.ndarray:
    """Tek pencerelik demo görüntüsü: solda bulanık kare + sanal çizgi + sayaçlar, sağda sunucuya giden JSON.

    Girdi kare değiştirilmez; yeni bir tuval döner. Yatay çizgi cizgi_y'de, dikey çizgi cizgi_x'te
    (verilmezse kare ortasında) çizilir. not_metni verilirse panelin altında vurgulu bir not olarak yazılır
    (ör. hangi merkezlerin sentetik olduğu).
    """
    h, w = bulanik_kare.shape[:2]
    yukseklik = max(h, DEMO_MIN_YUKSEKLIK)
    tuval = np.full((yukseklik, w + DEMO_PANEL_GENISLIK, 3), DEMO_ARKA, np.uint8)
    tuval[:h, :w] = bulanik_kare
    tuval[:, w:] = _json_paneli(json_metni, yukseklik, not_metni)

    # Sayaç şeridi (üstte) ve gizlilik notu (altta): okunabilsin diye yarı saydam koyu zemin
    ust, alt = DEMO_SAYAC_SERIDI, h - DEMO_NOT_SERIDI
    for y0, y1 in ((0, ust), (alt, h)):
        bant = tuval[y0:y1, :w]
        bant[:] = (bant * 0.35 + np.array(DEMO_ARKA) * 0.65).astype(np.uint8)

    # Sanal çizgi: dikeyse şeritlerin arasında kalır (sayaç yazılarını kesmesin)
    if cizgi_yonu == "dikey":
        x = w // 2 if cizgi_x is None else int(cizgi_x)
        cv2.line(tuval, (x, ust), (x, alt - 1), DEMO_CIZGI, 2)
    else:
        cv2.line(tuval, (0, int(cizgi_y)), (w - 1, int(cizgi_y)), DEMO_CIZGI, 2)

    # Pillow dönüşümü pahalı: yazıları sadece iki şerit üzerinde çiziyoruz.
    sutun = (w - 2 * DEMO_KENAR) // 3
    tuval[:ust, :w] = _yazilari_ciz(tuval[:ust, :w], [
        _Yazi(f"Giren {giren}", (DEMO_KENAR, 8), 30, DEMO_GIREN),
        _Yazi(f"Çıkan {cikan}", (DEMO_KENAR + sutun, 8), 30, DEMO_CIKAN),
        _Yazi(f"İçeride {iceride}", (DEMO_KENAR + 2 * sutun, 8), 30, DEMO_ICERIDE),
    ])
    tuval[alt:h, :w] = _yazilari_ciz(tuval[alt:h, :w], [
        _Yazi("Yüzler cihazda bulanıklaştırıldı · görüntü kaydedilmez", (DEMO_KENAR, 4), 15, DEMO_SOLUK),
    ])
    return tuval


_panel_onbellek: dict[tuple[str, int, str | None], np.ndarray] = {}


def _json_paneli(json_metni: str, yukseklik: int, not_metni: str | None = None) -> np.ndarray:
    """Sağ panel; JSON değişmedikçe yeniden çizilmez (JSON birkaç saniyede bir değişir)."""
    anahtar = (json_metni, yukseklik, not_metni)
    if anahtar not in _panel_onbellek:
        panel = np.full((yukseklik, DEMO_PANEL_GENISLIK, 3), DEMO_PANEL_ARKA, np.uint8)
        cv2.line(panel, (0, 0), (0, yukseklik - 1), DEMO_SOLUK, 1)
        yazilar = [
            _Yazi("Sunucuya giden veri", (DEMO_KENAR, DEMO_KENAR), 24, DEMO_YAZI),
            _Yazi("Görüntü yok, sadece sayılar", (DEMO_KENAR, DEMO_KENAR + 34), 15, DEMO_SOLUK),
        ]
        alt_sinir = yukseklik - DEMO_KENAR
        if not_metni:  # panelin altına, JSON'dan önce yer ayırarak
            not_satirlari = textwrap.wrap(not_metni, NOT_SATIR_KARAKTER)
            alt_sinir -= len(not_satirlari) * NOT_SATIR + 8
            for i, satir in enumerate(not_satirlari):
                yazilar.append(_Yazi(satir, (DEMO_KENAR, alt_sinir + 8 + i * NOT_SATIR), NOT_PUNTO, DEMO_NOT))
        json_ust = DEMO_KENAR + 62
        # Eş aralıklı fontta bir harf ~0,55 punto genişliğinde
        maks_karakter = int((DEMO_PANEL_GENISLIK - 2 * DEMO_KENAR) / (JSON_PUNTO * 0.55))
        maks_satir = (alt_sinir - json_ust) // JSON_SATIR
        for i, satir in enumerate(_json_satirlari(json_metni, maks_karakter, maks_satir)):
            yazilar.append(_Yazi(satir, (DEMO_KENAR, json_ust + i * JSON_SATIR), JSON_PUNTO, DEMO_JSON, True))
        _panel_onbellek.clear()  # sadece son paneli tut
        _panel_onbellek[anahtar] = _yazilari_ciz(panel, yazilar)
    return _panel_onbellek[anahtar]


if __name__ == "__main__":
    # Test: ham kare hiç gösterilmez; ekrana yalnızca bulanıklaştırılmış kare gelir.
    # Sayaçlar ve JSON burada sahte (YOLO yok); gerçek akış run.py'de.
    # Kutu renkleri (BGR): yeşil = MediaPipe, sarı = Haar ön, turuncu = profil, kırmızı = yapışkan (hatırlanan).
    import json
    from datetime import datetime

    RENKLER = {"mediapipe": (0, 255, 0), "haar": (0, 255, 255), "profil": (0, 165, 255), "yapiskan": (0, 0, 255)}
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)  # Windows'ta DirectShow daha hızlı açılır
    if not cap.isOpened():
        raise SystemExit("Webcam açılamadı.")
    kutulari_goster, yon = True, "yatay"
    giren, cikan = 7, 2  # sahte
    try:
        while True:
            kare = kare_al(cap)
            if kare is None:
                print("Kare alınamadı.")
                break
            kare, kutular = yuzleri_bulaniklastir(kare)  # ilk işlem
            if kutulari_goster:
                for k in kutular:
                    cv2.rectangle(kare, (k.x, k.y), (k.x + k.g, k.y + k.h), RENKLER[k.kaynak], 1)
            kaynaklar = ",".join(sorted({k.kaynak for k in kutular})) or "-"
            bilgi = f"{tespit_yontemi()} | sansur: {len(kutular)} ({kaynaklar}) | k: kutular, d: cizgi yonu, q: cikis"
            cv2.putText(kare, bilgi, (10, 84), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
            cv2.putText(kare, bilgi, (10, 84), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

            simdi = datetime.now().isoformat(timespec="seconds")
            veri = {
                "meta": {"uretici": "rol1", "zaman": simdi, "kaynak": "webcam", "sentetik": True},
                "merkezler": [{"merkez_id": "M01", "iceride": giren - cikan, "giren_toplam": giren,
                               "cikan_toplam": cikan, "guncelleme": simdi}],
            }
            gorunum = demo_ciz(kare, kare.shape[0] // 2, giren - cikan, giren, cikan,
                               json.dumps(veri, ensure_ascii=False, indent=2), cizgi_yonu=yon)
            cv2.imshow("AYAZ kamera - demo (q: cikis)", gorunum)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("q"):
                break
            if tus == ord("k"):
                kutulari_goster = not kutulari_goster
            if tus == ord("d"):
                yon = "dikey" if yon == "yatay" else "yatay"
    finally:
        cap.release()
        cv2.destroyAllWindows()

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

from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

HEDEF_GENISLIK = 640

KOK = Path(__file__).resolve().parents[2]
MODEL_YOLU = KOK / "data" / "raw" / "models" / "blaze_face_short_range.tflite"
MP_MIN_GUVEN = 0.5

HAAR_OLCEK = 1.1  # detectMultiScale scaleFactor
HAAR_KOMSU = 5  # minNeighbors; düşürmek daha çok yakalar ama yanlış alarm artar
HAAR_MIN_BOYUT = 30  # piksel; 640 px karede bundan küçük yüz aranmaz
BIRLESTIRME_IOU = 0.2  # bu kadar örtüşen kutular (ör. ön + profil) tek kutuda birleşir

YAPISKAN_KARE = 15  # kaybolan yüz kaç kare daha bulanık tutulur (~0,5 sn @30 fps). Tracker kurulurken okunur.
YAPISKAN_GENISLETME = 0.25  # hatırlanan kutu, baş hareket etmiş olabileceği için her yönde bu oranda büyütülür

KUTU_GENISLETME = 0.20  # yüz kutusu her yönde %20 büyütülür (saç, kulak, çene kalsın)
PIKSEL_BLOK_SAYISI = 8  # bölge en fazla 8x8 bloğa küçültülüp geri büyütülür (yüz hatları seçilmesin)
GAUSS_MIN_CEKIRDEK = 31  # Gauss çekirdeği en az bu; büyük bölgelerde bölge boyunun 1/4'üne çıkar
BAS_ORANI = 0.25  # kişi kutusunun üstten bu oranı baş bölgesi sayılır
BAS_MIN_YUKSEKLIK = 40  # piksel; uzaktaki (küçük) kişilerde baş bölgesi bundan kısa olmaz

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
    yol = cv2.data.haarcascades + dosya
    cascade = cv2.CascadeClassifier(yol)
    if cascade.empty():
        raise RuntimeError(f"Haar cascade yüklenemedi: {yol}")
    return cascade


def _haar_calistir(cascade: cv2.CascadeClassifier, gri: np.ndarray) -> list[Kutu]:
    kutular = cascade.detectMultiScale(
        gri, scaleFactor=HAAR_OLCEK, minNeighbors=HAAR_KOMSU, minSize=(HAAR_MIN_BOYUT, HAAR_MIN_BOYUT)
    )
    return [tuple(int(v) for v in k) for k in kutular]


class _YuzBulucu:
    """MediaPipe (yoksa Haar ön) + Haar profil (iki yön). İlk kullanımda bir kez kurulur."""

    def __init__(self) -> None:
        self._mp_detector = None
        self._haar_on = None
        self._haar_profil = _cascade_yukle("haarcascade_profileface.xml")
        try:
            self._mediapipe_kur()
            self.yontem = "mediapipe"
            print(f"[kamera] Yüz tespiti: MediaPipe Tasks FaceDetector ({MODEL_YOLU.name}) + Haar profil")
        except Exception as hata:  # model yok, paket yok ya da yüklenemedi
            self._haar_on = _cascade_yukle("haarcascade_frontalface_default.xml")
            self.yontem = "haar"
            print(f"[kamera] Yüz tespiti: OpenCV Haar ön + profil (MediaPipe kullanılamadı: {hata})")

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
                self._haar_on = _cascade_yukle("haarcascade_frontalface_default.xml")
                self.yontem = "haar"

        gri = cv2.equalizeHist(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY))
        if self.yontem == "haar":
            adaylar += [(k, "haar") for k in _haar_calistir(self._haar_on, gri)]
        adaylar += [(k, "profil") for k in self._profil_bul(gri)]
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


def yuzleri_bulaniklastir(kare: np.ndarray) -> tuple[np.ndarray, list[SansurKutusu]]:
    """bulaniklastir() ile aynı; ek olarak bulanıklaştırılan kutuları ve kaynaklarını da döner."""
    kare_y, kare_g = kare.shape[:2]
    kutular: list[SansurKutusu] = []
    for kutu, kaynak in _yapiskan_sansur().guncelle(_yuz_bulucu().bul(kare)):
        x, y, g, h = _kirp(_buyut(kutu, KUTU_GENISLETME), kare_g, kare_y)
        if g <= 0 or h <= 0:
            continue
        # Yerinde değiştiriyoruz: bellekte yüzün net hâli kalmasın. Karenin geri kalanına dokunulmaz.
        kare[y : y + h, x : x + g] = _bolgeyi_anonimlestir(kare[y : y + h, x : x + g])
        kutular.append(SansurKutusu(x, y, g, h, kaynak))
    return kare, kutular


def bulaniklastir(kare: np.ndarray) -> np.ndarray:
    """Yüzleri bulur, kutuyu %20 genişletip pikselleştirme + Gauss uygular.

    Sadece yüz bölgeleri değişir, geri kalan net kalır. Yüz yoksa (ve hatırlanan yüz yoksa) kare aynen döner.
    Kare yerinde değiştirilir ve bellekte kalır.
    """
    return yuzleri_bulaniklastir(kare)[0]


def bas_bolgelerini_bulaniklastir(kare: np.ndarray, kisi_kutulari) -> np.ndarray:
    """Her kişi kutusunun (x1, y1, x2, y2) üst %25'ini (en az 40 px) aynı yöntemle bulanıklaştırır.

    Birincil sansür: yan dönük ve uzak yüzleri de kapsar. Genişliğin tamamı alınır. Kare yerinde değişir.
    """
    kare_y, kare_g = kare.shape[:2]
    for x1, y1, x2, y2 in kisi_kutulari:
        # Kırpmadan önce, kutunun gerçek boyuna göre. Kutu 40 px'ten kısaysa bile 40 px kapatılır (gizlilik lehine).
        bas_yuksekligi = max(BAS_MIN_YUKSEKLIK, (float(y2) - float(y1)) * BAS_ORANI)
        bas_alt = float(y1) + bas_yuksekligi
        x1, x2 = max(0, int(x1)), min(kare_g, int(round(float(x2))))
        y1, y2 = max(0, int(y1)), min(kare_y, int(round(bas_alt)))
        if x2 > x1 and y2 > y1:
            kare[y1:y2, x1:x2] = _bolgeyi_anonimlestir(kare[y1:y2, x1:x2])
    return kare


if __name__ == "__main__":
    # Test: ham kare hiç gösterilmez; ekrana yalnızca bulanıklaştırılmış kare gelir.
    # Kutu renkleri (BGR): yeşil = MediaPipe, sarı = Haar ön, turuncu = profil, kırmızı = yapışkan (hatırlanan).
    RENKLER = {"mediapipe": (0, 255, 0), "haar": (0, 255, 255), "profil": (0, 165, 255), "yapiskan": (0, 0, 255)}
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)  # Windows'ta DirectShow daha hızlı açılır
    if not cap.isOpened():
        raise SystemExit("Webcam açılamadı.")
    kutulari_goster = True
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
            bilgi = f"{tespit_yontemi()} | sansur: {len(kutular)} ({kaynaklar}) | k: kutular, q: cikis"
            cv2.putText(kare, bilgi, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
            cv2.putText(kare, bilgi, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.imshow("AYAZ kamera - bulanik (q: cikis)", kare)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("q"):
                break
            if tus == ord("k"):
                kutulari_goster = not kutulari_goster
    finally:
        cap.release()
        cv2.destroyAllWindows()

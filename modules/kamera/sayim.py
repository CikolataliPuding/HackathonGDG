"""Rol 1 — Isınma merkezi kapısında kişi sayımı.

Girdi: zaten bulanıklaştırılmış kare (np.ndarray, BGR). Bu modül bulanıklaştırma yapmaz.
Çıktı: sadece sayılar. Kare hiçbir koşulda diske yazılmaz, ağa gönderilmez.

Tek başına test: python -m modules.kamera.sayim
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[2]
MODEL_YOLU = KOK / "data" / "raw" / "models" / "yolov8n.pt"  # .pt repoya girmez (data/raw/ + *.pt)
KISI_SINIFI = 0  # COCO "person"
TESPIT_ARALIGI = 2  # tespit her 2. karede
YOLO_GUVEN = 0.4
YOLO_IMGSZ = 640


def _yolo_yukle():
    """YOLO modelini data/raw/models/ altından yükler; yoksa oraya indirir."""
    from ultralytics import YOLO
    from ultralytics.utils.downloads import attempt_download_asset

    MODEL_YOLU.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL_YOLU.exists():
        print(f"[sayim] yolov8n.pt indiriliyor -> {MODEL_YOLU}")
        attempt_download_asset(str(MODEL_YOLU))
    return YOLO(str(MODEL_YOLU))


class Sayac:
    def __init__(self, merkez_id: str = "M01", cizgi_orani: float = 0.5, yazma_araligi_sn: float = 3):
        self.merkez_id = merkez_id
        self.cizgi_orani = cizgi_orani
        self.yazma_araligi_sn = yazma_araligi_sn

        self.giren_toplam = 0
        self.cikan_toplam = 0
        self.kare_no = 0
        self.son_kutular: list[tuple[int, int, int, int, float]] = []  # (x1, y1, x2, y2, guven)

        self._model = _yolo_yukle()
        self.yontem = "YOLO (yolov8n)"
        print(f"[sayim] Tespit yöntemi: {self.yontem}")

    @property
    def iceride(self) -> int:
        return max(0, self.giren_toplam - self.cikan_toplam)

    def _tespit(self, kare: np.ndarray) -> list[tuple[int, int, int, int, float]]:
        sonuc = self._model(kare, classes=[KISI_SINIFI], conf=YOLO_GUVEN, imgsz=YOLO_IMGSZ, verbose=False)[0]
        kutular = []
        for (x1, y1, x2, y2), guven in zip(
            sonuc.boxes.xyxy.cpu().numpy(), sonuc.boxes.conf.cpu().numpy(), strict=True
        ):
            kutular.append((int(x1), int(y1), int(x2), int(y2), float(guven)))
        return kutular

    def guncelle(self, bulanik_kare: np.ndarray) -> dict:
        self.kare_no += 1
        if self.kare_no % TESPIT_ARALIGI == 1:
            self.son_kutular = self._tespit(bulanik_kare)
        cizgi_y = int(bulanik_kare.shape[0] * self.cizgi_orani)
        return {
            "iceride": self.iceride,
            "giren_toplam": self.giren_toplam,
            "cikan_toplam": self.cikan_toplam,
            "cizgi_y": cizgi_y,
        }


if __name__ == "__main__":
    import cv2

    # Sadece test: gerçek akışta kare yüz bulanıklaştırmadan geçmiş olarak gelir.
    # Ekranda ham görüntü göstermemek için burada kaba bir bulanıklaştırma uygulanır.
    kamera = cv2.VideoCapture(0)
    if not kamera.isOpened():
        raise SystemExit("[sayim] Webcam açılamadı.")
    sayac = Sayac()
    try:
        while True:
            ok, kare = kamera.read()
            if not ok:
                break
            olcek = 640 / kare.shape[1]
            kare = cv2.resize(kare, (640, int(kare.shape[0] * olcek)))
            kare = cv2.GaussianBlur(kare, (0, 0), 4)

            durum = sayac.guncelle(kare)
            for x1, y1, x2, y2, guven in sayac.son_kutular:
                cv2.rectangle(kare, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(kare, f"{guven:.2f}", (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
            cv2.line(kare, (0, durum["cizgi_y"]), (kare.shape[1], durum["cizgi_y"]), (0, 0, 255), 2)
            metin = f"Kisi: {len(sayac.son_kutular)}  Iceride: {durum['iceride']}"
            cv2.putText(kare, metin, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.imshow("AYAZ sayim (q: cikis)", kare)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        kamera.release()
        cv2.destroyAllWindows()

"""Rol 1 — KVKK uyumlu kamera yardımcıları.

Kural (CLAUDE.md 5.1): kare yalnızca bellekte işlenir; diske yazılmaz, ağa gönderilmez.
Dışarı çıkan tek şey sayılardır.

Tek başına test: python -m modules.kamera.gizlilik   (q ile çıkış)
"""
from __future__ import annotations

import cv2
import numpy as np

HEDEF_GENISLIK = 640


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


if __name__ == "__main__":
    # Adım 1 testi: ham görüntü sadece yerel pencerede gösterilir, hiçbir yere kaydedilmez.
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)  # Windows'ta DirectShow daha hızlı açılır
    if not cap.isOpened():
        raise SystemExit("Webcam açılamadı.")
    try:
        while True:
            kare = kare_al(cap)
            if kare is None:
                print("Kare alınamadı.")
                break
            cv2.imshow("AYAZ kamera (q: cikis)", kare)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

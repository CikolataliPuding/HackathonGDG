"""Rol 1 — Isınma merkezi kapısında kişi sayımı.

Girdi: zaten bulanıklaştırılmış kare (np.ndarray, BGR). Bu modül bulanıklaştırma yapmaz.
Çıktı: sadece sayılar. Kare hiçbir koşulda diske yazılmaz, ağa gönderilmez.

Sayım mantığı:
- Her kişi için kutunun alt-orta noktası (ayak hizası) kullanılır.
- Çizginin iki yanında ÖLÜ_BOLGE_PX genişliğinde ölü bölge var; kişinin "tarafı" sadece
  ölü bölgenin dışına çıkınca güncellenir. Çizgi üstünde titreşen kutu çift sayılmaz.
- Dikey çizgi: soldan sağa geçen "giren", sağdan sola "cikan".
  Yatay çizgi: yukarıdan aşağı geçen "giren", aşağıdan yukarı "cikan".
- Aynı ID aynı yönde iki kez üst üste sayılmaz; tekrar sayılması için ters yönde geçmesi gerekir.
- Kare kenarına yapışık (yarım görünen) ve çok küçük kutular sayıma girmez.

Tek başına test: python -m modules.kamera.sayim
"""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import numpy as np

KOK = Path(__file__).resolve().parents[2]
MODEL_YOLU = KOK / "data" / "raw" / "models" / "yolov8n.pt"  # .pt repoya girmez (data/raw/ + *.pt)
KISI_SINIFI = 0  # COCO "person"
TESPIT_ARALIGI = 2  # tespit her 2. karede
YOLO_IMGSZ = 640
OLU_BOLGE_PX = 15  # çizginin iki yanındaki ölü bölge
KENAR_PAYI_PX = 3  # kutu kare kenarına bu kadar yakınsa "yarım kutu" sayılır
UNUTMA_TESPIT = 30  # bu kadar tespit turunda görünmeyen ID'nin durumu silinir


class Kutu(NamedTuple):
    x1: int
    y1: int
    x2: int
    y2: int
    guven: float
    kimlik: int | None  # takip ID'si (takip yoksa None)
    sayiliyor: bool  # False: kenara yapışık, sayıma girmez (ekranda gri)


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
    def __init__(
        self,
        merkez_id: str = "M01",
        cizgi_orani: float = 0.5,
        yazma_araligi_sn: float = 3,
        cizgi_yonu: str = "dikey",
        conf_esigi: float = 0.5,
        min_alan_orani: float = 0.03,
    ):
        if cizgi_yonu not in ("yatay", "dikey"):
            raise ValueError("cizgi_yonu 'yatay' ya da 'dikey' olmalı")
        self.merkez_id = merkez_id
        self.cizgi_orani = cizgi_orani
        self.yazma_araligi_sn = yazma_araligi_sn
        self.cizgi_yonu = cizgi_yonu
        self.conf_esigi = conf_esigi
        self.min_alan_orani = min_alan_orani

        self.giren_toplam = 0
        self.cikan_toplam = 0
        self.kare_no = 0
        self._tespit_no = 0
        self.son_kutular: list[Kutu] = []

        # ID -> {"taraf": -1|+1, "son_yon": "giren"|"cikan"|None, "gorulme": tespit_no}
        self._izler: dict[int, dict] = {}

        self._model = _yolo_yukle()
        self.yontem = "YOLO (yolov8n) + ByteTrack"
        print(f"[sayim] Tespit yöntemi: {self.yontem}")

    @property
    def iceride(self) -> int:
        return max(0, self.giren_toplam - self.cikan_toplam)

    def _tespit(self, kare: np.ndarray) -> list[tuple[int, int, int, int, float, int | None]]:
        sonuc = self._model.track(
            kare,
            persist=True,
            classes=[KISI_SINIFI],
            conf=self.conf_esigi,
            imgsz=YOLO_IMGSZ,
            tracker="bytetrack.yaml",
            verbose=False,
        )[0]
        kutular = sonuc.boxes
        if kutular is None or len(kutular) == 0:
            return []
        xyxy = kutular.xyxy.cpu().numpy()
        guven = kutular.conf.cpu().numpy()
        kimlikler = kutular.id.int().cpu().tolist() if kutular.id is not None else [None] * len(xyxy)
        return [
            (int(k[0]), int(k[1]), int(k[2]), int(k[3]), float(g), i)
            for k, g, i in zip(xyxy, guven, kimlikler, strict=True)
        ]

    def _taraf(self, nokta: float, cizgi: int) -> int:
        """-1: çizgiden önce (sol/üst), +1: sonra (sağ/alt), 0: ölü bölgede."""
        if nokta < cizgi - OLU_BOLGE_PX:
            return -1
        if nokta > cizgi + OLU_BOLGE_PX:
            return 1
        return 0

    def _say(self, kimlik: int, nokta: float, cizgi: int) -> None:
        taraf = self._taraf(nokta, cizgi)
        iz = self._izler.setdefault(kimlik, {"taraf": 0, "son_yon": None, "gorulme": self._tespit_no})
        iz["gorulme"] = self._tespit_no
        if taraf == 0:
            return  # ölü bölgede: durum değişmez
        onceki = iz["taraf"]
        iz["taraf"] = taraf
        if onceki == 0 or onceki == taraf:
            return  # ilk görülme ya da aynı tarafta
        yon = "giren" if (onceki, taraf) == (-1, 1) else "cikan"
        if iz["son_yon"] == yon:
            return  # aynı ID aynı yönde tekrar sayılmaz
        iz["son_yon"] = yon
        if yon == "giren":
            self.giren_toplam += 1
        else:
            self.cikan_toplam += 1

    def guncelle(self, bulanik_kare: np.ndarray) -> dict:
        yukseklik, genislik = bulanik_kare.shape[:2]
        cizgi_y = int(yukseklik * self.cizgi_orani)
        cizgi_x = int(genislik * self.cizgi_orani)
        cizgi = cizgi_x if self.cizgi_yonu == "dikey" else cizgi_y

        self.kare_no += 1
        if self.kare_no % TESPIT_ARALIGI == 1:
            self._tespit_no += 1
            min_alan = self.min_alan_orani * genislik * yukseklik
            kutular: list[Kutu] = []
            for x1, y1, x2, y2, guven, kimlik in self._tespit(bulanik_kare):
                if (x2 - x1) * (y2 - y1) < min_alan:
                    continue  # çok küçük / uzak kutu
                kenarda = (
                    x1 <= KENAR_PAYI_PX
                    or y1 <= KENAR_PAYI_PX
                    or x2 >= genislik - KENAR_PAYI_PX
                    or y2 >= yukseklik - KENAR_PAYI_PX
                )
                sayiliyor = not kenarda and kimlik is not None
                kutular.append(Kutu(x1, y1, x2, y2, guven, kimlik, sayiliyor))
                if sayiliyor:
                    # Alt-orta nokta: dikeyde x, yatayda y koordinatı çizgiyle karşılaştırılır.
                    nokta = (x1 + x2) / 2 if self.cizgi_yonu == "dikey" else y2
                    self._say(kimlik, nokta, cizgi)
            self.son_kutular = kutular
            self._izler = {
                k: v for k, v in self._izler.items() if self._tespit_no - v["gorulme"] <= UNUTMA_TESPIT
            }

        return {
            "iceride": self.iceride,
            "giren_toplam": self.giren_toplam,
            "cikan_toplam": self.cikan_toplam,
            "cizgi_y": cizgi_y,
            "cizgi_yonu": self.cizgi_yonu,
            "cizgi_x": cizgi_x,
        }


def _bulaniklastirici():
    """gizlilik.bulaniklastir() varsa onu, yoksa kareyi olduğu gibi döndüren fonksiyonu verir."""
    try:
        from modules.kamera.gizlilik import bulaniklastir

        return bulaniklastir
    except Exception as hata:  # dosya yok ya da bağımlılığı (ör. mediapipe) kurulamadı
        print(f"[sayim] UYARI: gizlilik.bulaniklastir kullanılamıyor ({hata}); kare olduğu gibi kullanılıyor.")
        return lambda kare: kare


if __name__ == "__main__":
    import cv2

    bulaniklastir = _bulaniklastirici()
    kamera = cv2.VideoCapture(0)
    if not kamera.isOpened():
        raise SystemExit("[sayim] Webcam açılamadı.")
    sayac = Sayac()
    YESIL, GRI, KIRMIZI, BEYAZ = (0, 255, 0), (160, 160, 160), (0, 0, 255), (255, 255, 255)
    try:
        while True:
            ok, kare = kamera.read()
            if not ok:
                break
            olcek = 640 / kare.shape[1]
            kare = cv2.resize(kare, (640, int(kare.shape[0] * olcek)))
            kare = bulaniklastir(kare)

            durum = sayac.guncelle(kare)
            for k in sayac.son_kutular:
                renk = YESIL if k.sayiliyor else GRI
                cv2.rectangle(kare, (k.x1, k.y1), (k.x2, k.y2), renk, 2)
                cv2.circle(kare, ((k.x1 + k.x2) // 2, k.y2), 4, renk, -1)
                etiket = f"#{k.kimlik} {k.guven:.2f}" if k.kimlik is not None else f"{k.guven:.2f}"
                cv2.putText(kare, etiket, (k.x1, max(12, k.y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, renk, 1)
            h, w = kare.shape[:2]
            if durum["cizgi_yonu"] == "dikey":
                cv2.line(kare, (durum["cizgi_x"], 0), (durum["cizgi_x"], h), KIRMIZI, 2)
            else:
                cv2.line(kare, (0, durum["cizgi_y"]), (w, durum["cizgi_y"]), KIRMIZI, 2)
            metin = f"Giren: {durum['giren_toplam']}  Cikan: {durum['cikan_toplam']}  Iceride: {durum['iceride']}"
            cv2.putText(kare, metin, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, BEYAZ, 2)
            cv2.imshow("AYAZ sayim (q: cikis)", kare)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        kamera.release()
        cv2.destroyAllWindows()

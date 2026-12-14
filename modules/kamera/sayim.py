"""Rol 1 — Isınma merkezi kapısında kişi sayımı.

Girdi: zaten bulanıklaştırılmış kare (np.ndarray, BGR). Bu modül bulanıklaştırma yapmaz.
Çıktı: sadece sayılar. Kare hiçbir koşulda diske yazılmaz, ağa gönderilmez.

Tespit ve takip:
- Birincil: YOLO (yolov8n) + ByteTrack (model.track). Takip kurulamazsa ya da çalışırken hata
  verirse hata konsola yazılır ve model.predict() + basit centroid takibine geçilir.

Sayım mantığı:
- Dikey çizgi: sayım noktası kutunun merkez x'i; soldan sağa "giren", sağdan sola "cikan".
  Yatay çizgi: sayım noktası kutunun alt kenarı (ayak hizası); yukarıdan aşağı "giren".
- Çizginin iki yanında OLU_BOLGE_PX genişliğinde ölü bölge var; kişinin "tarafı" sadece
  ölü bölgenin dışına çıkınca güncellenir. Çizgi üstünde titreşen kutu çift sayılmaz.
- Aynı ID aynı yönde iki kez üst üste sayılmaz; tekrar sayılması için ters yönde geçmesi gerekir.
- Sayılmayan kutular (ekranda gri): sol/sağ kenara yapışık (yarım), çok küçük, düşük güven, ID yok.
  Alt/üst kenar kuralı yoktur: kameraya yakın oturan kişinin kutusu alt kenara değse de sayılır.

Yan profil (kapıdan geçen kişi kameraya yandan görünür):
- YOLO'nun yandan görünen kişiye verdiği güven, karşıdan görünene göre belirgin düşüktür (yüz/baş zaten
  sansürlü olduğu için daha da düşer). Tek bir eşik (conf_esigi) yana dönen kişiyi önce gri yapıyor, tam
  profilde de kutuyu tamamen düşürüyordu.
- Kutu düşmesin: track modunda modele TAKIP_ALT_CONF (ByteTrack'in track_low_thresh'i) verilir. ByteTrack
  bu düşük güvenli kutuları sadece VAR OLAN bir izi sürdürmek için kullanır (ikinci aşama eşleşme); yeni
  iz açmak için yine new_track_thresh gerekir. Önceden modele 0.25 verildiği için bu aşama hiç çalışmıyordu.
- Gri olmasın: bir iz bir kez "onaylanınca" (bir turda conf_esigi'ni geçti ya da ONAY_TESPIT turda
  TESPIT_TABAN_CONF'u geçti) güveni düşse de sayılmaya devam eder (histerezis). Onaylanmamış, tek seferlik
  zayıf tespitler hâlâ gri kalır. Uzaktan yandan yürüyerek gelen ve hiç 0.5'e çıkmayan kişi de birkaç
  turda onaylanır.
- Gizlilik etkisi: kutu kaybolmadığı için baş bandı sansürü yana dönen kişide de uygulanmaya devam eder.

Kimlik değişimi (geçiş anında kutu bozulursa):
- Kişi çizgiyi geçerken kutusu biçim değiştirir ya da birkaç kare kaybolursa ByteTrack ona YENİ bir kimlik verir.
  Yeni kimliğin ilk görülmesi sayılmadığı için çizginin öbür tarafında "yeniden doğan" kişinin geçişi
  kayboluyordu.
- Devralma: yeni bir kimlik, bu turda görünmeyen ve en fazla DEVRALMA_TUR tur önce kaybolan bir izin son
  konumunun yakınında çıkarsa o izin durumunu (taraf, son yön, onay) devralır. Böylece geçiş sayılır ve kutu
  yeşil kalır. "Yakın", izin kaç tur kayıp kaldığına göre büyür: kayıp tur başına DEVRALMA_TUR_MESAFESI
  (kare genişliğine oran), en fazla DEVRALMA_MESAFE_UST. Dizüstü kamerasında tespit saniyede ~3 tur; kişi
  çizgiden geçerken 2-3 tur hiç görünmeyip 200-250 px ilerleyebiliyor (gerçek iz kaydında görüldü), sabit
  küçük bir mesafe bu çıkışları kaçırıyordu. Her kayıp iz en fazla bir kez devredilir; hâlâ görünen iz devredilmez
  (yan yana iki kişi birbirinin yerine geçmez).
- Görünmeden karşıya geçiş: kişi geçiş boyunca hiç tespit edilmeyebilir (dizüstünde 2-3 sn, gerçek iz kaydında
  görüldü) ve ilk kez çizginin ÖBÜR tarafında görünür. Kayıp iz, en fazla DEVRALMA_KARSI_TUR tur içinde öbür
  tarafta beliren yeni kimliğe devredilir ve geçiş sayılır. Mesafe sınırı sadece hızdır (tur başına
  DEVRALMA_TUR_MESAFESI; 0,3 sn'de kadrajın yarısını aşan "ışınlanma" aynı kişi değildir). Ayrıca kayıp iz kadraj
  kenarında kaybolmamış olmalı (kenardan çıkan kişi kadrajı terk etmiştir, geçmemiştir) ve yeni kutu kenara
  değmemeli (kenarda beliren kişi dışarıdan kadraja girmiştir).
- Risk: bir kişi kadrajın ortasında görünmez olurken birkaç saniye içinde öbür tarafın ortasında başka biri
  belirirse yanlış bir geçiş sayılabilir. Kapıdan tek tek geçişte nadir, kalabalıkta olası.

Tek başına test: python -m modules.kamera.sayim
"""
from __future__ import annotations

import time
import traceback
from pathlib import Path
from typing import NamedTuple

import numpy as np

KOK = Path(__file__).resolve().parents[2]
MODEL_YOLU = KOK / "data" / "raw" / "models" / "yolov8n.pt"  # .pt repoya girmez (data/raw/ + *.pt)
KISI_SINIFI = 0  # COCO "person"
TESPIT_ARALIGI = 2  # tespit her 2. karede
YOLO_IMGSZ = 640
TESPIT_TABAN_CONF = 0.25  # bundan zayıf ve izi olmayan kutu hiç gösterilmez; onaysız izde "düşük conf" gri
TAKIP_ALT_CONF = 0.10  # track modunda modele verilen güven = ByteTrack track_low_thresh (yalnız iz sürdürür)
ONAY_TESPIT = 3  # bir iz bu kadar tespit turunda TESPIT_TABAN_CONF'u geçerse onaylanır (conf_esigi'ne gerek yok)
OLU_BOLGE_PX = 15  # çizginin iki yanındaki ölü bölge
KENAR_PAYI_PX = 3  # kutu sol/sağ kenara bu kadar yakınsa "yarım kutu" sayılır
UNUTMA_TESPIT = 30  # bu kadar tespit turunda görünmeyen ID'nin durumu silinir
CENTROID_MAKS_MESAFE = 0.15  # centroid takipte eşleşme için en büyük mesafe (kare genişliğine oran)
DEVRALMA_TUR = 8  # kaybolan iz bu kadar tespit turu içinde yeni kimlikle çıkarsa devralınır (~1 sn)
DEVRALMA_TUR_MESAFESI = 0.20  # kayıp kalınan her tur için izin verilen yer değiştirme (kare genişliğine oran)
DEVRALMA_MESAFE_UST = 0.50  # devralmada yeni kutu ile kayıp izin son merkezi arasındaki en büyük uzaklık (oran)
DEVRALMA_KARSI_TUR = 12  # çizginin öbür tarafında beliren yeni kimliğe devralma süresi (~3,5 sn @3,4 tur/sn)

# Sayılmama nedenleri (ekrana yazılır; cv2.putText Türkçe karakter çizemediği için ASCII)
NEDEN_KENAR = "kenar"
NEDEN_KUCUK = "kucuk"
NEDEN_DUSUK_CONF = "dusuk conf"
NEDEN_ID_YOK = "id yok"


class Kutu(NamedTuple):
    x1: int
    y1: int
    x2: int
    y2: int
    guven: float
    kimlik: int | None  # takip ID'si
    neden: str | None  # None: sayıma giriyor; aksi hâlde sayılmama nedeni

    @property
    def sayiliyor(self) -> bool:
        return self.neden is None


def _yolo_yukle():
    """YOLO modelini data/raw/models/ altından yükler; yoksa oraya indirir."""
    from ultralytics import YOLO
    from ultralytics.utils.downloads import attempt_download_asset

    MODEL_YOLU.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL_YOLU.exists():
        print(f"[sayim] yolov8n.pt indiriliyor -> {MODEL_YOLU}")
        attempt_download_asset(str(MODEL_YOLU))
    return YOLO(str(MODEL_YOLU))


def _takip_kullanilabilir() -> bool:
    """ByteTrack'in bağımlılıkları (ör. lap) yüklenebiliyor mu?"""
    try:
        import lap  # noqa: F401
        from ultralytics.trackers import register_tracker  # noqa: F401
    except Exception as hata:
        print(f"[sayim] UYARI: ByteTrack kullanılamıyor ({type(hata).__name__}: {hata})")
        return False
    return True


class _CentroidTakip:
    """Basit centroid takibi: her kutu, önceki turdaki en yakın merkeze (eşik içinde) eşlenir."""

    def __init__(self, maks_kayip: int = UNUTMA_TESPIT) -> None:
        self.maks_kayip = maks_kayip
        self._sonraki_id = 1
        self._izler: dict[int, tuple[float, float, int]] = {}  # id -> (cx, cy, kaç turdur kayıp)

    def eslestir(self, merkezler: list[tuple[float, float]], maks_mesafe: float) -> list[int]:
        adaylar = sorted(
            (np.hypot(cx - ix, cy - iy), i, kid)
            for i, (cx, cy) in enumerate(merkezler)
            for kid, (ix, iy, _) in self._izler.items()
        )
        atanan: dict[int, int] = {}
        kullanilan: set[int] = set()
        for mesafe, i, kid in adaylar:  # açgözlü: en yakın çiftten başla
            if mesafe > maks_mesafe:
                break
            if i in atanan or kid in kullanilan:
                continue
            atanan[i] = kid
            kullanilan.add(kid)
        for i in range(len(merkezler)):
            if i not in atanan:
                atanan[i] = self._sonraki_id
                self._sonraki_id += 1
        yeni = {kid: (ix, iy, kayip + 1) for kid, (ix, iy, kayip) in self._izler.items() if kid not in kullanilan}
        yeni = {kid: v for kid, v in yeni.items() if v[2] <= self.maks_kayip}
        for i, (cx, cy) in enumerate(merkezler):
            yeni[atanan[i]] = (cx, cy, 0)
        self._izler = yeni
        return [atanan[i] for i in range(len(merkezler))]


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
        self._iceride = 0  # girişte +1, çıkışta -1 (0'ın altına inmez)
        self.kare_no = 0
        self._tespit_no = 0
        self.son_kutular: list[Kutu] = []

        # ID -> {"taraf": -1|0|+1, "son_yon": "giren"|"cikan"|None, "gorulme": tespit_no, "merkez": (cx, cy)}
        self._izler: dict[int, dict] = {}
        # ID -> {"onayli": bool, "tur": TESPIT_TABAN_CONF'u geçtiği tur sayısı, "gorulme": tespit_no}
        self._onay: dict[int, dict] = {}
        # Tanı kaydı (sadece doğruluk testinde, run.py --dogruluk açar): her tespit turunda kutuların sayısal
        # özeti ve sayım/devralma olayları. Sadece sayılar; görüntüye ait hiçbir şey yok. None ise kayıt tutulmaz.
        self.izleme: list[dict] | None = None
        self._tur_olaylari: list = []
        self._centroid = _CentroidTakip()

        self._model = _yolo_yukle()
        self.yontem = "track" if _takip_kullanilabilir() else "predict+centroid"
        self._yontem_yazdir()

    def _yontem_yazdir(self) -> None:
        ad = "YOLO track (ByteTrack)" if self.yontem == "track" else "YOLO predict + centroid takip"
        print(f"[sayim] Tespit yöntemi: {ad} | conf eşiği: {self.conf_esigi:.2f}")

    @property
    def iceride(self) -> int:
        """Şu an içeride sayılan kişi. giren_toplam - cikan_toplam DEĞİLDİR (bkz. _say)."""
        return self._iceride

    @staticmethod
    def _kutulari_ayikla(sonuc) -> tuple[np.ndarray, np.ndarray, list[int | None]]:
        kutular = sonuc.boxes
        if kutular is None or len(kutular) == 0:
            return np.empty((0, 4)), np.empty(0), []
        xyxy = kutular.xyxy.cpu().numpy()
        guven = kutular.conf.cpu().numpy()
        kimlikler = kutular.id.int().cpu().tolist() if kutular.id is not None else [None] * len(xyxy)
        return xyxy, guven, kimlikler

    def _tespit(self, kare: np.ndarray) -> list[tuple[int, int, int, int, float, int | None]]:
        taban = min(TESPIT_TABAN_CONF, self.conf_esigi)
        ortak = {"classes": [KISI_SINIFI], "imgsz": YOLO_IMGSZ, "verbose": False}
        if self.yontem == "track":
            try:
                # Düşük güven: ByteTrack'in ikinci aşaması yana dönen kişinin izini sürdürebilsin (bkz. modül notu)
                sonuc = self._model.track(
                    kare, persist=True, tracker="bytetrack.yaml", conf=min(TAKIP_ALT_CONF, taban), **ortak
                )[0]
                xyxy, guven, kimlikler = self._kutulari_ayikla(sonuc)
                # İzi olmayan zayıf kutu (tracker hiç iz döndürmediyse ham tespitler) gösterilmez
                tut = [i for i, (g, k) in enumerate(zip(guven, kimlikler, strict=True)) if k is not None or g >= taban]
                xyxy, guven, kimlikler = xyxy[tut], guven[tut], [kimlikler[i] for i in tut]
            except Exception:
                print("[sayim] HATA: model.track() başarısız, predict + centroid takibine geçiliyor:")
                traceback.print_exc()
                self.yontem = "predict+centroid"
                self._yontem_yazdir()
        if self.yontem != "track":
            sonuc = self._model.predict(kare, conf=taban, **ortak)[0]
            xyxy, guven, _ = self._kutulari_ayikla(sonuc)
            merkezler = [((k[0] + k[2]) / 2, (k[1] + k[3]) / 2) for k in xyxy]
            kimlikler = self._centroid.eslestir(merkezler, CENTROID_MAKS_MESAFE * kare.shape[1])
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
        self._tur_olaylari.append(["sayim", kimlik, yon, round(nokta)])
        if yon == "giren":
            self.giren_toplam += 1
            self._iceride += 1
        else:
            self.cikan_toplam += 1
            # Kamera açılmadan önce içeride olan biri çıkarsa içeride sayısı eksiye inmez ve "borç" bırakmaz.
            # max(0, giren - cikan) kullanılsaydı bu çıkış sonraki bir girişi yutardı (içeriden başlayan git-gel
            # senaryosunda İçeride hep 0 kalıyordu).
            self._iceride = max(0, self._iceride - 1)

    def _onayla(self, kimlik, guven: float) -> bool:
        """İzin onay durumunu günceller ve döner. Onaylı iz, güveni düşse de sayılır (histerezis)."""
        if kimlik is None:
            return False
        onay = self._onay.setdefault(kimlik, {"onayli": False, "tur": 0, "gorulme": self._tespit_no})
        onay["gorulme"] = self._tespit_no
        if guven >= min(TESPIT_TABAN_CONF, self.conf_esigi):
            onay["tur"] += 1
        if guven >= self.conf_esigi or onay["tur"] >= ONAY_TESPIT:
            onay["onayli"] = True
        return onay["onayli"]

    def _neden(self, x1: int, y1: int, x2: int, y2: int, guven: float, kimlik, genislik: int, min_alan: float):
        onayli = self._onayla(kimlik, guven)  # kenar/küçük kutuda da: kenardan giren kişinin izi onaylanabilsin
        if x1 <= KENAR_PAYI_PX or x2 >= genislik - KENAR_PAYI_PX:
            return NEDEN_KENAR
        if (x2 - x1) * (y2 - y1) < min_alan:
            return NEDEN_KUCUK
        if kimlik is None:
            return NEDEN_DUSUK_CONF if guven < self.conf_esigi else NEDEN_ID_YOK
        if not onayli:
            return NEDEN_DUSUK_CONF
        return None

    def _nokta(self, kutu: tuple) -> float:
        """Sayımda çizgiyle karşılaştırılan nokta: dikey çizgide kutu merkezi x, yatay çizgide ayak (alt kenar)."""
        x1, _, x2, y2 = kutu[:4]
        return (x1 + x2) / 2 if self.cizgi_yonu == "dikey" else y2

    @staticmethod
    def _kenarda(kutu: tuple, genislik: int) -> bool:
        return kutu[0] <= KENAR_PAYI_PX or kutu[2] >= genislik - KENAR_PAYI_PX

    def _devral(self, tespitler: list, genislik: int, cizgi: int | None = None) -> None:
        """Kimliği değişen kişinin izini yeni kimliğe aktarır (bkz. modül notu: Kimlik değişimi)."""
        simdiki = {t[5] for t in tespitler if t[5] is not None}
        kayiplar = {
            kid: iz for kid, iz in self._izler.items()
            if kid not in simdiki and "merkez" in iz
            and 0 < self._tespit_no - iz["gorulme"] <= max(DEVRALMA_TUR, DEVRALMA_KARSI_TUR)
        }
        yeniler = [t for t in tespitler if t[5] is not None and t[5] not in self._izler]
        if not kayiplar or not yeniler:
            return
        def uygun(iz: dict, kutu: tuple, mesafe: float) -> bool:
            tur = self._tespit_no - iz["gorulme"]
            # Yakında yeniden beliren: kayıp kaldığı süre uzadıkça kişi daha uzağa gidebilir.
            if tur <= DEVRALMA_TUR and mesafe <= min(DEVRALMA_TUR_MESAFESI * tur, DEVRALMA_MESAFE_UST) * genislik:
                return True
            # Görünmeden karşıya geçen: öbür tarafta, kenara değmeden, yürüme hızıyla ulaşılabilecek yerde beliren;
            # kayıp iz de kenarda kaybolmamış.
            if cizgi is None or tur > DEVRALMA_KARSI_TUR or mesafe > DEVRALMA_TUR_MESAFESI * tur * genislik:
                return False
            if iz.get("kenar") or self._kenarda(kutu, genislik):
                return False
            taraf = self._taraf(self._nokta(kutu), cizgi)
            return taraf != 0 and iz.get("taraf", 0) == -taraf

        adaylar = sorted(
            (np.hypot((t[0] + t[2]) / 2 - iz["merkez"][0], (t[1] + t[3]) / 2 - iz["merkez"][1]), t[5], eski, t)
            for t in yeniler
            for eski, iz in kayiplar.items()
        )
        kullanilan: set = set()
        for mesafe, kimlik, eski, kutu in adaylar:  # açgözlü: en yakın çiftten başla
            if kimlik in kullanilan or eski in kullanilan or not uygun(kayiplar[eski], kutu, mesafe):
                continue
            kullanilan |= {kimlik, eski}
            self._tur_olaylari.append(["devralma", eski, kimlik, round(float(mesafe))])
            self._izler[kimlik] = self._izler.pop(eski)
            if eski in self._onay:
                self._onay[kimlik] = self._onay.pop(eski)

    def guncelle(self, bulanik_kare: np.ndarray) -> dict:
        yukseklik, genislik = bulanik_kare.shape[:2]
        cizgi_y = int(yukseklik * self.cizgi_orani)
        cizgi_x = int(genislik * self.cizgi_orani)
        cizgi = cizgi_x if self.cizgi_yonu == "dikey" else cizgi_y

        self.kare_no += 1
        if self.kare_no % TESPIT_ARALIGI == 1:  # tespit yapılmayan karelerde son kutular kullanılır
            self._tespit_no += 1
            min_alan = self.min_alan_orani * genislik * yukseklik
            kutular: list[Kutu] = []
            tespitler = self._tespit(bulanik_kare)
            self._devral(tespitler, genislik, cizgi)
            for x1, y1, x2, y2, guven, kimlik in tespitler:
                neden = self._neden(x1, y1, x2, y2, guven, kimlik, genislik, min_alan)
                kutular.append(Kutu(x1, y1, x2, y2, guven, kimlik, neden))
                if neden is None:
                    self._say(kimlik, self._nokta((x1, y1, x2, y2)), cizgi)
                if kimlik in self._izler:  # gri olsa da son konum ve görülme güncel kalsın (devralma için)
                    self._izler[kimlik].update(merkez=((x1 + x2) / 2, (y1 + y2) / 2), gorulme=self._tespit_no,
                                               kenar=self._kenarda((x1, y1, x2, y2), genislik))
            self.son_kutular = kutular
            if self.izleme is not None:
                self.izleme.append({
                    "t": time.monotonic(),
                    # [kimlik, güven, merkez_x, merkez_y, genişlik, yükseklik, taraf, neden]
                    "kutular": [
                        [k.kimlik, round(k.guven, 2), (k.x1 + k.x2) // 2, (k.y1 + k.y2) // 2, k.x2 - k.x1, k.y2 - k.y1,
                         self._izler.get(k.kimlik, {}).get("taraf"), k.neden]
                        for k in kutular
                    ],
                    "olaylar": self._tur_olaylari,
                })
            self._tur_olaylari = []
            self._izler = {
                k: v for k, v in self._izler.items() if self._tespit_no - v["gorulme"] <= UNUTMA_TESPIT
            }
            self._onay = {k: v for k, v in self._onay.items() if self._tespit_no - v["gorulme"] <= UNUTMA_TESPIT}

        return {
            "iceride": self.iceride,
            "giren_toplam": self.giren_toplam,
            "cikan_toplam": self.cikan_toplam,
            "cizgi_y": cizgi_y,
            "cizgi_yonu": self.cizgi_yonu,
            "cizgi_x": cizgi_x,
            "kutular": [(k.x1, k.y1, k.x2, k.y2) for k in self.son_kutular],
        }


def _gizlilik_fonksiyonlari():
    """(bulaniklastir, bas_bolgelerini_bulaniklastir).

    Gizlilik modülü yüklenemezse program durur (CLAUDE.md 5.1.1): bulanıklaştırma yoksa
    ham görüntü hiçbir koşulda ekrana gelmez. Kareyi aynen döndüren bir yedek bilerek yok.
    """
    try:
        from modules.kamera.gizlilik import bas_bolgelerini_bulaniklastir, bulaniklastir
    except Exception as hata:  # dosya yok, sözdizimi hatası ya da bağımlılığı kurulamadı
        raise SystemExit(f"Gizlilik modülü yüklenemedi, ham görüntü gösterilmez: {hata}") from hata
    return bulaniklastir, bas_bolgelerini_bulaniklastir


if __name__ == "__main__":
    import cv2

    bulaniklastir, bas_bulaniklastir = _gizlilik_fonksiyonlari()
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
            kare = bulaniklastir(kare)  # ilk işlem: yüzler

            durum = sayac.guncelle(kare)
            kare = bas_bulaniklastir(kare, durum["kutular"])  # ikinci emniyet: baş bölgeleri

            for k in sayac.son_kutular:
                renk = YESIL if k.sayiliyor else GRI
                cv2.rectangle(kare, (k.x1, k.y1), (k.x2, k.y2), renk, 2)
                if sayac.cizgi_yonu == "dikey":
                    nokta = ((k.x1 + k.x2) // 2, (k.y1 + k.y2) // 2)
                else:
                    nokta = ((k.x1 + k.x2) // 2, k.y2)
                cv2.circle(kare, nokta, 4, renk, -1)
                etiket = f"#{k.kimlik if k.kimlik is not None else '-'} {k.guven:.2f}"
                if k.neden:
                    etiket += f" ({k.neden})"
                cv2.putText(kare, etiket, (k.x1 + 2, max(14, k.y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, renk, 2)
            h, w = kare.shape[:2]
            if durum["cizgi_yonu"] == "dikey":
                cv2.line(kare, (durum["cizgi_x"], 0), (durum["cizgi_x"], h), KIRMIZI, 2)
            else:
                cv2.line(kare, (0, durum["cizgi_y"]), (w, durum["cizgi_y"]), KIRMIZI, 2)
            metin = f"Giren: {durum['giren_toplam']}  Cikan: {durum['cikan_toplam']}  Iceride: {durum['iceride']}"
            cv2.putText(kare, metin, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, BEYAZ, 2)
            cv2.putText(kare, f"{sayac.yontem} | kisi: {len(sayac.son_kutular)}", (10, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, BEYAZ, 1)
            cv2.imshow("AYAZ sayim (q: cikis)", kare)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        kamera.release()
        cv2.destroyAllWindows()

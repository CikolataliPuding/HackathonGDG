"""Deprem simülasyonu taslağını canlı Kandilli verisiyle açar.

Çalıştırma: py taslak/sunucu.py                 -> http://127.0.0.1:8765/ayaz_deprem_simulasyonu.html
            py taslak/sunucu.py --elle 6.4      -> Kandilli yerine elle girilmiş olay döner
                                                   (otomatik akışı denemek için)

- Sadece taslak/ klasörünü sunar ve sadece 127.0.0.1'e bağlanır. data/ (kilitli alan dahil) sunulmaz.
- /api/deprem: Kandilli'den son olayları çeker (modules.toplanma.kandilli), demo bölgesini etkileyen en büyük
  olayı ve afet ilanı önerisini döner. En fazla dakikada bir Kandilli'ye gider. Kandilli'ye ulaşılamazsa
  mock olaya DÜŞMEZ (sahte bir deprem otomatik akışı başlatmasın): {"durum": "ulasilamadi"} döner.
- Kandilli erken uyarı değildir: olay çözüldükten sonra dakikalar içinde yayınlanır.
- Hiçbir dosya yazmaz (deprem.json'u Rol 3'ün modülü yazar: python -m modules.toplanma.kandilli).
"""
import argparse
import json
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
import config  # noqa: E402
from modules.toplanma import kandilli  # noqa: E402

YENILEME_SN = 60
_kilit = threading.Lock()
_son = {"zaman": 0.0, "veri": None}
ELLE = None


def deprem_al() -> dict:
    with _kilit:
        if _son["veri"] is not None and time.time() - _son["zaman"] < YENILEME_SN:
            return _son["veri"]
        if ELLE is not None:
            olay = kandilli.elle_olay(ELLE, config.MERKEZ_LAT - 0.002, config.MERKEZ_LON + 0.006,
                                      zaman=time.strftime("%Y-%m-%dT%H:%M:%S"))
            olay["kaynak_kimligi"] = f"elle-{ELLE}"
            veri = {"durum": "tamam", **kandilli.deprem_dosyasi(olay, "elle")}
        else:
            olaylar = kandilli.son_depremler()
            olay = kandilli.en_ilgili_olay(olaylar) if olaylar else None
            veri = {"durum": "tamam", **kandilli.deprem_dosyasi(olay, "kandilli")} if olay else {"durum": "ulasilamadi"}
        veri["esik"] = config.DEPREM_ALARM_ESIGI
        veri["sorgu_zamani"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _son.update(zaman=time.time(), veri=veri)
        return veri


class Isleyici(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/api/deprem":
            govde = json.dumps(deprem_al(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)
            return
        if self.path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", "/ayaz_deprem_simulasyonu.html")
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, format, *args):  # noqa: A002 - üst sınıfın imzası
        if args and "/api/" in str(args[0]):
            return
        super().log_message(format, *args)


def main():
    global ELLE
    p = argparse.ArgumentParser(description="AYAZ taslak sunucusu (canlı Kandilli)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--elle", type=float, help="Kandilli yerine bu büyüklükte elle olay (demo bölgesinde)")
    a = p.parse_args()
    ELLE = a.elle
    sunucu = ThreadingHTTPServer(("127.0.0.1", a.port), partial(Isleyici, directory=str(KOK / "taslak")))
    # Yerel adres: sunucu sadece 127.0.0.1'e bağlanır, dışarıdan erişilmez; TLS gerekmez.
    print(f"AYAZ taslak: http://127.0.0.1:{a.port}/ayaz_deprem_simulasyonu.html"  # NOSONAR python:S5332
          + (f"  (elle olay M{ELLE})" if ELLE else "  (Kandilli izleniyor)"))
    try:
        sunucu.serve_forever()  # NOSONAR python:S5332 - sadece 127.0.0.1, dışarıya kapalı
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

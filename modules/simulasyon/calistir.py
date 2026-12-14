"""'Deprem simüle et' akışı (CLAUDE.md 7.5).

    python -m modules.simulasyon.calistir --tohum 2026 [--kim "AFAD-Koordinasyon"] [--onaysiz]

Sırayla: deprem (Kandilli, çevrimdışı) -> sayaç simülatörü -> kamera simülatörü (Rol 1, varsa)
-> afet ilanı (görevli onayı) -> sayaç modeli + birleştirme (Rol 2) -> toplanma -> ihtiyaç.
Her adım ayrı süreçte çalışır; biri çökerse akış durur ve hangi adımda kaldığını söyler.
Bütün çıktılar simülasyondur: meta.sentetik = true, arayüzde "Simülasyon" etiketi (5.2.7).
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import time

import config


def _adimlar(tohum: int, kim: str) -> list[tuple[str, list[str]]]:
    py = [sys.executable, "-X", "utf8", "-m"]
    adimlar = [
        ("Deprem (Kandilli, simüle)", py + ["modules.toplanma.kandilli", "--cevrimdisi"]),
        ("Sayaç simülatörü", py + ["modules.simulasyon.sayac_sim", "--tohum", str(tohum)]),
    ]
    if importlib.util.find_spec("modules.kamera.simulator"):
        adimlar.append(("Kamera simülatörü", py + ["modules.kamera.simulator", "--tohum", str(tohum)]))
    else:
        print("[sim] kamera simülatörü henüz yok (Rol 1, #61): adım atlanıyor, binalar 'kamera_yok' kalır")
    adimlar += [
        ("Afet ilanı + sayaç modeli", py + ["modules.sayac.run", "--afet", "--izleyicisiz", "--kaynak", "simulasyon",
                                            "--kim", kim, "--gerekce", "Deprem simülasyonu (demo)"]),
        ("Toplanma ve atama", py + ["modules.toplanma.run", "--cevrimdisi"]),
        ("İhtiyaç hesabı", py + ["modules.lojistik.ihtiyac"]),
    ]
    return adimlar


def calistir(tohum: int = config.SIM_TOHUM, kim: str = "AFAD-Koordinasyon") -> list[dict]:
    sonuc = []
    for ad, komut in _adimlar(tohum, kim):
        print(f"[sim] ▶ {ad}")
        bas = time.monotonic()
        r = subprocess.run(komut, check=False)
        sonuc.append({"adim": ad, "kod": r.returncode, "sn": round(time.monotonic() - bas, 1)})
        if r.returncode != 0:
            raise SystemExit(f"[sim] '{ad}' adımı başarısız (çıkış kodu {r.returncode}); akış durdu")
    print("[sim] ✔ simülasyon tamam: " + ", ".join(f"{s['adim']} {s['sn']} sn" for s in sonuc))
    return sonuc


def main() -> None:
    p = argparse.ArgumentParser(description="Deprem simüle et (Rol 4)")
    p.add_argument("--tohum", type=int, default=config.SIM_TOHUM)
    p.add_argument("--kim", default="AFAD-Koordinasyon", help="afet ilanını veren görevli (denetim kaydına düşer)")
    p.add_argument("--onaysiz", action="store_true", help="afet ilanı onayını sorma (arayüz kendi onayını alır)")
    a = p.parse_args()
    if not a.onaysiz:
        cevap = input(f"Simülasyonda afet ilanı '{a.kim}' adına verilecek ve kilit açılacak. Devam? [e/H] ")
        if cevap.strip().lower() not in ("e", "evet"):
            raise SystemExit("[sim] iptal edildi")
    calistir(a.tohum, a.kim)


if __name__ == "__main__":
    main()

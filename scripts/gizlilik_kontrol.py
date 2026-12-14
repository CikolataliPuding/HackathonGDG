"""Gizlilik ve dürüstlük kurallarını (CLAUDE.md Bölüm 5) CI'da zorunlu kılar.

Kontroller:
1. Repoda görüntü/video dosyası yok (docs/ hariç).
2. data/raw/ ve data/shared/ repoya girmemiş.
3. Kod, kamera karesini diske yazmıyor (cv2.imwrite, VideoWriter).
4. data/mock/ altındaki her dosya meta.sentetik == true taşıyor.

Çalıştırma: python scripts/gizlilik_kontrol.py   (hata varsa çıkış kodu 1)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
MEDYA_UZANTILARI = {".mp4", ".avi", ".mov", ".mkv", ".jpg", ".jpeg", ".png", ".bmp"}
YASAK_KLASORLER = ("data/raw/", "data/shared/")
DISKE_YAZMA = re.compile(r"\b(imwrite|VideoWriter)\b")


def repodaki_dosyalar() -> list[str]:
    cikti = subprocess.run(
        ["git", "ls-files"], cwd=KOK, capture_output=True, text=True, check=True, encoding="utf-8"
    ).stdout
    return [s for s in cikti.splitlines() if s]


def main() -> int:
    hatalar: list[str] = []
    dosyalar = repodaki_dosyalar()

    for yol in dosyalar:
        if yol.startswith(YASAK_KLASORLER):
            hatalar.append(f"{yol}: data/raw/ ve data/shared/ repoya girmez")
        if Path(yol).suffix.lower() in MEDYA_UZANTILARI and not yol.startswith("docs/"):
            hatalar.append(f"{yol}: görüntü/video dosyası repoya girmez (sadece docs/ hariç)")

    for yol in dosyalar:
        if yol.endswith(".py") and yol.startswith(("modules/", "taslak/")):
            for no, satir in enumerate((KOK / yol).read_text(encoding="utf-8").splitlines(), 1):
                if DISKE_YAZMA.search(satir) and "noqa: gizlilik" not in satir:
                    hatalar.append(f"{yol}:{no}: kamera karesi diske yazılmaz ({satir.strip()})")

    for yol in sorted((KOK / "data" / "mock").glob("*.json")):
        meta = json.loads(yol.read_text(encoding="utf-8")).get("meta", {})
        if meta.get("sentetik") is not True:
            hatalar.append(f"data/mock/{yol.name}: sahte dosyada meta.sentetik true olmalı")

    if hatalar:
        print("Gizlilik kontrolü BAŞARISIZ:")
        for h in hatalar:
            print(f"  - {h}")
        return 1
    print(f"Gizlilik kontrolü geçti ({len(dosyalar)} dosya tarandı).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

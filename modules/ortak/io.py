"""JSON okuma/yazma yardımcıları.

- yaz_json(): atomik yazar (geçici dosya + yeniden adlandırma), arayüz yarım dosya okumaz.
- oku_json(): önce data/shared/, yoksa ya da bozuksa data/mock/ okur.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

KOK = Path(__file__).resolve().parents[2]
SHARED_DIR = KOK / "data" / "shared"
MOCK_DIR = KOK / "data" / "mock"
RAW_DIR = KOK / "data" / "raw"
CACHE_DIR = RAW_DIR / "cache"

DOSYALAR = (
    "binalar.json",
    "denetim_kaydi.json",
    "mahalleler.json",
    "merkezler.json",
    "merkez_doluluk.json",
    "atamalar.json",
    "ihtiyac.json",
    "deprem.json",
    "bina_durumu.json",
)


def simdi_iso() -> str:
    """Türkiye saatiyle (yerel saat varsayımı) ISO 8601 zaman damgası, saniye hassasiyetinde."""
    return datetime.now().replace(microsecond=0).isoformat()


def meta(uretici: str, **ek: Any) -> dict:
    """Standart meta nesnesi: {"uretici": "rol2", "zaman": "...", ...ek alanlar}."""
    return {"uretici": uretici, "zaman": simdi_iso(), **ek}


def yaz_json(ad: str, veri: dict, klasor: Path = SHARED_DIR) -> Path:
    """`veri`yi klasor/ad yoluna atomik olarak yazar ve yolu döner."""
    if "meta" not in veri:
        raise ValueError(f"{ad}: her dosya en üstte bir 'meta' nesnesi taşımalı")
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / ad
    fd, gecici = tempfile.mkstemp(prefix=f".{ad}.", suffix=".tmp", dir=klasor)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=2)
        os.replace(gecici, hedef)
    except BaseException:
        if os.path.exists(gecici):
            os.remove(gecici)
        raise
    return hedef


def oku_json(ad: str) -> tuple[dict, str]:
    """(veri, kaynak) döner; kaynak "shared" ya da "mock".

    Paylaşılan dosya yoksa ya da okunamıyorsa sahte dosyaya düşer; böylece bir
    modül çökse bile demo açılır.
    """
    paylasilan = SHARED_DIR / ad
    if paylasilan.exists():
        try:
            with open(paylasilan, encoding="utf-8") as f:
                return json.load(f), "shared"
        except (json.JSONDecodeError, OSError):
            pass
    with open(MOCK_DIR / ad, encoding="utf-8") as f:
        return json.load(f), "mock"

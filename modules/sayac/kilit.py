"""Rol 2 — Acil durum kilidi ve denetim kaydı (Sprint 3, CLAUDE.md 5.1 ve 7.2).

- afet_ilan_et(kim, gerekce)  : kilidi açar, "kilit_acildi" kaydı düşer.
- binalari_oku(kim, gerekce)  : kilit açıksa bina düzeyinde sonucu döner ve HER çağrıyı
                                kaydeder; kapalıysa boş liste döner (okuma yine kaydedilir:
                                "okuma_reddedildi").
- kilidi_kapat(kim, gerekce)  : elle kapatma.
- Kilit config.KILIT_SURESI_DK dakika sonra kendiliğinden kapanır; ilk fark edildiği anda
  bir kez "kilit_kapandi" kaydı düşülür VE data/shared/binalar.json boş yazılır (#10).
  Kapanışı fark eden herhangi bir çağrı (arayüzün acik_mi() yoklaması, `run --afet`
  izleyicisi, binalari_oku) dosyayı boşaltır; böylece süresi dolmuş tahmin dışarıda kalmaz.

Denetim kaydı (data/shared/denetim_kaydi.json) SADECE EKLEMELİDİR: bu modülde kayıt silen
ya da değiştiren bir fonksiyon yoktur. Ayrıca her kayıt bir önceki kaydın özetini taşır
(`ozet` = sha256(önceki_ozet + kayıt)); biri dosyada bir kaydı silerse ya da değiştirirse
`kaydi_dogrula()` bunu yakalar.

Kilit durumu ve model tahminleri modülün özel deposunda (data/raw/cache/, repoya girmez)
durur; dışarıya sadece kilit açıkken ve kayıt düşülerek çıkar.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import config
from modules.ortak.io import CACHE_DIR, SHARED_DIR, meta, yaz_json

KILIT_DOSYASI: Path = CACHE_DIR / "sayac_kilit.json"
TAHMIN_DOSYASI: Path = CACHE_DIR / "sayac_tahmin.json"
DENETIM_KLASORU: Path = SHARED_DIR
DENETIM_ADI = "denetim_kaydi.json"
BINALAR_KLASORU: Path = SHARED_DIR
BINALAR_ADI = "binalar.json"
_BASLANGIC_OZETI = "0" * 64


def _simdi(simdi: datetime | None) -> datetime:
    return (simdi or datetime.now()).replace(microsecond=0)


# --- Denetim kaydı (sadece ekleme) ------------------------------------------------
def _kayitlari_oku() -> list[dict]:
    yol = DENETIM_KLASORU / DENETIM_ADI
    if not yol.exists():
        return []
    return json.loads(yol.read_text(encoding="utf-8")).get("kayitlar", [])


def _ozet(onceki: str, kayit: dict) -> str:
    govde = {k: v for k, v in kayit.items() if k != "ozet"}
    return hashlib.sha256((onceki + json.dumps(govde, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def _kayit_ekle(islem: str, kim: str, gerekce: str, bina_id: str | None = None,
                simdi: datetime | None = None, **ek) -> dict:
    kayitlar = _kayitlari_oku()
    onceki = kayitlar[-1].get("ozet", _BASLANGIC_OZETI) if kayitlar else _BASLANGIC_OZETI
    kayit = {"zaman": _simdi(simdi).isoformat(), "kim": kim, "islem": islem,
             "bina_id": bina_id, "gerekce": gerekce, **ek}
    kayit["ozet"] = _ozet(onceki, kayit)
    yaz_json(DENETIM_ADI, {"meta": meta("rol2", sentetik=True), "kayitlar": [*kayitlar, kayit]},
             klasor=DENETIM_KLASORU)
    return kayit


def kaydi_dogrula() -> bool:
    """Zincir bozulmamışsa True. Silinen ya da değiştirilen kayıt zinciri kırar."""
    onceki = _BASLANGIC_OZETI
    for k in _kayitlari_oku():
        if "ozet" not in k:           # zincir öncesi (eski/elle yazılmış) kayıt
            return False
        if k["ozet"] != _ozet(onceki, k):
            return False
        onceki = k["ozet"]
    return True


# --- Paylaşılan binalar dosyası --------------------------------------------------------
def binalari_bosalt() -> Path:
    """binalar.json'ı boş ve afet_ilani=false yazar (gizlilik 5.1.2 / 5.1.5)."""
    bos = {"meta": meta("rol2", sentetik=True, afet_ilani=False), "binalar": [], "verisiz_binalar": []}
    return yaz_json(BINALAR_ADI, bos, klasor=BINALAR_KLASORU)


# --- Kilit durumu ------------------------------------------------------------------
def _durum_oku() -> dict:
    if not KILIT_DOSYASI.exists():
        return {"acik": False}
    return json.loads(KILIT_DOSYASI.read_text(encoding="utf-8"))


def _durum_yaz(durum: dict) -> None:
    KILIT_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    KILIT_DOSYASI.write_text(json.dumps(durum, ensure_ascii=False, indent=2), encoding="utf-8")


def durum(simdi: datetime | None = None) -> dict:
    """Güncel kilit durumu. Süre dolmuşsa kilidi kapatır ve bir kez kayıt düşer."""
    d = _durum_oku()
    if d.get("acik") and _simdi(simdi) >= datetime.fromisoformat(d["bitis"]):
        d = {**d, "acik": False, "kapanis": d["bitis"]}
        _durum_yaz(d)
        binalari_bosalt()
        _kayit_ekle("kilit_kapandi", "sistem", f"Süre doldu ({config.KILIT_SURESI_DK} dk)", simdi=simdi)
    return d


def kalan_sure(simdi: datetime | None = None) -> timedelta:
    """Kilit açıksa kapanışa kalan süre, kapalıysa sıfır."""
    d = durum(simdi)
    if not d.get("acik"):
        return timedelta(0)
    return max(datetime.fromisoformat(d["bitis"]) - _simdi(simdi), timedelta(0))


def acik_mi(simdi: datetime | None = None) -> bool:
    return bool(durum(simdi).get("acik"))


def afet_ilan_et(kim: str, gerekce: str, simdi: datetime | None = None) -> dict:
    """Kilidi KILIT_SURESI_DK dakikalığına açar (açıksa süreyi yeniler)."""
    if not kim or not gerekce:
        raise ValueError("Kilit açmak için 'kim' ve 'gerekce' zorunlu")
    s = _simdi(simdi)
    d = {"acik": True, "kim": kim, "gerekce": gerekce, "acilis": s.isoformat(),
         "bitis": (s + timedelta(minutes=config.KILIT_SURESI_DK)).isoformat()}
    _durum_yaz(d)
    _kayit_ekle("kilit_acildi", kim, gerekce, simdi=s, bitis=d["bitis"])
    return d


def kilidi_kapat(kim: str, gerekce: str, simdi: datetime | None = None) -> None:
    d = durum(simdi)
    if d.get("acik"):
        _durum_yaz({**d, "acik": False, "kapanis": _simdi(simdi).isoformat()})
        binalari_bosalt()
        _kayit_ekle("kilit_kapatildi", kim, gerekce, simdi=simdi)


# --- Tahmin deposu ve okuma ---------------------------------------------------------
def tahminleri_sakla(binalar: list[dict], verisiz_binalar: list[dict]) -> None:
    """Model çıktısını özel depoya koyar (bina düzeyi; daire düzeyi asla)."""
    TAHMIN_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    TAHMIN_DOSYASI.write_text(json.dumps({"binalar": binalar, "verisiz_binalar": verisiz_binalar},
                                         ensure_ascii=False), encoding="utf-8")


def binalari_oku(kim: str, gerekce: str, bina_id: str | None = None,
                 simdi: datetime | None = None) -> dict[str, list[dict]]:
    """Kilit açıksa {"binalar": [...], "verisiz_binalar": [...]} döner, kapalıysa iki liste de boş.

    Her çağrı denetim kaydına yazılır. bina_id verilirse sadece o bina döner.
    """
    if not kim or not gerekce:
        raise ValueError("Okuma için 'kim' ve 'gerekce' zorunlu")
    bos = {"binalar": [], "verisiz_binalar": []}
    if not acik_mi(simdi):
        _kayit_ekle("okuma_reddedildi", kim, gerekce, bina_id=bina_id, simdi=simdi)
        return bos
    _kayit_ekle("okuma", kim, gerekce, bina_id=bina_id, simdi=simdi)
    if not TAHMIN_DOSYASI.exists():
        return bos
    t = json.loads(TAHMIN_DOSYASI.read_text(encoding="utf-8"))
    if bina_id is not None:
        t = {k: [b for b in v if b["bina_id"] == bina_id] for k, v in t.items()}
    return t

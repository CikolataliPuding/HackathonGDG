"""Rol 2 — Akıllı sayaç modülü giriş noktası (Sprint 2).

Çalıştırma:
    python -m modules.sayac.run            # normal gün: binalar boş (gizlilik varsayılanı)
    python -m modules.sayac.run --afet     # afet ilanı: bina düzeyinde aralıklar yazılır

Yazar: data/shared/binalar.json, data/shared/denetim_kaydi.json
Okur : data/shared/mahalleler.json (yoksa data/mock/) -> hasar_olasiligi

Not: Acil durum kilidi (afet_ilan_et / binalari_oku / otomatik kapanma) Sprint 3'te
kilit.py ile gelecek. Şimdilik --afet bayrağı kilidi açar ve denetim kaydına
"kilit_acildi" ekler; kayıtlara sadece ekleme yapılır.
"""
from __future__ import annotations

import argparse
import json

import config
from modules.ortak.io import CACHE_DIR, SHARED_DIR, meta, oku_json, simdi_iso, yaz_json
from modules.ortak.schemas import dogrula
from modules.sayac import model


def _hasar_olasiliklari() -> dict[str, float]:
    mahalleler, kaynak = oku_json("mahalleler.json")
    print(f"[sayac] mahalleler.json kaynağı: {kaynak}")
    return {m["mahalle"]: m["hasar_olasiligi"] for m in mahalleler["mahalleler"]}


def _varsayilan_hasar() -> float:
    # Mahalle listede yoksa "orta" duyarlılık varsayılır (CLAUDE.md 7.3)
    return round(config.TABAN_HASAR_OLASILIGI * config.ZEMIN_AGIRLIGI["orta"], 3)


def binalar_dosyasi(afet_ilani: bool) -> dict:
    m = meta("rol2", sentetik=True, afet_ilani=afet_ilani)
    if not afet_ilani:
        # Gizlilik (5.1.2): afet ilanı yokken hiçbir doluluk tahmini dışarı çıkmaz
        return {"meta": m, "binalar": [], "verisiz_binalar": []}

    sonuc = model.egit_ve_tahmin_et()
    hasar = _hasar_olasiliklari()
    vh = _varsayilan_hasar()
    for df in (sonuc["binalar"], sonuc["verisiz_binalar"]):
        if len(df):
            df["hasar_olasiligi"] = df["mahalle"].map(hasar).fillna(vh)

    mt = sonuc["metrikler"]
    m["dogrulama"] = {"f1": mt["test_geceleri"]["f1"], "f1_makro": mt["test_geceleri"]["f1_makro"],
                      "aralik_kapsama": mt["aralik_kapsama"]["gerceklesen"]}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / "sayac_metrikler.json").write_text(json.dumps(mt, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
    return {"meta": m,
            "binalar": sonuc["binalar"].to_dict("records"),
            "verisiz_binalar": sonuc["verisiz_binalar"].to_dict("records")}


def _denetim_kaydi(afet_ilani: bool) -> dict:
    """Var olan paylaşılan kaydı okur ve sadece ekler; mock kayıtlarını devralmaz."""
    yol = SHARED_DIR / "denetim_kaydi.json"
    kayitlar = []
    if yol.exists():
        kayitlar = json.loads(yol.read_text(encoding="utf-8")).get("kayitlar", [])
    if afet_ilani:
        kayitlar.append({"zaman": simdi_iso(), "kim": "sayac.run", "islem": "kilit_acildi",
                         "bina_id": None, "gerekce": "Afet ilanı (demo, --afet)"})
    return {"meta": meta("rol2", sentetik=True), "kayitlar": kayitlar}


def main() -> None:
    p = argparse.ArgumentParser(description="Rol 2 akıllı sayaç")
    p.add_argument("--afet", action="store_true", help="afet ilanı: bina düzeyinde aralıkları yaz")
    afet = p.parse_args().afet

    binalar = binalar_dosyasi(afet)
    dogrula("binalar.json", binalar)
    denetim = _denetim_kaydi(afet)
    dogrula("denetim_kaydi.json", denetim)

    print(f"[sayac] binalar.json -> {yaz_json('binalar.json', binalar)} "
          f"({len(binalar['binalar'])} tahminli, {len(binalar['verisiz_binalar'])} verisiz)")
    print(f"[sayac] denetim_kaydi.json -> {yaz_json('denetim_kaydi.json', denetim)} "
          f"({len(denetim['kayitlar'])} kayıt)")
    if afet:
        print(f"[sayac] doğrulama: {binalar['meta']['dogrulama']}")


if __name__ == "__main__":
    main()

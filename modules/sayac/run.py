"""Rol 2 — Akıllı sayaç modülü giriş noktası.

Çalıştırma:
    python -m modules.sayac.run                  # kilidin şu anki durumuna göre yayınla
                                                 # (kapalıysa binalar boş: gizlilik varsayılanı)
    python -m modules.sayac.run --afet           # afet ilanı: kilidi aç + bina aralıklarını yayınla,
        [--kim "AFAD-Koordinasyon"]              # sonra AÇIK KALIP kilidi izler; süre dolunca
        [--gerekce "Afet ilanı"]                 # binalar.json'ı kendisi boşaltır (#10)
        [--beklemeden]                           # izlemeden hemen çık (arayüz açıksa yine boşalır)
    python -m modules.sayac.run --kapat          # kilidi elle kapat, binaları boşalt
    python -m modules.sayac.run --izle           # kilit süresi dolunca binaları otomatik boşalt

Yazar: data/shared/binalar.json, data/shared/denetim_kaydi.json (kilit.py üzerinden, sadece ekleme)
Okur : data/shared/mahalleler.json (yoksa data/mock/) -> hasar_olasiligi
"""
from __future__ import annotations

import argparse
import json
import time

import config
from modules.ortak.io import CACHE_DIR, SHARED_DIR, meta, oku_json, yaz_json
from modules.ortak.schemas import dogrula
from modules.sayac import kilit, model

YAYIN_KIM = "sayac.run"
YAYIN_GEREKCE = "Koordinasyon arayüzüne yayın"
IZLEME_ARALIGI_SN = 10


def _hasar_olasiliklari() -> dict[str, float]:
    mahalleler, kaynak = oku_json("mahalleler.json")
    print(f"[sayac] mahalleler.json kaynağı: {kaynak}")
    return {m["mahalle"]: m["hasar_olasiligi"] for m in mahalleler["mahalleler"]}


def _varsayilan_hasar() -> float:
    # Mahalle listede yoksa "orta" duyarlılık varsayılır (CLAUDE.md 7.3)
    return round(config.TABAN_HASAR_OLASILIGI * config.ZEMIN_AGIRLIGI["orta"], 3)


def tahmin_uret() -> dict:
    """Modeli çalıştırır, hasar olasılığını ekler, sonucu kilidin özel deposuna koyar."""
    sonuc = model.egit_ve_tahmin_et()
    hasar, vh = _hasar_olasiliklari(), _varsayilan_hasar()
    for df in (sonuc["binalar"], sonuc["verisiz_binalar"]):
        if len(df):
            df["hasar_olasiligi"] = df["mahalle"].map(hasar).fillna(vh)
    kilit.tahminleri_sakla(sonuc["binalar"].to_dict("records"), sonuc["verisiz_binalar"].to_dict("records"))
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / "sayac_metrikler.json").write_text(
        json.dumps(sonuc["metrikler"], ensure_ascii=False, indent=2), encoding="utf-8")
    return sonuc["metrikler"]


def binalar_dosyasi(afet_ilani: bool, okunan: dict | None = None, metrikler: dict | None = None,
                    kilit_bitis: str | None = None) -> dict:
    m = meta("rol2", sentetik=True, afet_ilani=afet_ilani)
    if not afet_ilani:
        # Gizlilik (5.1.2): afet ilanı yokken hiçbir doluluk tahmini dışarı çıkmaz
        return {"meta": m, "binalar": [], "verisiz_binalar": []}
    if kilit_bitis:
        m["kilit_bitis"] = kilit_bitis      # arayüz bu saatten sonra binaları göstermemeli
    if metrikler:
        m["dogrulama"] = {"f1": metrikler["test_geceleri"]["f1"],
                          "f1_makro": metrikler["test_geceleri"]["f1_makro"],
                          "aralik_kapsama": metrikler["aralik_kapsama"]["gerceklesen"]}
    okunan = okunan or {}
    return {"meta": m, "binalar": okunan.get("binalar", []), "verisiz_binalar": okunan.get("verisiz_binalar", [])}


def yayinla() -> dict:
    """Kilit açıksa tahmini üretip kayıtlı okuma ile yayınlar; kapalıysa boş yayınlar."""
    d = kilit.durum()
    if d.get("acik"):
        metrikler = tahmin_uret()
        okunan = kilit.binalari_oku(YAYIN_KIM, YAYIN_GEREKCE)
        veri = binalar_dosyasi(True, okunan, metrikler, d["bitis"])
    else:
        veri = binalar_dosyasi(False)
    dogrula("binalar.json", veri)
    print(f"[sayac] binalar.json -> {yaz_json('binalar.json', veri)} "
          f"({len(veri['binalar'])} tahminli, {len(veri['verisiz_binalar'])} verisiz, "
          f"kilit {'AÇIK' if d.get('acik') else 'kapalı'})")
    if not (SHARED_DIR / kilit.DENETIM_ADI).exists():
        yaz_json(kilit.DENETIM_ADI, {"meta": meta("rol2", sentetik=True), "kayitlar": []})
    if veri["meta"].get("dogrulama"):
        print(f"[sayac] doğrulama: {veri['meta']['dogrulama']}")
    return veri


def izle() -> None:
    """Kilit kapanana kadar bekler; kapanınca binalar.json boşaltılır (kilit.durum() yapar)."""
    print("[sayac] kilit izleniyor, süre dolunca binalar.json boşaltılacak. Ctrl+C ile çık")
    son_dakika = None
    try:
        while (kalan := kilit.kalan_sure()).total_seconds() > 0:
            dakika = int(kalan.total_seconds() // 60)
            if dakika != son_dakika and dakika % 10 == 0:
                print(f"[sayac] kilidin kapanmasına {dakika} dk var")
                son_dakika = dakika
            time.sleep(min(IZLEME_ARALIGI_SN, max(kalan.total_seconds(), 1)))
    except KeyboardInterrupt:
        print()
        print("[sayac] izleme durduruldu. Kilit hâlâ açık; arayüz açıksa süre dolunca dosya yine boşalır,"
              " değilse `python -m modules.sayac.run` ya da `--kapat` çalıştırın.")
        return
    yayinla()
    print("[sayac] kilit kapandı, binalar.json boşaltıldı")


def main() -> None:
    p = argparse.ArgumentParser(description="Rol 2 akıllı sayaç")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--afet", action="store_true", help="afet ilan et (kilidi aç) ve yayınla")
    g.add_argument("--kapat", action="store_true", help="kilidi elle kapat ve binaları boşalt")
    g.add_argument("--izle", action="store_true", help="kilit süresi dolunca binaları boşalt")
    p.add_argument("--beklemeden", action="store_true", help="--afet sonrası kilidi izlemeden çık")
    p.add_argument("--kim", default="AFAD-Koordinasyon")
    p.add_argument("--gerekce", default="Afet ilanı")
    a = p.parse_args()

    if a.afet:
        d = kilit.afet_ilan_et(a.kim, a.gerekce)
        print(f"[sayac] kilit açıldı, {d['bitis']} tarihinde kendiliğinden kapanacak")
    elif a.kapat:
        kilit.kilidi_kapat(a.kim, a.gerekce)
    yayinla()
    r = kilit.dogrulama_raporu()
    print(f"[sayac] denetim kaydı {'sağlam' if kilit.kaydi_dogrula() else 'BOZUK'} "
          f"(zincir {'sağlam' if r['zincir'] else 'kırık'}, çapa {r['capa']}, {r['kayit_sayisi']} kayıt)")
    if a.izle or (a.afet and not a.beklemeden):
        izle()


if __name__ == "__main__":
    main()

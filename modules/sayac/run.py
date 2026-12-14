"""Rol 2 — Akıllı sayaç modülü giriş noktası.

Çalıştırma:
    python -m modules.sayac.run                  # kilidin şu anki durumuna göre yayınla
                                                 # (kapalıysa binalar boş: gizlilik varsayılanı)
    python -m modules.sayac.run --afet           # afet ilanı: kilidi aç + bina aralıklarını yayınla
        [--kim "AFAD-Koordinasyon"]              # ve HEMEN dön. Süre dolunca binalar.json'ı
        [--gerekce "Afet ilanı"]                 # boşaltan izleyici arka planda başlar (#10);
        [--izleyicisiz]                          # günlüğü: data/raw/cache/sayac_izleyici.log
    python -m modules.sayac.run --kapat          # kilidi elle kapat, binaları boşalt
    python -m modules.sayac.run --sifirla        # demo öncesi temiz başlangıç: denetim kaydı ve
                                                 # çapasını BİRLİKTE data/raw/arsiv/'e taşır (#30)
    python -m modules.sayac.run --izle           # kilit süresi dolunca binaları otomatik boşalt

Yazar: data/shared/binalar.json, data/shared/denetim_kaydi.json (kilit.py üzerinden, sadece ekleme)
Okur : data/shared/mahalleler.json (yoksa data/mock/) -> hasar_olasiligi
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

import config
from modules.ortak.io import CACHE_DIR, KOK, RAW_DIR, SHARED_DIR, meta, oku_json, yaz_json
from modules.ortak.schemas import dogrula
from modules.sayac import birlestir, kilit, lcl, model, veri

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


VERI_KAYNAGI = "otomatik"   # "otomatik" (LCL varsa LCL), "lcl", "sentetik" ya da "simulasyon"
SIM_SAYAC_DIR = RAW_DIR / "sim" / "sayac"   # sayaç simülatörünün çıktısı (CLAUDE.md 7.5, adım 2)
KAMERA_GEREKCE = "Kamera sayımı ile birleştirme (7.2.1)"


def simulasyon_tablolari() -> dict:
    """Sayaç simülatörünün ürettiği tüketim (etiketler kullanılmaz; model sentetikte eğitilir)."""
    import pandas as pd

    adlar = ("binalar", "haneler", "tuketim")
    if not all((SIM_SAYAC_DIR / f"{a}.csv").exists() for a in adlar):
        raise FileNotFoundError(f"simülasyon verisi yok: {SIM_SAYAC_DIR} (önce modules.simulasyon.sayac_sim)")
    t = {a: pd.read_csv(SIM_SAYAC_DIR / f"{a}.csv") for a in adlar}
    t["tuketim"]["zaman"] = pd.to_datetime(t["tuketim"]["zaman"])
    t["tuketim"]["dolu"] = float("nan")      # simülasyonun "gerçeği" tahmine sızmasın
    for sutun in ("veri_eksik_neden", "son_okuma_zamani"):
        if sutun in t["binalar"]:
            t["binalar"][sutun] = t["binalar"][sutun].astype(object).where(t["binalar"][sutun].notna(), None)
    t["kaynak"] = "simulasyon"
    return t


def _tahmin_verisi(t):
    """Bina tahmininin yapılacağı tüketim: gerçek LCL eğrileri (varsa) ya da sentetik.

    LCL yoksa ya da okunamazsa sessizce sentetiğe düşer; internetsiz demo bozulmaz.
    """
    if VERI_KAYNAGI == "simulasyon":
        return simulasyon_tablolari()        # demo akışı: yoksa hata verir, sessizce sentetiğe düşmez
    if VERI_KAYNAGI == "sentetik" or (VERI_KAYNAGI == "otomatik" and not lcl.mevcut_mu()):
        return None
    try:
        return lcl.tahmin_tablolari(t)
    except Exception as e:  # noqa: BLE001 - LCL isteğe bağlı; hata demoyu durdurmamalı
        print(f"[sayac] UYARI: LCL kullanılamadı ({e}); sentetik tüketimle devam")
        return None


def tahmin_uret() -> dict:
    """Modeli çalıştırır, hasar olasılığını ekler, sonucu kilidin özel deposuna koyar.

    Eğitim ve doğruluk her zaman etiketli sentetik veride; binaların tahmini LCL varsa gerçek
    Londra kış eğrilerinden (bkz. modules/sayac/lcl.py).
    """
    t = veri.yukle()
    sonuc = model.egit_ve_tahmin_et(t, _tahmin_verisi(t))
    hasar, vh = _hasar_olasiliklari(), _varsayilan_hasar()
    for df in (sonuc["binalar"], sonuc["verisiz_binalar"]):
        if len(df):
            df["hasar_olasiligi"] = df["mahalle"].map(hasar).fillna(vh)
    binalar = sonuc["binalar"].to_dict("records")
    # Apartman kamerası (7.2.1): kilitli alandaki sayım sadece kilit üzerinden okunur ve birleştirilir
    kameralar = kilit.kamera_sayimlarini_oku(YAYIN_KIM, KAMERA_GEREKCE)
    sonuc["metrikler"]["birlestirme"] = birlestir.binalara_uygula(binalar, sonuc.get("ornekler", {}), kameralar)
    kilit.tahminleri_sakla(binalar, sonuc["verisiz_binalar"].to_dict("records"))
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
        kaynak = metrikler.get("tahmin_kaynagi")
        m["veri_kaynagi"] = {"lcl": lcl.ETIKET, "simulasyon": "simulasyon"}.get(kaynak, "sentetik")
        if kaynak == "simulasyon":
            m["kaynak"] = "simulasyon"      # 5.2.7: arayüzde "Simülasyon" etiketi
        if metrikler.get("birlestirme"):
            m["birlestirme"] = metrikler["birlestirme"]
        m["dogrulama"] = {"f1": metrikler["test_geceleri"]["f1"],
                          "f1_makro": metrikler["test_geceleri"]["f1_makro"],
                          "aralik_kapsama": metrikler["aralik_kapsama"]["gerceklesen"]}
        if "esik" in metrikler:
            e = metrikler["esik"]
            m["dogrulama"].update({
                "dolu_esigi": e["secilen"]["esik"],
                "dolu_bos_sanilan": e["secilen"]["dolu_bos_sanilan"],          # tehlikeli hata (test)
                "dolu_bos_sanilan_orani": e["secilen"]["dolu_bos_sanilan_orani"],
                "herkes_evde_f1_makro": e["herkes_evde"]["f1_makro"]})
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


IZLEYICI_GUNLUGU = CACHE_DIR / "sayac_izleyici.log"


def denetim_durumunu_yaz() -> None:
    r = kilit.dogrulama_raporu()
    print(f"[sayac] denetim kaydı {'sağlam' if kilit.kaydi_dogrula() else 'BOZUK'} "
          f"(zincir {'sağlam' if r['zincir'] else 'kırık'}, çapa {r['capa']}, {r['kayit_sayisi']} kayıt)")
    if r["kurcalama"]:
        print(f"[sayac] UYARI: denetim kaydında {r['kurcalama']} kez kurcalama tespit edildi "
              "(ayrıntı: denetim kaydındaki 'kurcalama_tespit' kayıtları)")


def arka_planda_izle() -> int | None:
    """Kilit süresini izleyen ayrı bir süreç başlatır ve beklemeden döner.

    `--afet` terminali tutmasın diye (README'deki sıradaki adımlar çalışabilsin): izleyici
    süre dolunca binalar.json'ı boşaltır. Arayüz açıksa acik_mi() yoklaması da aynı işi yapar.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    secenek: dict = {}
    if sys.platform == "win32":
        secenek["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        secenek["start_new_session"] = True
    try:
        with open(IZLEYICI_GUNLUGU, "a", encoding="utf-8") as gunluk:
            surec = subprocess.Popen(
                [sys.executable, "-u", "-m", "modules.sayac.run", "--izle", "--yayinlamadan"],
                cwd=KOK, stdin=subprocess.DEVNULL, stdout=gunluk, stderr=subprocess.STDOUT, **secenek)
    except OSError as e:
        print(f"[sayac] UYARI: arka plan izleyicisi başlatılamadı ({e}). Arayüz açıksa süre dolunca "
              "dosya yine boşalır; değilse `python -m modules.sayac.run --izle` çalıştırın.")
        return None
    print(f"[sayac] kilit izleyicisi arka planda başladı (pid {surec.pid}, günlük: {IZLEYICI_GUNLUGU})")
    return surec.pid


def main() -> None:
    p = argparse.ArgumentParser(description="Rol 2 akıllı sayaç")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--afet", action="store_true", help="afet ilan et (kilidi aç) ve yayınla")
    g.add_argument("--kapat", action="store_true", help="kilidi elle kapat ve binaları boşalt")
    g.add_argument("--izle", action="store_true", help="kilit süresi dolunca binaları boşalt")
    g.add_argument("--sifirla", action="store_true",
                   help="denetim kaydı ve çapasını birlikte arşive taşı (demo öncesi temiz başlangıç)")
    p.add_argument("--izleyicisiz", action="store_true", help="--afet sonrası arka plan izleyicisini başlatma")
    p.add_argument("--beklemeden", action="store_true", help=argparse.SUPPRESS)  # eski ad; artık varsayılan
    p.add_argument("--yayinlamadan", action="store_true", help=argparse.SUPPRESS)  # izleyici: model yeniden çalışmasın
    p.add_argument("--kaynak", choices=["otomatik", "lcl", "sentetik", "simulasyon"], default="otomatik",
                   help="bina tahmininin tüketim kaynağı (eğitim her zaman sentetik etiketle)")
    p.add_argument("--kim", default="AFAD-Koordinasyon")
    p.add_argument("--gerekce", default="Afet ilanı")
    a = p.parse_args()
    global VERI_KAYNAGI
    VERI_KAYNAGI = a.kaynak

    if a.sifirla:
        if kilit.acik_mi():
            raise SystemExit("[sayac] kilit açıkken sıfırlanmaz; önce --kapat")
        for yol in kilit.sifirla():
            print(f"[sayac] arşive taşındı: {yol}")
    if a.afet:
        d = kilit.afet_ilan_et(a.kim, a.gerekce)
        print(f"[sayac] kilit açıldı, {d['bitis']} tarihinde kendiliğinden kapanacak")
    elif a.kapat:
        kilit.kilidi_kapat(a.kim, a.gerekce)
    if not a.yayinlamadan:
        yayinla()
        denetim_durumunu_yaz()
    if a.izle:
        izle()                                   # ön planda bekler
    elif a.afet and not a.izleyicisiz:
        arka_planda_izle()                       # arka planda bekler, bu komut hemen döner

if __name__ == "__main__":
    main()

"""Isınma merkezlerinin yardım ihtiyacı: kameranın saydığı kişi sayısı × kişi başı ihtiyaç.

Okur : merkezler.json (Rol 3: kapasite, jeneratör), merkez_doluluk.json (Rol 1: içerideki kişi)
Yazar: data/shared/ihtiyac.json
Çalıştırma: python -m modules.lojistik.ihtiyac

Dürüstlük (CLAUDE.md 5.2):
- Katsayılar config.py'de, kaynak sayfalarıyla (Sphere El Kitabı 2018). Ekip varsayımı olanlar
  meta.varsayimlar'da listelenir; arayüz/sunum onları "varsayım" diye anar.
- İhtiyaç, merkezde ŞU AN bulunan kişi sayısından hesaplanır; yoldaki ya da gelecek kişileri içermez.
- Kamerası olmayan merkezlerin sayısı sahte veriden geliyorsa o satır sentetik işaretlenir.

AGİS rotası (#23) soba ve jeneratör dağıtımını bu dosyadan okuyacak.
"""
from __future__ import annotations

import math

import config
from modules.ortak.io import meta, oku_json, yaz_json
from modules.ortak.schemas import dogrula

DOSYA_ADI = "ihtiyac.json"


def merkez_ihtiyaci(merkez: dict, kisi: int) -> dict:
    """Bir merkez için günlük ihtiyaç. Sayılar yukarı yuvarlanır (eksik kalmaktansa fazla)."""
    k = config.IHTIYAC_KISI_BASI
    kisi = max(0, int(kisi))
    return {
        "su_litre_gun": kisi * k["su_litre_gun"],
        "gida_kcal_gun": kisi * k["gida_kcal_gun"],
        "battaniye_adet": kisi * k["battaniye_adet"],
        "soba_adet": math.ceil(kisi / config.IHTIYAC_KISI_BASINA_SOBA) if kisi else 0,
        "jenerator_adet": 1 if merkez.get("jenerator_gerekli") and kisi else 0,
        "gereken_kapali_alan_m2": round(kisi * k["kapali_alan_m2"], 1),
    }


def hesapla(merkezler: list[dict], doluluk: list[dict], doluluk_sentetik: bool) -> dict:
    sayim = {d["merkez_id"]: d for d in doluluk}
    satirlar, toplam = [], {}
    for m in merkezler:
        d = sayim.get(m["merkez_id"])
        kisi = int(d["iceride"]) if d else 0
        # Satır bazında sentetik: Rol 1 her satıra "sentetik" yazıyor (#36); yoksa dosyanın meta'sı
        sentetik = bool(d.get("sentetik", doluluk_sentetik)) if d else True
        ihtiyac = merkez_ihtiyaci(m, kisi)
        satirlar.append({
            "merkez_id": m["merkez_id"], "ad": m.get("ad", ""), "kisi": kisi,
            "kapasite": m.get("kapasite"),
            "doluluk_orani": round(kisi / m["kapasite"], 3) if m.get("kapasite") else None,
            "sayim_var": d is not None, "sentetik": sentetik,
            "guncelleme": d.get("guncelleme") if d else None,
            "ihtiyac": ihtiyac,
        })
        for ad, deger in ihtiyac.items():
            toplam[ad] = round(toplam.get(ad, 0) + deger, 1)
    return {"merkezler": satirlar, "toplam": toplam}


def main() -> None:
    merkezler_veri, mk = oku_json("merkezler.json")
    doluluk_veri, dk = oku_json("merkez_doluluk.json")
    sonuc = hesapla(merkezler_veri.get("merkezler", []), doluluk_veri.get("merkezler", []),
                    bool(doluluk_veri.get("meta", {}).get("sentetik", True)))
    veri = {
        "meta": meta(
            "rol4",
            sentetik=any(s["sentetik"] for s in sonuc["merkezler"]) or mk == "mock" or dk == "mock",
            katsayilar=config.IHTIYAC_KISI_BASI | {"kisi_basina_soba": config.IHTIYAC_KISI_BASINA_SOBA},
            katsayi_kaynagi=config.IHTIYAC_KAYNAK,
            katsayilar_dogrulandi=config.IHTIYAC_KATSAYILARI_DOGRULANDI,
            varsayimlar=config.IHTIYAC_VARSAYIMLAR,
            kaynaklar={"merkezler": mk, "merkez_doluluk": dk},
        ),
        **sonuc,
    }
    dogrula(DOSYA_ADI, veri)
    print(f"[ihtiyac] {DOSYA_ADI} -> {yaz_json(DOSYA_ADI, veri)}")
    t = sonuc["toplam"]
    print(f"[ihtiyac] toplam: {t.get('su_litre_gun', 0):.0f} L su/gün, {t.get('battaniye_adet', 0):.0f} battaniye, "
          f"{t.get('soba_adet', 0):.0f} soba, {t.get('jenerator_adet', 0):.0f} jeneratör"
          + ("" if config.IHTIYAC_KATSAYILARI_DOGRULANDI else " (katsayılar doğrulanmadı)"))


if __name__ == "__main__":
    main()

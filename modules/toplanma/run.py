"""Rol 3 toplanma: zemin + merkezler + risk + atama -> üç JSON.

Çalıştırma:
    python -m modules.toplanma.run                # OSM dener, olmazsa mock'a düşer
    python -m modules.toplanma.run --cevrimdisi   # OSM'ye hiç gitmez (demo/sunum güvenliği)
    python -m modules.toplanma.run --yenile       # OSM önbelleğini yok sayıp yeniden çeker

Üretir: data/shared/mahalleler.json, merkezler.json, atamalar.json
Okur:   data/shared/merkez_doluluk.json (Rol 1), binalar.json (Rol 2, varsa nüfus için)
        Hepsi yoksa data/mock/'a düşer.

Not (döngü): Rol 2, hasar olasılığını bizim mahalleler.json'dan okuyor; biz de nüfusu onun
binalar.json'ından. Sıra: toplanma -> sayac -> toplanma. İlk turda nüfus varsayılandan gelir.
"""
from __future__ import annotations

import argparse

import config
from modules.ortak.io import meta, oku_json, yaz_json
from modules.ortak.schemas import dogrula
from modules.toplanma import atama, bagimlilik, osm, risk, sabitler, zemin
from modules.toplanma.atama import ata
from modules.toplanma.atama_optimal import ata_optimal
from modules.toplanma.merkezler import merkezleri_hazirla


def mahalle_konumlari(cevrimdisi: bool) -> tuple[list[dict], str]:
    """OSM mahalleleri; yüksek duyarlı mahalle OSM'de yoksa mock konumuyla eklenir."""
    mock = {m["mahalle"]: m for m in oku_json("mahalleler.json")[0]["mahalleler"] if "lat" in m}
    osm_liste = None if cevrimdisi else osm.mahalleleri_cek()

    if not osm_liste:
        return [{"mahalle": ad, "lat": m["lat"], "lon": m["lon"], "konum_kaynagi": "mock"}
                for ad, m in mock.items()], "mock"

    liste = [{**m, "konum_kaynagi": "osm"} for m in osm_liste]
    var_olan = {zemin.normalize_ad(m["mahalle"]) for m in liste}
    for ad in config.YUKSEK_DUYARLI_MAHALLELER:
        if zemin.normalize_ad(ad) not in var_olan and ad in mock:
            liste.append({"mahalle": ad, "lat": mock[ad]["lat"], "lon": mock[ad]["lon"], "konum_kaynagi": "mock"})

    # Sınır poligonu (GeoJSON) OSM'de varsa eklenir; yoksa alan hiç yazılmaz, arayüz daire çizer.
    sinirlar = {zemin.normalize_ad(k): v for k, v in (osm.mahalle_sinirlarini_cek() or {}).items()}
    for m in liste:
        if (sinir := sinirlar.get(zemin.normalize_ad(m["mahalle"]))) is not None:
            m["sinir"] = sinir
    return liste, "osm"


def bina_ozeti() -> tuple[dict[str, int], dict[str, int], str]:
    """Rol 2'nin binalar.json'ından (nüfus, verisiz bina sayısı, nüfus kaynağı); anahtarlar normalize ad.

    - Nüfus: tahminli binaların kişi aralığı orta noktalarının toplamı. Mock binalar yalnızca
      birkaç örnek bina olduğundan mahalle nüfusu yerine geçmez; sadece data/shared/ kullanılır.
    - "Veri yoksa gri" (CLAUDE.md 5.2.6): verisiz binalar 0 kişi SAYILMAZ, ayrıca sayılıp uyarı olur.
      Bu sayım mock'tan da yapılır ki demo bu durumu gösterebilsin.
    """
    veri, kaynak = oku_json("binalar.json")
    if not veri.get("meta", {}).get("afet_ilani"):
        return {}, {}, "varsayilan"
    verisiz: dict[str, int] = {}
    for b in veri.get("verisiz_binalar", []):  # alan eski dosyalarda yok -> boş liste
        k = zemin.normalize_ad(b["mahalle"])
        verisiz[k] = verisiz.get(k, 0) + 1
    if kaynak != "shared":
        return {}, verisiz, "varsayilan"
    toplam: dict[str, float] = {}
    for b in veri.get("binalar", []):
        k = zemin.normalize_ad(b["mahalle"])
        toplam[k] = toplam.get(k, 0) + (b["kisi_min"] + b["kisi_max"]) / 2
    return {k: round(v) for k, v in toplam.items()}, verisiz, "binalar_shared"


def mahalle_nufusu(sayac_toplami: int | None) -> tuple[int, str]:
    """(nüfus, kaynak). Issue #12: Rol 2 mahalle başına sadece birkaç bina üretir; bu binaların
    toplamı mahallenin tamamı değildir. Bu yüzden varsayılan mahalle nüfusu alt sınırdır:
    sayaç toplamı onu aşarsa (mahallenin büyük kısmı kapsanıyorsa) sayaç kullanılır."""
    if sayac_toplami is None:
        return sabitler.VARSAYILAN_MAHALLE_NUFUSU, "varsayilan"
    if sayac_toplami > sabitler.VARSAYILAN_MAHALLE_NUFUSU:
        return sayac_toplami, "sayac"
    return sabitler.VARSAYILAN_MAHALLE_NUFUSU, "varsayilan_alt_sinir"


def main(cevrimdisi: bool = False, yenile: bool = False) -> None:
    if yenile:
        osm.mahalleleri_cek(yenile=True)
        osm.mahalle_sinirlarini_cek(yenile=True)
        osm.merkezleri_cek(yenile=True)

    # 1) Mahalleler: konum + zemin + risk
    konumlar, mahalle_kaynagi = mahalle_konumlari(cevrimdisi)
    nufuslar, verisizler, nufus_kaynagi = bina_ozeti()
    ruzgar_sogugu = round(risk.ruzgar_sogugu_c(config.HAVA_SICAKLIK_C, config.HAVA_RUZGAR_KMH), 1)
    yasli_dahil = risk.yasli_bileseni_dahil()
    gaz_kesik = {zemin.normalize_ad(a) for a in config.GAZ_KESIK_MAHALLELER}

    mahalleler = []
    for k in konumlar:
        z = zemin.zemin_bilgisi(k["mahalle"])
        yasli = risk.yasli_orani(k["mahalle"])
        gaz_var = zemin.normalize_ad(k["mahalle"]) not in gaz_kesik  # bağımlılık grafı senaryosu (#27)
        puan = risk.risk_puani(ruzgar_sogugu, yasli, z["hasar_olasiligi"], config.TABAN_HASAR_OLASILIGI,
                               yasli_dahil=yasli_dahil, gaz_var=gaz_var)
        anahtar = zemin.normalize_ad(k["mahalle"])
        nufus, nufus_k = mahalle_nufusu(nufuslar.get(anahtar))
        mahalleler.append({
            "mahalle": k["mahalle"], **z,
            "yasli_orani": yasli, "yasli_orani_puanda": yasli_dahil, "ruzgar_sogugu_c": ruzgar_sogugu,
            "gaz_var": gaz_var,
            "risk_kademesi": risk.kademe(puan), "risk_puani": round(puan, 3),
            "nufus_tahmini": nufus,
            "nufus_kaynagi": nufus_k,
            "verisiz_bina_sayisi": verisizler.get(anahtar, 0),
            # Varsayım: hasarlı binadaki kişiler merkeze gider (beklenen değer).
            "barinma_ihtiyaci": round(nufus * z["hasar_olasiligi"]),
            "lat": k["lat"], "lon": k["lon"], "konum_kaynagi": k["konum_kaynagi"],
            **({"sinir": k["sinir"]} if "sinir" in k else {}),
        })

    # 2) Merkezler + anlık doluluk
    merkezler, merkez_kaynagi = merkezleri_hazirla(cevrimdisi)
    doluluk_veri, doluluk_kaynagi = oku_json("merkez_doluluk.json")
    doluluk = {d["merkez_id"]: d["iceride"] for d in doluluk_veri.get("merkezler", [])}

    # 3) Bağımlılık grafı (#27): gaz/elektrik/yol kesintilerini yay; erişimi kapalı merkeze kimse gitmez
    kesinti_uyarilari = bagimlilik.kesintileri_uygula(mahalleler, merkezler)
    zemin.merkezlere_zemin_ekle(merkezler)  # #38: merkezin bölgesinin zemin duyarlılığı (mahalleyi graf buldu)
    erisilebilir = [m for m in merkezler if m["erisim_var"]]

    # 4) Atama: optimal (PuLP) dene, olmazsa açgözlü
    sonuc = ata_optimal(mahalleler, erisilebilir, doluluk) if sabitler.ATAMA_YONTEMI == "optimal" else None
    atama_yontemi = "optimal" if sonuc is not None else "acgozlu"
    atamalar, uyarilar = sonuc if sonuc is not None else ata(mahalleler, erisilebilir, doluluk)
    uyarilar = kesinti_uyarilari + atama.bina_kontrolu_uyarilari(merkezler, atamalar) + uyarilar
    # "Veri yoksa gri": verisiz binası olan mahalleler en üstte, ayrıca belirtilir.
    veri_yok_uyarilari = [
        f"{m['mahalle']}: {m['verisiz_bina_sayisi']} binada veri yok "
        f"(kişi sayısı bilinmiyor, 0 sayılmadı; barınma ihtiyacı eksik tahmin olabilir)"
        for m in mahalleler if m["verisiz_bina_sayisi"] > 0
    ]
    uyarilar = veri_yok_uyarilari + uyarilar

    # Sentetik: mock'a düşülen ya da varsayılan nüfus/yaşlı oranı kullanılan her durumda true
    sentetik = (
        "mock" in (mahalle_kaynagi, merkez_kaynagi)
        or nufus_kaynagi == "varsayilan"
        or not sabitler.YASLI_ORANI
        or bool(bagimlilik.senaryo_kesintileri())
    )
    kaynaklar = {
        "mahalle_konum": mahalle_kaynagi, "merkezler": merkez_kaynagi,
        "nufus": nufus_kaynagi, "doluluk": doluluk_kaynagi, "atama_yontemi": atama_yontemi,
    }
    ortak_meta = {
        "sentetik": sentetik, "kaynaklar": kaynaklar,
        "yasli_bileseni": "puanda" if yasli_dahil else
        "puana katılmadı: mahalle yaş verisi yok (yasli_orani = TÜİK 2025 Türkiye geneli %11,1)",
        "senaryo_kesintileri": {
            "not": "Gerçek kesinti verisi değil, senaryo varsayımı (config.py)",
            "gaz_kesik": config.GAZ_KESIK_MAHALLELER, "elektrik_kesik": config.ELEKTRIK_KESIK_MAHALLELER,
            "erisimi_kapali_merkezler": config.ERISIMI_KAPALI_MERKEZLER,
        },
    }

    ciktilar = {
        "mahalleler.json": {"meta": meta("rol3", **ortak_meta), "mahalleler": mahalleler},
        "merkezler.json": {"meta": meta("rol3", **ortak_meta), "merkezler": merkezler},
        "atamalar.json": {"meta": meta("rol3", **ortak_meta), "atamalar": atamalar, "uyarilar": uyarilar},
    }
    for ad, veri in ciktilar.items():
        dogrula(ad, veri)  # sözleşmeyi bozarsak burada patlar, dosya yazılmaz
    for ad, veri in ciktilar.items():
        print(f"[toplanma] {ad} -> {yaz_json(ad, veri)}")

    kademeler = {k: sum(m["risk_kademesi"] == k for m in mahalleler) for k in ("Kritik", "Yüksek", "Orta")}
    print(f"[toplanma] {len(mahalleler)} mahalle {kademeler}, {len(merkezler)} merkez, "
          f"{len(atamalar)} atama, {len(uyarilar)} uyarı · kaynaklar: {kaynaklar}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="AYAZ Rol 3: toplanma alanları")
    p.add_argument("--cevrimdisi", action="store_true", help="OSM'ye gitme, mock/önbellek kullan")
    p.add_argument("--yenile", action="store_true", help="OSM önbelleğini yenile")
    a = p.parse_args()
    main(cevrimdisi=a.cevrimdisi, yenile=a.yenile)

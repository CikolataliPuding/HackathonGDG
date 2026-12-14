"""Rol 1 — Kamera simülatörü: apartman girişindeki kameranın SAHTE sayımı (CLAUDE.md 4.10, 7.1, 7.5 adım 3; #61).

Gerçek sistemde her apartmanın girişindeki kamera giren/çıkan sayar (görüntü binada işlenir, dışarı sadece
sayılar çıkar) ve bina başına son değeri düzenli olarak merkeze gönderir. Demoda kamera yok; bu modül
"Deprem simüle et" akışında aynı dosyayı aynı biçimde üretir.

Nasıl çalışır (sunum notu, 5.2.7):
  Kameralı her bina için önce "gerçek" bir gün kurulur: son sıfırlamada (depremden 23 saat önce) içeride kaç kişi
  vardı, o andan depreme kadar kaç kişi gerçekten girip çıktı, deprem anında içeride kaç kişi var. Sonra kamera bu
  geçişleri hatalı sayar: her gerçek geçiş duyarlılık olasılığıyla sayılır (kalanı kaçırılır), ayrıca kesinlik
  oranına göre bir miktar çift/fazladan sayım eklenir. Kameranın "içeride" sayısı sıfırlamadaki sayı + sayılan
  giren - sayılan çıkan olur; hata geçiş sayısıyla birikir. Sonuç tohumludur: aynı tohum her zaman aynı sayıları
  verir. Hata oranları (config.SIM_KAMERA_*) ölçülmüş değil, varsayımdır. Simülasyon sonucu doğruluk kanıtı değildir.

Kurallar (4.10, 5.1.7):
- Çıktı KİLİTLİ ALANA yazılır: data/raw/cache/bina_kamera.json. data/shared/'a yazılmaz; arayüz ve başka modül
  doğrudan okumaz, sadece Rol 2'nin kilidi afet ilanında okuyup sayaçla birleştirir.
- Bina başına sadece son değer; geçmiş ve tek tek geçişlerin saati tutulmaz.
- `iceride` sıfırın altına inmez. Kamerasız bina dosyada yer almaz (birleştirmede "kamera_yok").
- `meta.kaynak = "simulasyon"`, `meta.sentetik = true`. `hata` null: bu oranlar ölçülmedi (4.10).

Girdi (7.5 adım 2 -> 3): sayaç simülatörünün (modules/simulasyon/sayac_sim.py) yazdığı
data/raw/sim/gercek_kisi.json: bina başına deprem anındaki "gerçek" kişi sayısı. Varsa kamera bu sayıdan başlar
(uret(gercek=...)); yoksa sayı daire sayısından uydurulur. Bu dosya paylaşılmaz, sadece burada okunur.

Bina listesi (bina_listesi()), kamera sayımının sayaçla AYNI binalara eşleşmesi için şu sırayla:
  1. data/raw/sim/gercek_kisi.json (simülasyon akışı; sayaç modeli de aynı simüle binaları okur).
  2. Paylaşılan binalar.json (afet ilanında dolu).
  3. Sayacın bina kaydı data/raw/sentetik/binalar.csv (simülasyon dışında sayaç tek başına çalıştıysa).
  4. data/mock/binalar.json (sayaç hiç çalışmadıysa demo yine açılsın).
Akışta kamera simülatörü afet ilanından ÖNCE çalışır; o anda binalar.json boştur (5.1.2). Mock'a düşülseydi
kimlikler aynı ama binalar farklı olurdu (ör. B001 sayaçta 14, mock'ta 16 daire) ve birleştirme kamera sayısını
yanlış binaya bağlardı.

Tek başına: python -m modules.kamera.simulator [--tohum 2026] [--goster]
  --goster: sayımları terminalde bina bina yazar (GEÇİCİ deneme görünümü; sadece simülasyon verisi).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import datetime, timedelta

import config
from modules.ortak.io import CACHE_DIR, MOCK_DIR, RAW_DIR, oku_json, yaz_json

# Sayaç simülatörünün "gerçek" kişi sayısı (modules/simulasyon/sayac_sim.SIM_DIR / "gercek_kisi.json") ve Rol 2'nin
# bina kaydı (modules/sayac/veri.CIKTI_DIR / "binalar.csv"). O modüller pandas istediği için import edilmez; yollar
# burada tekrar yazılır, aynı oldukları testte doğrulanır.
GERCEK_KISI = RAW_DIR / "sim" / "gercek_kisi.json"
SAYAC_BINA_KAYDI = RAW_DIR / "sentetik" / "binalar.csv"

# --- Demo varsayımları (gerçek veri değil) -------------------------------------------------------------
HANE_BUYUKLUGU = 2.3  # daire başına kişi (sahte veri ölçeği)
EVDE_ORANI = (0.6, 0.9)  # sıfırlamada ve deprem gecesi evde olanların daire başına oranı
GECIS_DAIRE = (2.0, 3.2)  # sıfırlamadan depreme kadar daire başına gerçek giriş sayısı
SIFIRLAMA_ONCESI_SAAT = 23  # son sıfırlama depremden bu kadar saat önce (sayaç elle eşitlendi varsayımı)


def _sayac_bina_kaydi(yol=None) -> list[dict]:
    """Sayacın bina kaydını okur (yoksa ya da okunamazsa boş liste)."""
    yol = yol or SAYAC_BINA_KAYDI
    try:
        with open(yol, encoding="utf-8", newline="") as f:
            return [{"bina_id": r["bina_id"], "mahalle": r.get("mahalle", ""), "daire_sayisi": int(r["daire_sayisi"])}
                    for r in csv.DictReader(f)]
    except (OSError, KeyError, ValueError):
        return []


def gercek_kisiler(yol=None) -> dict[str, dict]:
    """Sayaç simülatörünün gerçek kişi sayıları {bina_id: {"kisi", "daire_sayisi", ...}}; yoksa boş."""
    yol = yol or GERCEK_KISI
    try:
        with open(yol, encoding="utf-8") as f:
            return {b["bina_id"]: b for b in json.load(f)["binalar"] if "kisi" in b and "daire_sayisi" in b}
    except (OSError, KeyError, TypeError, ValueError):
        return {}


def bina_listesi() -> tuple[list[dict], str]:
    """Simülasyonun binaları ve kaynağı (modül notu: gercek_kisi.json > binalar.json > sayacın bina kaydı > mock)."""
    gercek = gercek_kisiler()
    if gercek:
        return list(gercek.values()), "sayaç simülatörü (gercek_kisi.json)"
    veri, kaynak = oku_json("binalar.json")
    binalar = veri.get("binalar", []) + veri.get("verisiz_binalar", [])
    if binalar:
        return binalar, f"binalar.json ({kaynak})"
    binalar = _sayac_bina_kaydi()
    if binalar:
        return binalar, "sayacın bina kaydı"
    with open(MOCK_DIR / "binalar.json", encoding="utf-8") as f:
        veri = json.load(f)
    return veri.get("binalar", []) + veri.get("verisiz_binalar", []), "mock binalar.json (sayaç henüz çalışmadı)"


def _bernoulli_say(rng: random.Random, n: int, p: float) -> int:
    return sum(rng.random() < p for _ in range(n))


def _kamera_say(rng: random.Random, gercek_gecis: int, duyarlilik: float, kesinlik: float) -> int:
    """Kameranın saydığı geçiş: gerçeklerin duyarlılık kadarı + kesinliğe göre çift/fazladan sayım."""
    yakalanan = _bernoulli_say(rng, gercek_gecis, duyarlilik)
    fazla_orani = duyarlilik * (1 / kesinlik - 1) if kesinlik > 0 else 0.0  # beklenen fazladan / gerçek geçiş
    return yakalanan + _bernoulli_say(rng, gercek_gecis, min(1.0, fazla_orani))


def _bina_sayimi(bina: dict, rng: random.Random, gercek_simdi: int | None, zaman: datetime,
                 duyarlilik: float, kesinlik: float) -> dict:
    daire = bina.get("daire_sayisi", 1)
    sifirlamada = round(daire * HANE_BUYUKLUGU * rng.uniform(*EVDE_ORANI))
    if gercek_simdi is None:
        gercek_simdi = round(daire * HANE_BUYUKLUGU * rng.uniform(*EVDE_ORANI))
    giren = round(daire * rng.uniform(*GECIS_DAIRE))
    cikan = sifirlamada + giren - gercek_simdi
    if cikan < 0:  # çıkandan fazla giren olamaz: gerçek girişi artır
        giren, cikan = giren - cikan, 0
    sayilan_giren = _kamera_say(rng, giren, duyarlilik, kesinlik)
    sayilan_cikan = _kamera_say(rng, cikan, duyarlilik, kesinlik)
    son_gonderim = zaman - timedelta(seconds=rng.randrange(config.KAMERA_GONDERIM_SN))
    return {
        "bina_id": bina["bina_id"],
        "iceride": max(0, sifirlamada + sayilan_giren - sayilan_cikan),  # #31: sıfırın altına inmez
        "giren_toplam": sayilan_giren,
        "cikan_toplam": sayilan_cikan,
        "son_sifirlama": (zaman - timedelta(hours=SIFIRLAMA_ONCESI_SAAT)).isoformat(),
        "gecis_sifirlamadan_beri": sayilan_giren + sayilan_cikan,
        "hata": None,  # ölçülmüş oran yok (4.10); birleştirme varsayılan belirsizliği kullanır
        "guncelleme": son_gonderim.isoformat(),
    }


def uret(binalar: list[dict], tohum: int = config.SIM_TOHUM, zaman: str = config.DEPREM_ZAMANI,
         gercek: dict[str, int] | None = None, duyarlilik: float = config.SIM_KAMERA_DUYARLILIK,
         kesinlik: float = config.SIM_KAMERA_KESINLIK) -> dict:
    """bina_kamera.json içeriğini üretir (dosyaya yazmaz).

    gercek: {bina_id: deprem anındaki gerçek kişi sayısı} (sayaç simülatöründen); verilmezse uydurulur.
    """
    an = datetime.fromisoformat(zaman)
    sayimlar = []
    for bina in binalar:
        rng = random.Random(f"{tohum}-{bina['bina_id']}")
        if rng.random() >= config.SIM_KAMERALI_BINA_ORANI:
            continue  # girişinde kamera yok: dosyada yer almaz
        sayimlar.append(_bina_sayimi(bina, rng, (gercek or {}).get(bina["bina_id"]), an, duyarlilik, kesinlik))
    meta = {"uretici": "rol1", "zaman": zaman, "kaynak": "simulasyon", "sentetik": True, "tohum": tohum,
            "varsayim": {"duyarlilik": duyarlilik, "kesinlik": kesinlik,
                         "kamerali_bina_orani": config.SIM_KAMERALI_BINA_ORANI}}
    return {"meta": meta, "binalar": sayimlar}


def tablo_metni(veri: dict, binalar: list[dict]) -> str:
    """Terminal için bina bina tablo (GEÇİCİ deneme görünümü, sadece simülasyon verisi)."""
    sayim = {x["bina_id"]: x for x in veri["binalar"]}
    satirlar = [f"=== Kamera simülatörü · {veri['meta']['zaman'].replace('T', ' ')} · SİMÜLASYON (sahte veri) ===",
                f"{'Bina':<6}{'Mahalle':<14}{'Daire':>6}{'Giren':>7}{'Çıkan':>7}{'İçeride':>9}   Sıfırlamadan beri",
                "-" * 66]
    kamerasiz = []
    for b in binalar:
        x = sayim.get(b["bina_id"])
        if x is None:
            kamerasiz.append(b)
            continue
        satirlar.append(f"{b['bina_id']:<6}{b.get('mahalle', '?'):<14}{b.get('daire_sayisi', '?'):>6}"
                        f"{x['giren_toplam']:>7}{x['cikan_toplam']:>7}{x['iceride']:>9}   "
                        f"{x['gecis_sifirlamadan_beri']} geçiş")
    for b in kamerasiz:
        satirlar.append(f"{b['bina_id']:<6}{b.get('mahalle', '?'):<14}{b.get('daire_sayisi', '?'):>6}"
                        f"{'–':>7}{'–':>7}{'–':>9}   kamera yok (veri yok, insan olmadığı anlamına gelmez)")
    satirlar += ["-" * 66, f"{len(sayim)} binada kamera sayımı, {len(kamerasiz)} binada kamera yok. "
                 "Kamera sayısı tek başına kesin değildir; sayaçla birleştirilip aralık olarak gösterilir."]
    return "\n".join(satirlar)


def main(argv: list[str] | None = None) -> None:
    arg = argparse.ArgumentParser(description="Kamera simülatörü: data/raw/cache/bina_kamera.json (kilitli alan)")
    arg.add_argument("--tohum", type=int, default=config.SIM_TOHUM, help="aynı tohum aynı sayıları verir")
    arg.add_argument("--goster", action="store_true", help="sayımları terminalde bina bina yaz (geçici deneme)")
    a = arg.parse_args(argv)
    binalar, kaynak = bina_listesi()
    gercek = {b: g["kisi"] for b, g in gercek_kisiler().items()} or None
    veri = uret(binalar, tohum=a.tohum, gercek=gercek)
    veri["meta"]["gercek_kaynagi"] = "sayac_simulatoru" if gercek else "uydurma (daire sayısından)"
    yol = yaz_json("bina_kamera.json", veri, klasor=CACHE_DIR)  # kilitli alan, data/shared değil (5.1.7)
    print(f"[kamera-sim] {len(binalar)} bina ({kaynak}), {len(veri['binalar'])} kameralı -> {yol} "
          f"(SİMÜLASYON, tohum {a.tohum})")
    if a.goster:
        print(tablo_metni(veri, binalar))


if __name__ == "__main__":
    main()

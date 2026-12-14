"""PuLP ile optimal mahalle -> merkez ataması (CLAUDE.md 7.3: "zaman kalırsa PuLP sürümü").

Doğrusal program:
    x[m, c] >= 0   m mahallesinden c merkezine giden kişi
    u[m]    >= 0   hiçbir merkeze sığmayan kişi

    her m:  sum_c x[m, c] + u[m] = barınma ihtiyacı[m]
    her c:  sum_m x[m, c]       <= boş yer[c]  (%90 eşiğine kadar)

    en aza indir:  sum x[m, c] * mesafe_km[m, c] * zemin_carpani[c]  +  sum u[m] * ceza[kademe(m)]

Ceza katsayıları mesafe teriminden kat kat büyük olduğu için çözücü önce Kritik, sonra Yüksek,
sonra Orta mahallelerin herkesini yerleştirir; ancak bundan sonra toplam yürüme mesafesini kısaltır.
Açgözlü sürümden farkı: bir Kritik mahalle en yakın merkezi "kapıp" başka bir Kritik mahalleyi
uzağa göndermez; toplam mesafe birlikte en aza iner.

PuLP yoksa ya da çözücü optimal çözüm bulamazsa None döner; çağıran açgözlü sürüme düşer.
"""
from __future__ import annotations

from modules.toplanma.atama import bos_yerler, oncelik_sirasi, yer_yok_uyarisi, yonlendirme_uyarisi, zemin_carpani
from modules.toplanma.mesafe import haversine_m

# Kişi başı "yerleştirilemedi" cezası (km cinsinden mesafe birimiyle). En uzak atama birkaç km;
# bu katsayılar herhangi bir mesafe kazancının bir kişiyi dışarıda bırakmaya değmeyeceğini garanti eder.
CEZA = {"Kritik": 1_000_000, "Yüksek": 10_000, "Orta": 100}
COZUCU_SURE_SN = 20


def _degisken(pulp, model, ad: str):
    """Negatif olmayan tamsayı değişken. PuLP 4 API'si (model.add_variable) varsa onu, yoksa eskisini kullanır."""
    if hasattr(model, "add_variable"):
        return model.add_variable(ad, lowBound=0, cat="Integer")
    return pulp.LpVariable(ad, lowBound=0, cat="Integer")


def _cozucu(pulp):
    """Kurulu ilk CBC çözücüsü: PuLP 4'te COIN_CMD (pip install pulp[cbc]), 3.x'te paketle gelen CBC."""
    import warnings

    for ad in ("COIN_CMD", "PULP_CBC_CMD"):
        sinif = getattr(pulp, ad, None)
        if sinif is None:
            continue
        with warnings.catch_warnings():  # 3.x'te PULP_CBC_CMD için 4.0 kullanımdan kaldırma uyarısı
            warnings.simplefilter("ignore", DeprecationWarning)
            cozucu = sinif(msg=False, timeLimit=COZUCU_SURE_SN)
            if cozucu.available():
                return cozucu
    return None


def _ceza(mah: dict) -> float:
    """Kademe cezası, kademe içinde risk puanıyla büyür: yer yetmezse önce puanı yüksek olan yerleşir."""
    return CEZA[mah["risk_kademesi"]] * (1 + mah.get("risk_puani", 0))


def ata_optimal(mahalleler: list[dict], merkezler: list[dict], doluluk: dict[str, int]):
    """(atamalar, uyarılar) ya da PuLP/çözücü yoksa None."""
    try:
        import pulp  # ağır paket, CI'da yok
    except ImportError:
        return None

    uyarilar: list[str] = []
    gecerli = []
    for m in oncelik_sirasi(mahalleler):
        ihtiyac = int(m.get("barinma_ihtiyaci", 0))
        if ihtiyac <= 0:
            continue
        if "lat" not in m or "lon" not in m:
            uyarilar.append(f"{m['mahalle']}: konum bilinmiyor, atama yapılamadı ({ihtiyac} kişi)")
            continue
        gecerli.append(m)
    if not gecerli or not merkezler:
        return [], uyarilar + [yer_yok_uyarisi(m["mahalle"], int(m["barinma_ihtiyaci"])) for m in gecerli]

    bos_yer = bos_yerler(merkezler, doluluk)
    km = {(i, m["merkez_id"]): haversine_m(mah["lat"], mah["lon"], m["lat"], m["lon"]) / 1000
          for i, mah in enumerate(gecerli) for m in merkezler}
    # Zemin cezalı maliyet (#38): açgözlü sürümle aynı formül; mesafe_m kaydı gerçek mesafeyi korur.
    maliyet = {(i, m["merkez_id"]): km[(i, m["merkez_id"])] * zemin_carpani(m)
               for i in range(len(gecerli)) for m in merkezler}

    model = pulp.LpProblem("ayaz_atama", pulp.LpMinimize)
    x = {k: _degisken(pulp, model, f"x_{k[0]}_{k[1]}") for k in km}
    u = {i: _degisken(pulp, model, f"u_{i}") for i in range(len(gecerli))}
    model += (pulp.lpSum(x[k] * maliyet[k] for k in km)
              + pulp.lpSum(u[i] * _ceza(mah) for i, mah in enumerate(gecerli)))
    for i, mah in enumerate(gecerli):
        model += pulp.lpSum(x[(i, m["merkez_id"])] for m in merkezler) + u[i] == int(mah["barinma_ihtiyaci"])
    for m in merkezler:
        model += pulp.lpSum(x[(i, m["merkez_id"])] for i in range(len(gecerli))) <= bos_yer[m["merkez_id"]]

    cozucu = _cozucu(pulp)
    if cozucu is None:
        return None
    try:
        durum = model.solve(cozucu)
    except pulp.PulpSolverError:
        return None
    if pulp.LpStatus[durum] != "Optimal":
        return None

    atamalar = []
    kalan_yer = dict(bos_yer)
    for i, mah in enumerate(gecerli):
        for m in sorted(merkezler, key=lambda c: maliyet[(i, c["merkez_id"])]):
            kisi = round(x[(i, m["merkez_id"])].value() or 0)
            if kisi > 0:
                kalan_yer[m["merkez_id"]] -= kisi
                atamalar.append({
                    "mahalle": mah["mahalle"], "risk_kademesi": mah["risk_kademesi"], "merkez_id": m["merkez_id"],
                    "kisi": kisi, "mesafe_m": round(km[(i, m["merkez_id"])] * 1000),
                    "zemin_cezali_maliyet": round(maliyet[(i, m["merkez_id"])] * 1000),
                })
        yerlesmeyen = round(u[i].value() or 0)
        if yerlesmeyen > 0:
            uyarilar.append(yer_yok_uyarisi(mah["mahalle"], yerlesmeyen))

    uyarilar += _yonlendirme_uyarilari(gecerli, merkezler, atamalar, bos_yer, maliyet)
    return atamalar, uyarilar


def _yonlendirme_uyarilari(gecerli, merkezler, atamalar, bos_yer, maliyet) -> list[str]:
    """En uygun (en düşük maliyetli) merkezi baştan dolu olduğu için başka merkeze gönderilen mahalleler
    (merkez başına tek mesaj)."""
    mesajlar, uyarilmis = [], set()
    for i, mah in enumerate(gecerli):
        en_yakin = min(merkezler, key=lambda c: maliyet[(i, c["merkez_id"])])["merkez_id"]
        gittigi = [a["merkez_id"] for a in atamalar if a["mahalle"] == mah["mahalle"]]
        if bos_yer[en_yakin] == 0 and gittigi and en_yakin not in uyarilmis:
            mesajlar.append(yonlendirme_uyarisi(en_yakin, mah["mahalle"], gittigi[0]))
            uyarilmis.add(en_yakin)
    return mesajlar

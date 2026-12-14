"""Mahalle -> ısınma merkezi ataması (açgözlü).

Kurallar (CLAUDE.md 7.3):
- Önce Kritik, sonra Yüksek, sonra Orta mahalleler; kademe içinde puanı yüksek olan önce.
- Her mahalle, boş yeri olan en yakın merkeze gider; sığmazsa kalanı sonraki en yakına bölünür.
- Bir merkez kapasitesinin config.MERKEZ_DOLULUK_ESIGI (%90) oranına ulaşınca yeni gelen
  almaz; bu yüzden başka merkeze yönlendirilen ilk mahalle `uyarilar`a yazılır (merkez başına
  tek mesaj). Hiçbir merkeze sığmayan kişiler için "ek merkez gerekli" uyarısı çıkar.
- Mesafe kuş uçuşudur (yol ağı lojistik modülünün işi).
"""
from __future__ import annotations

import config
from modules.toplanma.mesafe import haversine_m

KADEME_SIRASI = {"Kritik": 0, "Yüksek": 1, "Orta": 2}


def ata(mahalleler: list[dict], merkezler: list[dict], doluluk: dict[str, int]) -> tuple[list[dict], list[str]]:
    """
    mahalleler: {"mahalle", "risk_kademesi", "risk_puani", "barinma_ihtiyaci", "lat", "lon"}
    merkezler:  merkezler.json kayıtları
    doluluk:    {merkez_id: şu an içerideki kişi} (merkez_doluluk.json'dan; yoksa 0)
    """
    esik = config.MERKEZ_DOLULUK_ESIGI
    # Her merkezin eşiğe kadar alabileceği ek kişi
    bos_yer = {m["merkez_id"]: max(0, int(m["kapasite"] * esik) - doluluk.get(m["merkez_id"], 0)) for m in merkezler}
    yuzde = int(esik * 100)
    dolu_uyarisi_verildi: set[str] = set()
    atamalar: list[dict] = []
    uyarilar: list[str] = []

    sirali = sorted(mahalleler, key=lambda m: (KADEME_SIRASI[m["risk_kademesi"]], -m.get("risk_puani", 0)))
    for mah in sirali:
        kalan = int(mah.get("barinma_ihtiyaci", 0))
        if kalan <= 0:
            continue
        if "lat" not in mah or "lon" not in mah:
            uyarilar.append(f"{mah['mahalle']}: konum bilinmiyor, atama yapılamadı ({kalan} kişi)")
            continue

        yakindan_uzaga = sorted(merkezler, key=lambda m: haversine_m(mah["lat"], mah["lon"], m["lat"], m["lon"]))
        atlanan_dolu: str | None = None  # bu mahalle için atlanan ilk (en yakın) dolu merkez
        for merkez in yakindan_uzaga:
            mid = merkez["merkez_id"]
            if bos_yer[mid] <= 0:
                atlanan_dolu = atlanan_dolu or mid
                continue
            alinan = min(kalan, bos_yer[mid])
            bos_yer[mid] -= alinan
            kalan -= alinan
            mesafe = haversine_m(mah["lat"], mah["lon"], merkez["lat"], merkez["lon"])
            atamalar.append({
                "mahalle": mah["mahalle"], "risk_kademesi": mah["risk_kademesi"],
                "merkez_id": mid, "kisi": alinan, "mesafe_m": round(mesafe),
            })
            if atlanan_dolu and atlanan_dolu not in dolu_uyarisi_verildi:
                uyarilar.append(
                    f"{atlanan_dolu} kapasitesinin %{yuzde}'ına ulaştı, "
                    f"{mah['mahalle']} sakinleri {mid}'e yönlendiriliyor"
                )
                dolu_uyarisi_verildi.add(atlanan_dolu)  # her dolu merkez için tek mesaj
            atlanan_dolu = None
            if kalan == 0:
                break
        if kalan > 0:
            uyarilar.append(f"{mah['mahalle']}: {kalan} kişi için hiçbir merkezde yer kalmadı (ek merkez gerekli)")

    return atamalar, uyarilar

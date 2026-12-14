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


def bos_yerler(merkezler: list[dict], doluluk: dict[str, int]) -> dict[str, int]:
    """Her merkezin %90 eşiğine kadar alabileceği ek kişi sayısı."""
    esik = config.MERKEZ_DOLULUK_ESIGI
    return {m["merkez_id"]: max(0, int(m["kapasite"] * esik) - doluluk.get(m["merkez_id"], 0)) for m in merkezler}


def oncelik_sirasi(mahalleler: list[dict]) -> list[dict]:
    """Önce Kritik, sonra Yüksek, sonra Orta; kademe içinde puanı yüksek olan önce."""
    return sorted(mahalleler, key=lambda m: (KADEME_SIRASI[m["risk_kademesi"]], -m.get("risk_puani", 0)))


def yonlendirme_uyarisi(dolu_mid: str, mahalle: str, hedef_mid: str) -> str:
    return (
        f"{dolu_mid} kapasitesinin %{int(config.MERKEZ_DOLULUK_ESIGI * 100)}'ına ulaştı, "
        f"{mahalle} sakinleri {hedef_mid}'e yönlendiriliyor"
    )


def yer_yok_uyarisi(mahalle: str, kisi: int) -> str:
    return f"{mahalle}: {kisi} kişi için hiçbir merkezde yer kalmadı (ek merkez gerekli)"


def _yerlestir(mah: dict, merkezler: list[dict], bos_yer: dict[str, int], uyarilmis: set[str]):
    """Bir mahalleyi yakından uzağa merkezlere dağıtır; (atamalar, uyarılar, kalan) döner. bos_yer'i günceller."""
    kalan = int(mah.get("barinma_ihtiyaci", 0))
    atamalar, uyarilar = [], []
    yakindan_uzaga = sorted(merkezler, key=lambda m: haversine_m(mah["lat"], mah["lon"], m["lat"], m["lon"]))
    atlanan_dolu: str | None = None  # bu mahalle için atlanan ilk (en yakın) dolu merkez
    for merkez in yakindan_uzaga:
        if kalan == 0:
            break
        mid = merkez["merkez_id"]
        if bos_yer[mid] <= 0:
            atlanan_dolu = atlanan_dolu or mid
            continue
        alinan = min(kalan, bos_yer[mid])
        bos_yer[mid] -= alinan
        kalan -= alinan
        atamalar.append({
            "mahalle": mah["mahalle"], "risk_kademesi": mah["risk_kademesi"], "merkez_id": mid, "kisi": alinan,
            "mesafe_m": round(haversine_m(mah["lat"], mah["lon"], merkez["lat"], merkez["lon"])),
        })
        if atlanan_dolu and atlanan_dolu not in uyarilmis:
            uyarilar.append(yonlendirme_uyarisi(atlanan_dolu, mah["mahalle"], mid))
            uyarilmis.add(atlanan_dolu)  # her dolu merkez için tek mesaj
        atlanan_dolu = None
    return atamalar, uyarilar, kalan


def ata(mahalleler: list[dict], merkezler: list[dict], doluluk: dict[str, int]) -> tuple[list[dict], list[str]]:
    """Açgözlü atama.

    mahalleler: {"mahalle", "risk_kademesi", "risk_puani", "barinma_ihtiyaci", "lat", "lon"}
    merkezler:  merkezler.json kayıtları
    doluluk:    {merkez_id: şu an içerideki kişi} (merkez_doluluk.json'dan; yoksa 0)
    """
    bos_yer = bos_yerler(merkezler, doluluk)
    uyarilmis: set[str] = set()
    atamalar: list[dict] = []
    uyarilar: list[str] = []
    for mah in oncelik_sirasi(mahalleler):
        ihtiyac = int(mah.get("barinma_ihtiyaci", 0))
        if ihtiyac <= 0:
            continue
        if "lat" not in mah or "lon" not in mah:
            uyarilar.append(f"{mah['mahalle']}: konum bilinmiyor, atama yapılamadı ({ihtiyac} kişi)")
            continue
        yeni, mesajlar, kalan = _yerlestir(mah, merkezler, bos_yer, uyarilmis)
        atamalar += yeni
        uyarilar += mesajlar
        if kalan > 0:
            uyarilar.append(yer_yok_uyarisi(mah["mahalle"], kalan))
    return atamalar, uyarilar

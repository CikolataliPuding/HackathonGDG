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
ya da değiştiren bir fonksiyon yoktur. Kurcalamaya karşı iki katman (#11):

1. Zincir: her kayıt bir önceki kaydın özetini taşır (`ozet` = sha256(önceki_ozet + kayıt)).
   Özensiz silme ya da değiştirme zinciri kırar.
2. Çapa: son özet ve kayıt sayısı ayrı bir dosyada da tutulur (CAPA_DOSYASI). Bir kaydı silip
   zinciri baştan hesaplayan biri de çapayla uyuşmaz.
3. Kalıcı tespit (#30): her yazmadan önce kayıt çapayla karşılaştırılır; uyumsuzsa önce
   "kurcalama_tespit" kaydı düşülür ve tespit çapaya da işlenir. Böylece silmeden sonraki ilk
   yazma silmeyi "uyumlu" hale getiremez. Bilinçli temiz başlangıç için `sifirla()` iki
   dosyayı birlikte arşive taşır (`python -m modules.sayac.run --sifirla`).

Sınır (dürüstlük, CLAUDE.md 5.2): çapa şimdilik aynı makinede duruyor; iki dosyaya birden
yazabilen biri ikisini de değiştirebilir ya da ikisini birden silip temiz başlangıç gibi
gösterebilir. Tam koruma için çapanın ayrı bir sunucuda ya da
bir kez yazılabilir bir depoda tutulması gerekir.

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
KAMERA_DOSYASI: Path = CACHE_DIR / "bina_kamera.json"   # 4.10, kilitli alan (Rol 1 yazar)
CAPA_DOSYASI: Path = CACHE_DIR / "sayac_denetim_capa.json"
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


def _yaz(kayitlar: list[dict], islem: str, kim: str, gerekce: str, bina_id: str | None,
         simdi: datetime | None, ek: dict) -> tuple[list[dict], dict]:
    onceki = kayitlar[-1].get("ozet", _BASLANGIC_OZETI) if kayitlar else _BASLANGIC_OZETI
    kayit = {"zaman": _simdi(simdi).isoformat(), "kim": kim, "islem": islem,
             "bina_id": bina_id, "gerekce": gerekce, **ek}
    kayit["ozet"] = _ozet(onceki, kayit)
    return [*kayitlar, kayit], kayit


def _kayit_ekle(islem: str, kim: str, gerekce: str, bina_id: str | None = None,
                simdi: datetime | None = None, **ek) -> dict:
    """Kayıt ekler. Önce kayıt dosyasını çapayla karşılaştırır (#30): uyumsuzluk varsa
    (kayıt silinmiş/kesilmiş/değiştirilmiş, çapa silinmiş) önce kalıcı bir
    "kurcalama_tespit" kaydı düşer; yeni yazma eski kurcalamayı gizleyemez."""
    kayitlar = _kayitlari_oku()
    capa = _capa_oku()
    kurcalamalar = list(capa.get("kurcalamalar", [])) if capa else []
    sorun = _tutarsizlik(kayitlar, capa)
    if sorun:
        tespit = {"neden": sorun, "eski_kayit_sayisi": capa.get("kayit_sayisi") if capa else None,
                  "yeni_kayit_sayisi": len(kayitlar), "eski_son_ozet": capa.get("son_ozet") if capa else None}
        kayitlar, k = _yaz(kayitlar, "kurcalama_tespit", "sistem",
                           f"Denetim kaydı çapayla uyuşmuyor: {sorun}", None, simdi, tespit)
        kurcalamalar.append({"zaman": k["zaman"], **tespit})
    kayitlar, kayit = _yaz(kayitlar, islem, kim, gerekce, bina_id, simdi, ek)
    yaz_json(DENETIM_ADI, {"meta": meta("rol2", sentetik=True), "kayitlar": kayitlar}, klasor=DENETIM_KLASORU)
    _capa_yaz(kayit["ozet"], len(kayitlar), kurcalamalar)
    return kayit


def _capa_oku() -> dict | None:
    if not CAPA_DOSYASI.exists():
        return None
    return json.loads(CAPA_DOSYASI.read_text(encoding="utf-8"))


def _capa_yaz(son_ozet: str, kayit_sayisi: int, kurcalamalar: list[dict] | None = None) -> None:
    CAPA_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    CAPA_DOSYASI.write_text(json.dumps({"son_ozet": son_ozet, "kayit_sayisi": kayit_sayisi,
                                        "kurcalamalar": kurcalamalar or []}, ensure_ascii=False),
                            encoding="utf-8")


def _zincir_saglam(kayitlar: list[dict]) -> bool:
    onceki = _BASLANGIC_OZETI
    for k in kayitlar:
        if "ozet" not in k or k["ozet"] != _ozet(onceki, k):   # zincir öncesi ya da bozuk kayıt
            return False
        onceki = k["ozet"]
    return True


def _tutarsizlik(kayitlar: list[dict], capa: dict | None) -> str | None:
    """Kayıt dosyası ile çapa uyuşmuyorsa nedeni; uyuşuyorsa (ya da ikisi de yoksa) None."""
    if capa is None:
        return "çapa yok ama kayıt var" if kayitlar else None
    if not _zincir_saglam(kayitlar):
        return "zincir kırık"
    son = kayitlar[-1].get("ozet") if kayitlar else None
    if capa.get("kayit_sayisi") != len(kayitlar) or capa.get("son_ozet") != son:
        return (f"kayıt sayısı {capa.get('kayit_sayisi')} olmalıydı, {len(kayitlar)} bulundu"
                if capa.get("kayit_sayisi") != len(kayitlar) else "son kayıt değiştirilmiş")
    return None


def dogrulama_raporu() -> dict:
    """{"zincir": bool, "capa": "uyumlu" | "uyumsuz" | "yok", "kayit_sayisi": int,
        "kurcalama": int}  — kurcalama: şimdiye kadar tespit edilip çapaya işlenmiş sayısı."""
    kayitlar = _kayitlari_oku()
    capa = _capa_oku()
    if capa is None:
        durum_ = "yok"
    else:
        durum_ = "uyumsuz" if _tutarsizlik(kayitlar, capa) else "uyumlu"
    tespit_kayitlari = sum(k.get("islem") == "kurcalama_tespit" for k in kayitlar)
    kurcalama = max(len(capa.get("kurcalamalar", [])) if capa else 0, tespit_kayitlari)
    return {"zincir": _zincir_saglam(kayitlar), "capa": durum_, "kayit_sayisi": len(kayitlar),
            "kurcalama": kurcalama}


def kaydi_dogrula() -> bool:
    """Zincir sağlam, çapa uyumlu VE geçmişte kurcalama tespit edilmemişse True.

    Hiç kayıt ve çapa yoksa True (temiz başlangıç). Çapası olmayan dolu kayıt False:
    çapayı silmek kurcalamayı gizlemesin. Tespit edilen kurcalama kalıcıdır (#30).
    """
    r = dogrulama_raporu()
    if r["kurcalama"]:
        return False
    if r["kayit_sayisi"] == 0:
        return r["capa"] in ("yok", "uyumlu")
    return r["zincir"] and r["capa"] == "uyumlu"


def sifirla(arsiv_klasoru: Path | None = None) -> list[Path]:
    """Demo için bilinçli temiz başlangıç: kayıt ve çapayı BİRLİKTE arşive taşır (silmez).

    Kurcalama sayılmaz, çünkü iki dosya birlikte ve bir arada saklanarak kaldırılır.
    """
    arsiv = arsiv_klasoru or (CACHE_DIR.parent / "arsiv")
    arsiv.mkdir(parents=True, exist_ok=True)
    damga = datetime.now().strftime("%Y%m%dT%H%M%S")
    tasinan = []
    for kaynak, ad in ((DENETIM_KLASORU / DENETIM_ADI, "denetim_kaydi"), (CAPA_DOSYASI, "denetim_capa")):
        if kaynak.exists():
            hedef = arsiv / f"{ad}_{damga}.json"
            kaynak.replace(hedef)
            tasinan.append(hedef)
    return tasinan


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


# --- Bina durumu bildirimi (#49) -------------------------------------------------------
BINA_DURUMU_ADI = "bina_durumu.json"
BINA_DURUMLARI = ("yikik", "saglam")


def _bildirimleri_oku() -> list[dict]:
    yol = BINALAR_KLASORU / BINA_DURUMU_ADI
    if not yol.exists():
        return []
    return json.loads(yol.read_text(encoding="utf-8")).get("bildirimler", [])


def bina_durumu_bildir(bina_id: str, durum: str, kim: str, gerekce: str, kaynak: str = "arayuz",
                       simdi: datetime | None = None) -> dict:
    """Sahadan gelen bina durumunu kaydeder (sistem hasar tahmin etmez, CLAUDE.md 5.2.4).

    Sadece ekleme; bir binanın son bildirimi geçerlidir. Her bildirim denetim kaydına da düşer
    (bina düzeyindeki veriye erişimin gerekçesi). Kilit kapalıyken de bildirim yapılabilir.
    """
    if durum not in BINA_DURUMLARI:
        raise ValueError(f"durum {BINA_DURUMLARI} olmalı")
    if not (bina_id and kim and gerekce):
        raise ValueError("bina_id, kim ve gerekce zorunlu")
    bildirim = {"bina_id": bina_id, "durum": durum, "kim": kim,
                "zaman": _simdi(simdi).isoformat(), "kaynak": kaynak}
    yaz_json(BINA_DURUMU_ADI, {"meta": meta("rol2", sentetik=True), "bildirimler": [*_bildirimleri_oku(), bildirim]},
             klasor=BINALAR_KLASORU)
    _kayit_ekle("bina_durumu_bildirildi", kim, gerekce, bina_id=bina_id, simdi=simdi, durum=durum)
    return bildirim


def bina_durumlari() -> dict[str, dict]:
    """Bina başına geçerli (son) bildirim."""
    son: dict[str, dict] = {}
    for b in _bildirimleri_oku():
        son[b["bina_id"]] = b
    return son


def oncelik_sirala(binalar: list[dict], durumlar: dict[str, dict] | None = None) -> list[dict]:
    """Yıkık bildirilenler en üstte, bildirimsizler ortada, sağlam bildirilenler en altta.

    Her binaya `durum` eklenir ("yikik" / "saglam" / None). Grup içinde mevcut sıra korunur.
    """
    durumlar = bina_durumlari() if durumlar is None else durumlar
    sira = {"yikik": 0, None: 1, "saglam": 2}
    ekli = [{**b, "durum": durumlar.get(b["bina_id"], {}).get("durum")} for b in binalar]
    return sorted(ekli, key=lambda b: sira[b["durum"]])


# --- Tahmin deposu ve okuma ---------------------------------------------------------
def tahminleri_sakla(binalar: list[dict], verisiz_binalar: list[dict]) -> None:
    """Model çıktısını özel depoya koyar (bina düzeyi; daire düzeyi asla)."""
    TAHMIN_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    TAHMIN_DOSYASI.write_text(json.dumps({"binalar": binalar, "verisiz_binalar": verisiz_binalar},
                                         ensure_ascii=False), encoding="utf-8")


def kamera_sayimlarini_oku(kim: str, gerekce: str, simdi: datetime | None = None) -> dict[str, dict]:
    """Kilitli alandaki apartman kamera sayımlarını okur (CLAUDE.md 4.10, 5.1.7).

    Bu dosyayı okuyan tek yer burasıdır. Kilit kapalıysa dosyaya hiç dokunulmaz ve boş döner;
    açıksa okuma denetim kaydına düşer. Döner: {bina_id: son sayım}.
    """
    if not kim or not gerekce:
        raise ValueError("Okuma için 'kim' ve 'gerekce' zorunlu")
    if not acik_mi(simdi):
        return {}
    if not KAMERA_DOSYASI.exists():
        return {}
    _kayit_ekle("okuma", kim, gerekce, simdi=simdi)
    try:
        veri = json.loads(KAMERA_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {b["bina_id"]: b for b in veri.get("binalar", []) if "bina_id" in b}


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

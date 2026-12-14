"""Veri sözleşmeleri (CLAUDE.md Bölüm 4).

Kural: alan eklemek serbest (extra="allow"); mevcut alanı silmek ya da yeniden
adlandırmak yasak. Değişiklik gerekirse bu dosya, data/mock/ ve CLAUDE.md aynı
committe güncellenir.
"""
from __future__ import annotations

from typing import Literal

import config
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Taban(BaseModel):
    model_config = ConfigDict(extra="allow")


class Meta(_Taban):
    uretici: str
    zaman: str
    sentetik: bool | None = None


# 4.1 binalar.json (Rol 2)
class BinalarMeta(Meta):
    afet_ilani: bool = False


class Bina(_Taban):
    bina_id: str
    lat: float
    lon: float
    mahalle: str
    daire_sayisi: int = Field(ge=1)
    kisi_min: int = Field(ge=0)
    kisi_max: int = Field(ge=0)
    guven: float = Field(ge=0, le=1)
    hasar_olasiligi: float = Field(ge=0, le=1)
    # #26: tahminin dayandığı son sayaç okumasının yaşı (verinin yaşı, süre tahmini değil).
    # Eski dosyalarla uyum için isteğe bağlı.
    veri_yasi_dk: int | None = Field(default=None, ge=0)
    veri_durumu: Literal["guncel", "eski"] | None = None
    # #49: deprem anında kaç hanede biri vardı (bina düzeyinde aralık; hangi daire olduğu yok)
    aktif_hane_min: int | None = Field(default=None, ge=0)
    aktif_hane_max: int | None = Field(default=None, ge=0)
    # Apartman kapsamı (CLAUDE.md 4.1, 7.2.1): sayaç + kamera olasılıksal birleşimi. İsteğe bağlı.
    kamera_iceride: int | None = Field(default=None, ge=0)
    birlesik_min: int | None = Field(default=None, ge=0)
    birlesik_max: int | None = Field(default=None, ge=0)
    kaynak_uyumu: Literal["uyumlu", "tutarsiz", "kamera_yok"] | None = None
    kamera_guncelleme: str | None = None

    @model_validator(mode="after")
    def _aralik(self):
        if self.kisi_min > self.kisi_max:
            raise ValueError("kisi_min, kisi_max'tan büyük olamaz")
        if (self.birlesik_min is None) != (self.birlesik_max is None):
            raise ValueError("birlesik_min ve birlesik_max birlikte yazılır")
        if self.birlesik_min is not None and self.birlesik_min > self.birlesik_max:
            raise ValueError("birlesik_min, birlesik_max'tan büyük olamaz")
        # Gizlilik (5.1.8): küçük binada kamera sayısı ayrı yazılmaz
        if self.kamera_iceride is not None and self.daire_sayisi < config.KUCUK_BINA_DAIRE_ESIGI:
            raise ValueError("küçük binada (daire < KUCUK_BINA_DAIRE_ESIGI) kamera_iceride yazılmaz")
        if self.aktif_hane_min is not None and self.aktif_hane_max is not None:
            if not self.aktif_hane_min <= self.aktif_hane_max <= self.daire_sayisi:
                raise ValueError("aktif_hane_min <= aktif_hane_max <= daire_sayisi olmalı")
        # Gizlilik (5.1.3): daire/kişi düzeyinde alan yasak
        yasak = [k for k in (self.model_extra or {}) if "daire" in k]
        if yasak:
            raise ValueError(f"Daire düzeyinde alan yasak: {yasak}")
        return self


class VerisizBina(_Taban):
    """Sayaç verisi olmayan bina ("Veri yoksa gri" ilkesi, 5.2.6).

    Kişi tahmini yoktur; 0 da yazılmaz. Veri yok, insan olmadığı anlamına gelmez.
    """
    bina_id: str
    lat: float
    lon: float
    mahalle: str
    daire_sayisi: int = Field(ge=1)
    hasar_olasiligi: float = Field(ge=0, le=1)
    neden: str = "sayac_verisi_yok"  # ör. "sayac_verisi_yok", "sayac_arizali", "abonelik_yok"
    veri_durumu: Literal["yok"] = "yok"  # #26; veri_yasi_dk yazılmaz

    @model_validator(mode="after")
    def _tahmin_yok(self):
        yasak = [k for k in (self.model_extra or {}) if k.startswith("kisi") or "daire" in k]
        if yasak:
            raise ValueError(f"Verisiz binada kişi tahmini ya da daire alanı olmaz: {yasak}")
        return self


class BinalarDosyasi(_Taban):
    meta: BinalarMeta
    binalar: list[Bina]
    verisiz_binalar: list[VerisizBina] = []

    @model_validator(mode="after")
    def _afet_yoksa_bos(self):
        # Gizlilik (5.1.2): afet ilanı yoksa iki liste de boş
        if not self.meta.afet_ilani and (self.binalar or self.verisiz_binalar):
            raise ValueError("Afet ilanı yokken 'binalar' ve 'verisiz_binalar' boş olmalı")
        tahminli = {b.bina_id for b in self.binalar}
        cakisan = tahminli & {b.bina_id for b in self.verisiz_binalar}
        if cakisan:
            raise ValueError(f"Bir bina iki listede birden olamaz: {sorted(cakisan)}")
        return self


# 4.2 denetim_kaydi.json (Rol 2)
class DenetimKaydi(_Taban):
    zaman: str
    kim: str
    islem: str
    bina_id: str | None = None
    gerekce: str


class DenetimDosyasi(_Taban):
    meta: Meta
    kayitlar: list[DenetimKaydi]


# 4.3 mahalleler.json (Rol 3)
RiskKademesi = Literal["Kritik", "Yüksek", "Orta"]


class Mahalle(_Taban):
    mahalle: str
    zemin_duyarliligi: Literal["yuksek", "orta", "dusuk"]
    zemin_agirligi: float
    hasar_olasiligi: float = Field(ge=0, le=1)
    yasli_orani: float = Field(ge=0, le=1)
    ruzgar_sogugu_c: float
    risk_kademesi: RiskKademesi
    gaz_var: bool | None = None  # bağımlılık grafı (#27); yokluğu "var" sayılır

    @model_validator(mode="after")
    def _sure_yok(self):
        # Dürüstlük (5.2.1): dakika cinsinden süre alanı yok
        yasak = [k for k in (self.model_extra or {}) if "dakika" in k or k.endswith("_dk")]
        if yasak:
            raise ValueError(f"Süre alanı eklenemez: {yasak}")
        return self


class MahallelerDosyasi(_Taban):
    meta: Meta
    mahalleler: list[Mahalle]


# 4.4 merkezler.json (Rol 3)
class Merkez(_Taban):
    merkez_id: str
    ad: str
    tur: Literal["okul", "cami", "spor_salonu", "diger"]
    lat: float
    lon: float
    kapasite: int = Field(ge=0)
    # Bağımlılık grafı (#27): senaryo kesintileri. Eski dosyalarda yok; yokluğu "var/gerekmiyor" sayılır.
    elektrik_var: bool | None = None
    jenerator_gerekli: bool | None = None
    erisim_var: bool | None = None
    # Zemin duyarlılığı (#38): merkezin bulunduğu bölgenin zemini; bina dayanıklılığı DEĞİL (5.2.4).
    zemin_duyarliligi: Literal["yuksek", "orta", "dusuk"] | None = None
    bina_kontrolu_gerekli: bool | None = None


class MerkezlerDosyasi(_Taban):
    meta: Meta
    merkezler: list[Merkez]


# 4.5 merkez_doluluk.json (Rol 1)
class MerkezDoluluk(_Taban):
    merkez_id: str
    iceride: int = Field(ge=0)
    giren_toplam: int = Field(ge=0)
    cikan_toplam: int = Field(ge=0)
    guncelleme: str


class MerkezDolulukDosyasi(_Taban):
    meta: Meta
    merkezler: list[MerkezDoluluk]


# 4.6 atamalar.json (Rol 3)
class Atama(_Taban):
    mahalle: str
    risk_kademesi: RiskKademesi
    merkez_id: str
    kisi: int = Field(ge=0)
    mesafe_m: float = Field(ge=0)
    zemin_cezali_maliyet: float | None = Field(default=None, ge=0)  # #38: mesafe × (1 + zemin cezası)


class AtamalarDosyasi(_Taban):
    meta: Meta
    atamalar: list[Atama]
    uyarilar: list[str] = []


# 4.8 deprem.json (Rol 3, #48)
class DepremMeta(Meta):
    kaynak: Literal["kandilli", "mock", "elle"]

    @model_validator(mode="after")
    def _sentetik_isareti(self):
        # Dürüstlük (5.2.3): simüle ya da elle girilen olay gerçekmiş gibi gösterilmez
        if self.kaynak != "kandilli" and self.sentetik is not True:
            raise ValueError("kaynak 'mock' ya da 'elle' ise meta.sentetik true olmalı")
        return self


class DepremOlayi(_Taban):
    zaman: str
    buyukluk: float = Field(ge=0, le=10)
    derinlik_km: float = Field(ge=0)
    lat: float
    lon: float
    yer: str
    kaynak_kimligi: str | None = None


class DepremDosyasi(_Taban):
    meta: DepremMeta
    olay: DepremOlayi
    etkilenen_mahalleler: list[str]
    etki_yaricapi_km: float = Field(ge=0)
    afet_ilani_onerisi: bool


# 4.9 ihtiyac.json (Rol 4, modules/lojistik/ihtiyac.py)
class Ihtiyac(_Taban):
    su_litre_gun: float = Field(ge=0)
    gida_kcal_gun: float = Field(ge=0)
    battaniye_adet: int = Field(ge=0)
    soba_adet: int = Field(ge=0)
    jenerator_adet: int = Field(ge=0)
    gereken_kapali_alan_m2: float = Field(ge=0)


class MerkezIhtiyaci(_Taban):
    merkez_id: str
    kisi: int = Field(ge=0)
    sentetik: bool
    ihtiyac: Ihtiyac


class IhtiyacMeta(Meta):
    katsayilar_dogrulandi: bool


class IhtiyacDosyasi(_Taban):
    meta: IhtiyacMeta
    merkezler: list[MerkezIhtiyaci]
    toplam: dict[str, float] = {}

# 4.2.1 bina_durumu.json (#49): sahadan bildirilen bina durumu (sistem tahmin etmez), sadece ekleme
class BinaDurumu(_Taban):
    bina_id: str
    durum: Literal["yikik", "saglam"]
    kim: str
    zaman: str
    kaynak: str


class BinaDurumuDosyasi(_Taban):
    meta: Meta
    bildirimler: list[BinaDurumu]


class BinaKamera(_Taban):
    bina_id: str
    iceride: int = Field(ge=0)
    giren_toplam: int = Field(ge=0)
    cikan_toplam: int = Field(ge=0)
    son_sifirlama: str | None = None
    gecis_sifirlamadan_beri: int = Field(default=0, ge=0)
    hata: dict | None = None
    guncelleme: str


class BinaKameraDosyasi(_Taban):
    """4.10 — KİLİTLİ ALAN (data/raw/cache/bina_kamera.json). data/shared'a konmaz; sadece kilit okur."""
    meta: Meta
    binalar: list[BinaKamera]


SEMALAR: dict[str, type[BaseModel]] = {
    "binalar.json": BinalarDosyasi,
    "denetim_kaydi.json": DenetimDosyasi,
    "mahalleler.json": MahallelerDosyasi,
    "merkezler.json": MerkezlerDosyasi,
    "merkez_doluluk.json": MerkezDolulukDosyasi,
    "atamalar.json": AtamalarDosyasi,
    "deprem.json": DepremDosyasi,
    "ihtiyac.json": IhtiyacDosyasi,
    "bina_durumu.json": BinaDurumuDosyasi,
    "bina_kamera.json": BinaKameraDosyasi,   # kilitli alan; io.DOSYALAR'da yok (paylaşılmaz)
}


def dogrula(ad: str, veri: dict) -> BaseModel:
    """Dosya adına göre şemayı seçip doğrular; hata varsa pydantic.ValidationError."""
    return SEMALAR[ad].model_validate(veri)

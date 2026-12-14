# Rol 2 — Veri kararı (Sprint 0, 2026-12-14 ~13:00)

**Karar: Etiketli sentetik veri. `meta.sentetik = true`.**

## Denenen kaynaklar

| Kaynak | Durum | Neden kullanılmadı |
|---|---|---|
| IDEAL (Edinburgh DataShare, doi:10.7488/ds/2836) | Erişilebilir (HTTP 200) | `household_sensors.zip` 15.9 GB, `room_and_appliance_sensors.zip` 10.0 GB. Hackathon süresinde indirip işlemek gerçekçi değil. Ayrıca saatlik doluluk etiketi yok (sadece demografi/anket), sınıflandırıcıyı eğitmek için etiket gerekir. |
| ECO (ETH Zürich, vs.inf.ethz.ch) | Erişilemiyor (HTTP 500) | Sunucu hata veriyor. |

## Sentetik veri tasarımı (Sprint 1'de `veri.py`)

- Her ev için saatlik elektrik tüketimi, birkaç haftalık geçmiş, sabit seed.
- Bileşenler: taban yük (buzdolabı, modem), akşam aktif kullanım olayları (ışık, ocak, TV), uyku saati, bazı evlerde "tatilde, boş" günler.
- Etiket: her saat için `dolu: 0/1`.
- Çıktı `data/raw/` altına (repoya girmez).

## "Veri yoksa gri" (Rol 4 main'e ekledi, CLAUDE.md 4.1 / 5.2.6 / 7.2.8)

Sayaç verisi olmayan ya da tahmin üretilemeyen bina `binalar` yerine ayrı `verisiz_binalar` listesine yazılır:

```json
{"bina_id": "B901", "lat": 39.7495, "lon": 39.494, "mahalle": "Kızılay",
 "daire_sayisi": 12, "hasar_olasiligi": 0.35, "neden": "sayac_verisi_yok"}
```

- Kişi alanı **yok**: `kisi_*` yazılmaz, `0` da yazılmaz (şema `VerisizBina` reddeder).
- `neden`: `"sayac_verisi_yok"` / `"sayac_arizali"` / `"abonelik_yok"`.
- Bir bina iki listede birden olamaz (şema kontrol eder).
- Afet ilanı yoksa iki liste de boş.
- Sentetik üretici bina oluştururken binaların ~%10'unu bilerek verisiz bırakır, `neden` değerlerinin üçünü de kullanır; böylece demoda gri binalar görünür.
- Model tarafı: bir binanın tahmin üretilemeyen (verisi tamamen eksik) dairesi varsa o bina da `verisiz_binalar`'a düşer; kısmi tahmin yazılmaz.

Not: Sprint 0'ın ilk taslağındaki `veri_durumu` / `veri_yasi_dk` önerisi kullanılmıyor; ekip tasarımı yukarıdaki.

## Sonuçları

- `binalar.json` her zaman `meta.sentetik = true` yazılır; arayüz "Sentetik veri" etiketini gösterir (CLAUDE.md 5.2.3).
- Sunumda F1 "sentetik veri üzerinde" diye belirtilir.
- Zaman kalırsa: IDEAL'in küçük `metadata_and_surveys.zip` (0.4 MB) dosyasından hane büyüklüğü dağılımı alınıp sentetik üreticiye beslenebilir.

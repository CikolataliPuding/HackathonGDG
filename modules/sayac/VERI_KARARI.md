# Rol 2 — Veri kararı (Sprint 0, 2026-12-14 ~13:00)

**Karar: Etiketli sentetik veri. `meta.sentetik = true`.**

**Güncelleme (16:30): sentetik + LCL.** Eğitim ve doğruluk (F1) etiketli sentetik veride kalır; demodaki
binaların tüketimi gerçek Londra kış eğrilerinden (LCL) gelir. `binalar.json` → `meta.veri_kaynagi =
"lcl_tuketim+sentetik_etiket"`. LCL dosyaları yoksa sentetiğe düşülür. Ayrıntı: `modules/sayac/lcl.py`.

| Kriter (ağırlık) | Sentetik | LCL (Londra) | ECO (İsviçre) | IDEAL (İngiltere) |
|---|---|---|---|---|
| Gerçek doluluk etiketi (25) | 1 | 1 | 4 (tablet + PIR; uyku ayrı yok) | 1 |
| Gerçek tüketim eğrisi (15) | 1 | 5 | 5 (1 Hz) | 5 |
| Kış / gece senaryosu (10) | 4 | 5 (Ara–Şub) | 4 (Kas–Oca) | 4 |
| Bugün erişim (15) | 5 | 3 (aralık isteğiyle ~5 MB/parça) | 2 (proje sayfası 500, arşivde lisans onayı) | 2 (16 GB) |
| 18:00'e kadar entegrasyon (25) | 5 | 3 | 2 | 1 |
| Hane sayısı (10) | 3 (434, sentetik) | 5 (5.567) | 1 (5–6) | 4 (255) |
| **Puan / 100** | **62** | **64** | **61** | **47** |

LCL'de kurala dayalı yaklaşık etiketle F1 **hesaplanmaz**: model akşam aktivitesine baktığı için kuralı geri
bulur, sayı anlamsız olur. Gerçek veride doğrulama ECO'nun etiketleriyle yapıldı (`modules/sayac/eco.py`, 16:30): sentetikte eğitilen model,
5 İsviçre hanesinin 149 kış gecesinde AUC 0,889, makro F1 0,79 (sadece 03:00 tüketimi AUC 0,683).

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

## Gerçek etiketli sınama kaynakları (16:45)

| Kaynak | Durum | Sonuç (sentetikte eğitilen model) |
|---|---|---|
| ECO, ETH Zürih (5 ev, kış 2012-13) | Entegre: `modules/sayac/eco.py` | 149 gece, AUC 0,889, makro F1 0,79 |
| AAU, Aalborg (6 ev, bahar–yaz 2023-24) | Entegre: `modules/sayac/aau.py` | 53 gece, AUC 1,0, makro F1 0,83 (küçük örnek, tatil yoklukları) |
| DRED, TU Delft (1 ev, 2015) | Eklenmedi: sunucu bağlantıyı reddetti; tek ev | — |

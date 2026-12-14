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

## Ek alanlar: "veri yoksa gri" (Rol 4 ile anlaşıldı)

`binalar.json` içindeki her binaya iki alan eklenir (alan eklemek sözleşmeye uygun, şema `extra="allow"`):

| Alan | Değerler | Anlamı |
|---|---|---|
| `veri_durumu` | `"guncel"` / `"eski"` / `"yok"` | Bu binanın sayaç verisinin durumu |
| `veri_yasi_dk` | int ya da `null` | Son sayaç okuması `config.DEPREM_ZAMANI`'ndan kaç dakika önce. `"yok"` ise `null` |

- `"guncel"` / `"eski"` eşiği `config.py`'ye konur (Rol 4'ten istenecek), modüle gömülmez.
- `"yok"` olan binaya `kisi_min = kisi_max = 0` **yazılmaz**; "veri yok, insan olmadığı anlamına gelmez". Bunun yerine geniş bir varsayılan aralık (daire sayısı × ortalama hane × genel doluluk oranı) ve düşük `guven` yazılır.
- Arayüz griyi `veri_durumu == "yok"` alanına göre verir, kişi sayısına göre değil.
- Sentetik üretici bazı evlerde sayaç kesintisi ya da eski okuma üretir; böylece demoda gri binalar da görünür.

## Sonuçları

- `binalar.json` her zaman `meta.sentetik = true` yazılır; arayüz "Sentetik veri" etiketini gösterir (CLAUDE.md 5.2.3).
- Sunumda F1 "sentetik veri üzerinde" diye belirtilir.
- Zaman kalırsa: IDEAL'in küçük `metadata_and_surveys.zip` (0.4 MB) dosyasından hane büyüklüğü dağılımı alınıp sentetik üreticiye beslenebilir.

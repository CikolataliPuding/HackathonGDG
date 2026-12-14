# AYAZ — UI Tasarım Sistemi (UI_DESIGN_SYSTEM)

> Sahibi: Claude (ön yüz mimarı). Codex bu belgedeki belirteçleri **kullanır**, değiştirmez; değişiklik
> gerekiyorsa önerir. Kaynak dosya: `app/web/stil.css` (`:root` değişkenleri). Uygulama: `python -m app.web_sunucu`
> → http://127.0.0.1:8600 . Streamlit arayüzü (`app/streamlit_app.py`) ayrı çalışmaya devam eder.

## 1. Fikir

**"Kış gecesi operasyon odası."** Soğuk, karanlık, sakin bir zemin; üzerinde **tek sıcak renk** (turuncu-kehribar)
ve o renk her zaman **insan / ısı / sığınak** anlamına gelir. Kırmızı yalnızca risk kademesi ve "yıkık" bildirimidir.
Neon, gökkuşağı gradyanı, jenerik kart ızgarası yok. Derinlik gölgeyle, hareket kamerayla anlatılır.

## 2. Renk belirteçleri (`:root`)

| Değişken | Hex | Anlam |
|---|---|---|
| `--gece-950` | `#05101b` | Uygulama ve harita zemini |
| `--gece-900` | `#0b1d2e` | Panel |
| `--gece-800` | `#12304a` | Yükseltilmiş yüzey, ikincil düğme |
| `--gece-700` | `#1a3d5d` | Kaydırma çubuğu, ayırıcı |
| `--ayaz-300` | `#a9c7de` | İkincil metin |
| `--ayaz-100` | `#e8f1f8` | Birincil metin |
| `--sicak` | `#f2a541` | **İnsan / ısı / sığınak** (tek sıcak renk) |
| `--sicak-acik` | `#f7c987` | Sıcak rengin açığı (aralık bandı) |
| `--kritik` | `#e5484d` | Risk "Kritik", yıkık bildirimi |
| `--yuksek` | `#f76b15` | Risk "Yüksek" |
| `--orta` | `#ffc53d` | Risk "Orta" |
| `--veri-yok` | `#8b97a3` | Verisiz bina (gri) |
| `--mavi` | `#3e8ef7` | Merkezde yer var |
| `--senaryo` | `#9b8afb` | Senaryo varsayımı (kesikli) |

Harita için ek (yalnız `harita.js`): bina altlığı `#152f48 → #24507a` (yüksekliğe göre), yol `#2f5a80`,
ana yol `#3b6a94`, eski veri binası `#d98a2b`.

**Renk körlüğü:** hiçbir bilgi yalnız renkle verilmez (metin etiketi, desen ya da kesikli çizgi eşlik eder);
kırmızı-yeşil karşıtlığı kullanılmaz (merkez: mavi / turuncu).

## 3. Tipografi

- Arayüz: `--yaz` = Hanken Grotesk → Segoe UI Variable → system-ui (internetsiz: yerel yedekler).
- Veri, saat, kimlik, özet: `--mono` = IBM Plex Mono → Cascadia Mono → Consolas; sayılar `tabular-nums`.
- Ölçek (px): 10.5 (rozet/etiket) · 12 · 13 · 15 (gövde) · 17 (giriş) · 24 · 28–34 (kart başlığı, ağırlık 300) ·
  40–76 (kahraman, ağırlık 250, `clamp`).
- Üst başlık (`.ust-baslik`): mono, 11px, 600, `letter-spacing:.18em`, büyük harf.

## 4. Gölge ve derinlik

| Belirteç | Kullanım |
|---|---|
| `--golge-1` | Küçük iç kartlar, düğmeler |
| `--golge-2` | Şerit, ray, KPI, lejant |
| `--golge-3` | Bölüm kartları, dialog, toast |

Kartlarda `backdrop-filter: blur(16px)` + üst kenarda 1px iç parlama. Harita üstü okunabilirlik için sol tarafta
yatay vinyet (`.vinyet`).

## 5. Yerleşim (1920×1080, desktop-first)

```
┌ ray 64px ┬ üst şerit 52px (top:14, left:96, right:20, radius 14) ──────────────────────┐
│ 8 bölüm  │ akış sütunu: padding-left 112px, genişlik min(720px, 48vw); geniş kart 760px  │
│ noktası  │ her .bolum = 100vh, scroll-snap: proximity; kart sol tarafta                  │
│          │ harita: position fixed, tam ekran, akışın ARKASINDA (z-index 0)               │
│          │ lejant: sağ alt 250px · atıf: sağ alt                                          │
└──────────┴────────────────────────────────────────────────────────────────────────────────┘
```

Z katmanları: harita 0 · vinyet 1 · akış 10 · lejant/atıf 15 · şerit/ray 20 · toast 50 · dialog (top layer).

## 6. Bileşenler (sınıf adları sabittir)

| Bileşen | Sınıf | Not |
|---|---|---|
| Üst şerit | `.serit` | `body[data-mod="deprem"]` iken koyu kırmızı |
| Mod rozeti | `.mod` | DEPREM'de nabız animasyonu |
| Bölüm rayı | `.ray a[data-bolum]`, `.aktif` | aktif nokta sıcak renk + parlama |
| Bölüm | `section.bolum[data-kamera]` | görünür olunca `.gorunur` eklenir |
| Kart | `.kart`, `.kart.genis` | girişte 48px yukarı kayarak belirir |
| KPI | `.kpi` + `.rozet` | değerler sayaç animasyonuyla |
| Veri kökeni rozeti | `.rozet.gercek/.sentetik/.senaryo/.tahmin/.yol` | **her kartta zorunlu** |
| Tablo | `.tablo` | mono başlık, tabular sayılar |
| Kilit halkası | `.halka` (SVG, r=52, çevre 326.7) | kalan süre oranı |
| Bina satırı | `.bina` (+`.yikik/.verisiz/.eski`) | aralık bandı `.aralik .bant` |
| Merkez | `.merkez` (+`.dolu`), `.cubuk i` | metin etiketi + çubuk |
| Çubuk grafik | `.c-satir` (+`.biz`) | bizim model sıcak renkte |
| Denetim zaman çizgisi | `.zaman-cizgisi li` (+`.acildi/.kurcalama`) | |
| Dialog | `dialog.kart.dialog` | bina durumu bildirimi |
| Toast | `.toast.goster` | 3,2 sn |

## 7. Hareket

- Eğri `--egri: cubic-bezier(.2,.8,.2,1)`. Mikro: 150–250 ms. Kart girişi: 900 ms. Sayaç: 700 ms (ease-out cubic).
- Kamera geçişi (harita): `flyTo` 2600 ms, `curve 1.35` (Codex ayarlayabilir, süreyi 1800–3200 ms aralığında tutar).
- `prefers-reduced-motion: reduce` iken tüm animasyonlar kapanır (Codex de uymalı).
- Operasyon önceliği: efektler veriyi örtmez; kamera hareketi sırasında panel etkileşimi kilitlenmez.

## 8. Dil ve dürüstlük (değiştirilemez)

Tüm metinler Türkçe. Kişi her zaman **aralık**; süre tahmini yok; zemin katmanı "zemin duyarlılığı ağırlığı";
verisiz bina "Veri yok, insan olmadığı anlamına gelmez"; 3D yükseklikler ve deprem dalgası **temsili** ve lejantta
öyle yazar; termal/akustik/radar/erken uyarı/AGİS yalnız "Yol haritası" bölümünde, canlı veri olmadan.

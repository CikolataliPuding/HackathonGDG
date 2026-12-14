# AYAZ — Görsel Entegrasyon Sözleşmesi (VISUAL_INTEGRATION_CONTRACT)

> Claude (ön yüz mimarı, ekranlar, veri, sunucu) ile Codex (harita, 3D, sinematik animasyon, görsel efekt)
> arasındaki sınır. Bu sözleşmeye uyulursa iki taraf **aynı dosyaya dokunmadan** paralel çalışır.
> Tasarım belirteçleri: `docs/UI_DESIGN_SYSTEM.md`.

## 1. Çalıştırma

```bash
python -m app.web_sunucu          # http://127.0.0.1:8600  (sadece yerel, internetsiz)
python -m modules.sayac.run --afet   # ya da arayüzdeki "Afet ilan et" düğmesi
```

Test verisi: kilit kapalıyken `/api/binalar` boş döner (gizlilik). 3D bina katmanını görmek için afet ilan edin;
bitirince "Kilidi kapat".

## 2. Dosya sahipliği

| Dosya / klasör | Sahibi | Codex dokunabilir mi? |
|---|---|---|
| `app/web/harita.js` | **Codex** | Evet (tamamı) |
| `app/web/gorsel/` (yeni: shader, 3D model, Remotion çıktıları, harita yardımcıları) | **Codex** | Evet |
| `app/web/gorsel.css` (yeni, sadece harita/efekt stilleri) | **Codex** | Evet |
| `app/web/index.html` | Claude | Hayır. Yeni `<script>`/`<link>` gerekiyorsa Claude'a bildirin (ekleme yeri: `harita.js`'in hemen öncesi/sonrası) |
| `app/web/uygulama.js` | Claude | Hayır |
| `app/web/stil.css` | Claude | Hayır (`gorsel.css` ile genişletin) |
| `app/web_sunucu.py` (API) | Claude | Hayır (yeni veri gerekiyorsa isteyin) |
| `app/web/vendor/` | Ortak | Yeni kütüphane eklenebilir: **yerel kopya, lisans dosyasıyla, bütünlük doğrulanmış** (CDN yok) |
| `app/streamlit_app.py`, `modules/**`, `config.py`, `data/**`, `tests/**` | Ekip / Claude | Hayır |

Kural: kütüphaneler **internetsiz** çalışmalı (salonda ağ yok; CLAUDE.md #20). MapLibre 4.7.1 yerelde
(`app/web/vendor/`, BSD-3). GSAP/three.js/deck.gl eklenecekse aynı şekilde vendor'a.

## 3. Harita modülünün arayüzü (`window.AyazHarita`)

`uygulama.js` haritayı **yalnızca** bu fonksiyonlarla kullanır. İmzalar değişmez; Codex içini dilediği gibi yazar
(MapLibre, deck.gl katmanı, three.js özel katmanı, shader).

```js
window.AyazHarita = {
  baslat(kapId: string, { altlik: GeoJSON, binaSec: (binaId: string, lngLat?) => void }): Promise<void>,
  veriGuncelle({ ozet?: Ozet, binalar?: BinalarYaniti }): void,   // 5 sn'de bir çağrılır; kamera yerinde kalmalı
  bolumeGec(bolum: "giris"|"zemin"|"kilit"|"kim"|"isinma"|"kanit"|"denetim"|"yol"): void,
  binayaOdaklan(bina: { lon: number, lat: number }): void,
  popupGoster(lngLat, dugum: HTMLElement): void,                  // DOM düğümü (setDOMContent); innerHTML kullanılmaz
};
```

Davranış gereksinimleri:
- `veriGuncelle` haritayı **yeniden kurmaz** (titreme yok); sadece kaynak verisini değiştirir.
- Kullanıcı bir binaya tıklayınca `binaSec(bina_id, lngLat)` çağrılır (bildirim dialogu `uygulama.js`'te).
- `bolumeGec` kamera + katman görünürlüğünü yönetir. Bölüm değişimini **`uygulama.js` tetikler** (kaydırma
  gözlemcisi); Codex ScrollTrigger kullanacaksa ilerleme değerini haritanın içinde kullanabilir ama bölüm
  kararını yine `bolumeGec` çağrısından alır.
- Kilit kapalıyken (`binalar.acik === false`) bina düzeyinde hiçbir şey çizilmez.
- Güvenlik: sunucudan gelen metin DOM'a yalnız `textContent` / `setDOMContent` ile girer; `innerHTML` / `setHTML` kullanılmaz (SonarCloud S5696).

## 4. Veri şemaları (sunucu → ön yüz)

### `GET /api/ozet` — bina düzeyi **olmayan** her şey
```jsonc
{
  "senaryo": {"deprem_zamani": "2026-12-14T03:00:00", "sicaklik_c": -15, "ruzgar_kmh": 20,
              "kilit_suresi_dk": 120, "guven": 0.8, "doluluk_esigi": 0.9, "veri_eski_esik_dk": 60},   // SENARYO
  "kilit": {"acik": true, "bitis": "…", "kim": "…", "gerekce": "…", "kalan_sn": 7140},
  "kaynak": {"mahalleler.json": "shared|mock", …}, "sentetik": true,
  "mahalleler": [{"mahalle","lat","lon","zemin_duyarliligi","zemin_agirligi","hasar_olasiligi",
                  "yasli_orani","ruzgar_sogugu_c","risk_kademesi":"Kritik|Yüksek|Orta","gaz_var"}],
  "merkezler": [{"merkez_id","ad","tur":"okul|cami|spor_salonu|diger","lat","lon","kapasite",
                 "elektrik_var","jenerator_gerekli","erisim_var","zemin_duyarliligi","bina_kontrolu_gerekli"}],
  "doluluk":   [{"merkez_id","iceride","giren_toplam","cikan_toplam","guncelleme"}],   // GERÇEK kamera sayımı
  "atamalar":  [{"mahalle","risk_kademesi","merkez_id","kisi","mesafe_m"}], "uyarilar": ["…"],
  "denetim": [ …son 40 kayıt… ], "denetim_dogrulama": {"zincir","capa","kayit_sayisi","kurcalama"},
  "dogrulama": {"sentetik": {…meta.dogrulama…}, "veri_kaynagi", "eco": {…}, "aau": {…}, "dayaniklilik": [ … ]}
}
```

### `GET /api/binalar?oturum=<8–64 [A-Za-z0-9-]>` — **yalnız kilit açıkken**
```jsonc
{"acik": true, "meta": {…},
 "binalar": [{"bina_id","lat","lon","mahalle","daire_sayisi","kisi_min","kisi_max","guven",
              "hasar_olasiligi","veri_yasi_dk","veri_durumu":"guncel|eski",
              "aktif_hane_min","aktif_hane_max","durum":"yikik|saglam|null"}],    // TAHMİN (aralık)
 "verisiz_binalar": [{"bina_id","lat","lon","mahalle","daire_sayisi","hasar_olasiligi","neden","durum"}]}
// kilit kapalı: {"acik": false, "binalar": [], "verisiz_binalar": [], "neden": "Kilit kapalı · afet ilanı yok"}
```
Liste **öncelik sırasıyla** gelir (yıkık → bildirimsiz → sağlam). Her oturum + kilit açılışı için bir kez denetim
kaydına "okuma" düşer; Codex bu uca ayrıca istek atmamalı (veri `veriGuncelle` ile gelir).

### `GET /api/harita` — OSM altlığı (GeoJSON, `[boylam, enlem]`)
`features[].properties.tur`: `"bina"` (Polygon, `bina_turu`) · `"yol"` (LineString, `ana: bool`) ·
`"mahalle"` (Point, `ad`). Atıf **daima görünür**: "© OpenStreetMap katkıcıları (ODbL)".

### Yazan uçlar (yalnız `uygulama.js` kullanır)
`POST /api/afet {kim, gerekce}` · `POST /api/kapat {kim, gerekce}` · `POST /api/bina_durumu {bina_id, durum, kim, gerekce}`.

## 5. Bölüm başına görsel beklenti (Codex)

| Bölüm | Kamera (mevcut) | Katmanlar | Codex için fırsat |
|---|---|---|---|
| `giris` | zoom 13.5, pitch 60, yavaş yörünge | risk halkaları, **temsili** deprem dalgası | gece atmosferi, sis/ışık, dalga shader'ı (etiketli "temsili") |
| `zemin` | 14.3 / 48° | risk dolgusu, gaz kesintisi (kesikli mor) | zemin duyarlılığı deseni (yüksek/orta), kesinti animasyonu |
| `kilit` | 15.1 / 64° | (kilit açılınca) bina katmanı | kilit açılış anında binaların yükselmesi (800 ms) |
| `kim` | 16.1 / 66°, ilk binaya odak | 3D bina: yükseklik ∝ `kisi_max`; gri verisiz; turuncu eski; kırmızı yıkık | aralık belirsizliğini gösteren yarı saydam "aralık kabuğu" (min dolu, max saydam) |
| `isinma` | 14.6 / 52° | merkez sütunları (yükseklik ∝ doluluk), atama yayları | yay boyunca akan parçacıklar (tahliye yönü), doluluk halkası |
| `kanit` | 13.9 / 36° | binalar + merkezler | sakin; dikkat paneldeki grafiklerde |
| `denetim` | 15.2 / 72° | binalar | okuma anlarında ilgili bölgede ince vurgu (isteğe bağlı) |
| `yol` | 13.2 / 20° | yok | soluk, statik |

Remotion: sunum/tanıtım videosu (ör. 20 sn açılış: Erzincan gecesi → kilit → kim nerede) **ayrı çıktı** olarak
`app/web/gorsel/video/`; canlı operasyon ekranına gömülmez.

## 6. Bilimsel güvenilirlik (görsellerde zorunlu)

1. 3D bina yükseklikleri **temsili** (kat verisi yok) — lejantta yazmalı.
2. Deprem dalgası **temsili**; hız, şiddet, varış süresi gösterilmez.
3. Kişi daima **aralık**; tek sayı veren görsel (ör. tam sayıda insan figürü) yok.
4. Bina düzeyindeki görseller yalnız kilit açıkken; daire/kişi düzeyinde görsel yok.
5. Termal / akustik / radar / erken uyarı / AGİS için canlı görünümlü efekt **yok** (yalnız "Yol haritası").
6. Senaryo verisi (kesintiler, hava, deprem anı) kesikli/mor ve "senaryo" etiketiyle ayrılır.

## 7. Teslim ve kontrol

- Codex değişikliklerini kendi dalında yapar (ör. `codex-gorsel`); PR açıklamasında bu sözleşmenin hangi
  maddesine dokunduğunu yazar.
- Kabul: (a) `python -m app.web_sunucu` ile açılır, konsolda hata yok; (b) dış ağa istek yok;
  (c) 1920×1080'de 30+ fps kaydırma; (d) `prefers-reduced-motion` desteklenir; (e) §6 kuralları.
- Arayüz kırılırsa öncelik: Streamlit (`streamlit run app/streamlit_app.py`) demo için yedek olarak çalışır.

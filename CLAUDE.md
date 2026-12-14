# CLAUDE.md — AYAZ

Bu dosya, bu repoda çalışan Claude Code (ve ekip) için proje rehberidir. Kod yazmadan önce bu dosyayı oku. Buradaki **veri sözleşmeleri** ve **değişmez kurallar** ekipteki dört kişinin paralel çalışabilmesinin temelidir; tek taraflı değiştirme.

---

## 1. Proje özeti

**AYAZ: Kış Depremi İçin Hayatta Kalma Planlama Sistemi**
GDG Erzincan Akıllı Şehir Hackathonu, Aralık 2026. Toplam süre ~10 saat, 4 kişilik ekip, donanım yok, demo yazılımla yapılacak.

Kışın gece olan bir depremden sonra **yıkılan binada kaç kişi olabileceğini** en makul şekilde söyleyen ve insanların soğuktan ölmesini önlemeye yardım eden bir karar destek sistemi.

**Kapsam (14 Aralık, mentor geri bildirimiyle daraltıldı):** Odak **apartman binası**. Bir binada deprem anında kaç kişi olduğu iki kaynaktan tahmin edilir ve birleştirilir:

1. **Deprem:** Kandilli'den (ya da simülasyondan) olay gelir; etkilenen bölge belirlenir. Eşiği geçen ve bölgeyi etkileyen **gerçek** Kandilli olayında afet ilanı **otomatik** verilir ve kilit açılır (5.1.9); görevli bunu kapatabilir ya da Kandilli'ye ulaşılamazsa elle verebilir.
2. **Akıllı sayaç:** Depremden önceki saatlerin tüketiminden bina başına kişi ve aktif hane aralığı.
3. **Apartman girişi kamerası:** Görüntüyü cihazda anonimleştirip binaya giren ve çıkan kişileri sayar. Sayı düzenli olarak merkeze gönderilir ama **kilitli alanda** durur; sadece afet ilanında açılır.
4. **Birleşik tahmin:** Sayaç dağılımı ile kamera sayısı **olasılıksal olarak** birleştirilir; iki kaynak uyuşmazsa uyarı verilir.
5. **Yıkık / sağlam bildirimi:** Sahadan gelen bildirimle yıkık bina listenin en üstüne çıkar; o binadaki birleşik kişi ve aktif hane aralığı arama ekibine gösterilir.
6. **Bağlam (kodda kalır, demonun ana hikâyesi değil):** mahalle soğuk riski, ısınma merkezlerine yönlendirme, merkez ihtiyaç hesabı, bağımlılık grafı.

**Isınma merkezi kamerası kaldırıldı:** kamera artık sadece apartman girişinde. Merkezdeki kişi sayısı sahte veriden ya da merkez görevlisinin elle girişinden gelir.

**Demo:** Donanım yok. "Deprem simüle et" denince sayaç ve kamera simülatörleri rastgele (tohumlu) veri üretir, bütün akış çalışır ve sonuç web arayüzünde görünür (Bölüm 7.5). Simülasyonun nasıl yapıldığı sunumda açıkça anlatılır.

Ayrıntılı proje dokümanı: `docs/AYAZ-proje-dokumani-v2.pdf`

---

## 2. Roller ve sahiplik

Her rol kendi klasöründe çalışır. Başkasının klasöründe değişiklik gerekiyorsa önce o kişiye haber ver.

| Rol | Sorumluluk | Sahip olduğu klasör | Ürettiği dosya |
|---|---|---|---|
| Rol 1 | Apartman girişi kamerası: KVKK uyumlu giriş/çıkış sayımı; kamera simülatörü | `modules/kamera/` | `data/raw/cache/bina_kamera.json` (kilitli alan, paylaşılmaz) |
| Rol 2 | Akıllı sayaç: doluluk tahmini, kamera ile olasılıksal birleştirme, acil durum kilidi, denetim kaydı | `modules/sayac/` | `data/shared/binalar.json`, `data/shared/denetim_kaydi.json`, `data/shared/bina_durumu.json` |
| Rol 3 | Zemin katmanı, ısınma merkezleri, risk, atama, deprem verisi | `modules/toplanma/` | `data/shared/mahalleler.json`, `data/shared/merkezler.json`, `data/shared/atamalar.json`, `data/shared/deprem.json` |
| Rol 4 | Entegrasyon, ortak kod, sayaç simülatörü ve "Deprem simüle et" akışı, ihtiyaç hesabı, sunum; diğerlerine destek | `modules/ortak/`, `modules/simulasyon/`, `modules/lojistik/`, `data/mock/` | `data/shared/ihtiyac.json`, `data/raw/sim/` |

**Ek işler** (sadece 18:00 kontrol noktası geçildiyse): AGİS rotası ve sıvılaşmaya göre yol cezası. Bitiren alır; varsayılan olarak Rol 1 ve Rol 3.

---

## 3. Repo yapısı

```
ayaz/
├── CLAUDE.md
├── README.md
├── requirements.txt
├── .gitignore
├── config.py                  # Senaryo sabitleri (Bölüm 6)
├── modules/
│   ├── ortak/                 # Rol 4: şemalar, JSON okuma/yazma yardımcıları
│   │   ├── schemas.py
│   │   ├── io.py
│   │   ├── harita_verisi.py   # OSM'den harita altlığı (yol, bina, mahalle adı)
│   │   └── harita.py          # Harita altlığı verisini okur (sayaç simülatörü kullanır)
│   ├── kamera/                # Rol 1
│   │   └── run.py
│   ├── sayac/                 # Rol 2
│   │   ├── veri.py            # Veri seti yükleme veya sentetik üretim
│   │   ├── model.py           # Taban yük, aktif kullanım, doluluk olasılığı
│   │   ├── kilit.py           # Acil durum kilidi ve denetim kaydı
│   │   └── run.py
│   ├── toplanma/              # Rol 3
│   │   ├── zemin.py           # Mahalle zemin ağırlıkları, hasar olasılığı
│   │   ├── merkezler.py       # OSM'den merkezler ve kapasite
│   │   ├── risk.py            # Risk kademesi
│   │   ├── atama.py           # Mahalle -> merkez atama
│   │   ├── kandilli.py        # Kandilli deprem verisi, etki alanı, afet ilanı önerisi (#48)
│   │   └── run.py
│   ├── simulasyon/            # Rol 4: "Deprem simüle et" akışı ve sayaç simülatörü (7.5)
│   └── lojistik/              # Rol 4: ihtiyaç hesabı; ek iş: AGİS rotası
├── data/
│   ├── mock/                  # Sahte örnek JSON'lar (repoya girer)
│   ├── shared/                # Modüllerin gerçek çıktıları (repoya girmez)
│   └── raw/                   # İndirilen veri setleri (repoya ASLA girmez)
├── scripts/
│   └── gizlilik_kontrol.py    # CI: görüntü/video, data/raw, diske kare yazma, sentetik etiketi
├── taslak/                    # Arayüz (#69): 3B tek sayfa, yerel sunucu (canlı Kandilli), OSM verisi üretici
├── docs/
└── tests/
```

`.gitignore` en az şunları içermeli: `data/raw/`, `data/shared/`, `*.mp4`, `*.avi`, `*.jpg`, `*.png` (sadece `docs/` hariç), `__pycache__/`, `.venv/`, `.env`.

---

## 4. Veri sözleşmeleri (en önemli bölüm)

Modüller birbirini **sadece** `data/shared/` altındaki JSON dosyaları üzerinden görür. Doğrudan birbirinin fonksiyonunu çağırmaz. Böylece herkes diğerlerini beklemeden `data/mock/` altındaki sahte dosyalarla çalışabilir.

**Kurallar:**
- Bir alanı eklemek serbesttir; **mevcut bir alanı silmek ya da yeniden adlandırmak yasak.** Gerekirse önce ekiple konuş, sonra `modules/ortak/schemas.py`, `data/mock/` ve bu bölümü aynı committe güncelle.
- Her dosya en üstte bir `meta` nesnesi taşır: `{"uretici": "rol2", "zaman": "2026-12-14T03:05:00", "sentetik": true}`.
- Dosyalar UTF-8. Koordinatlar WGS84 ondalık derece. Zamanlar ISO 8601, Türkiye saati.
- Dosyaları atomik yaz: önce geçici dosyaya yaz, sonra yeniden adlandır. Böylece arayüz yarım dosya okumaz. `modules/ortak/io.py` içindeki `yaz_json()` bunu yapar.

### 4.1 `binalar.json` (Rol 2 yazar)

Afet ilanı **yoksa** `binalar` ve `verisiz_binalar` listeleri boş olmalıdır (Bölüm 5).

```json
{
  "meta": {"uretici": "rol2", "zaman": "...", "sentetik": true, "afet_ilani": true,
           "kilit_bitis": "2026-12-14T05:05:12",
           "dogrulama": {"f1": 0.954, "f1_makro": 0.867, "aralik_kapsama": 0.917}},
  "binalar": [
    {
      "bina_id": "B001",
      "lat": 39.7500,
      "lon": 39.4900,
      "mahalle": "Kızılay",
      "daire_sayisi": 12,
      "kisi_min": 18,
      "kisi_max": 32,
      "guven": 0.80,
      "hasar_olasiligi": 0.35,
      "veri_yasi_dk": 40,
      "veri_durumu": "guncel"
    }
  ],
  "verisiz_binalar": [
    {
      "bina_id": "B901",
      "lat": 39.7495,
      "lon": 39.4940,
      "mahalle": "Kızılay",
      "daire_sayisi": 12,
      "hasar_olasiligi": 0.35,
      "neden": "sayac_verisi_yok",
      "veri_durumu": "yok"
    }
  ]
}
```

- `kisi_min` / `kisi_max`: güven aralığı. Tek bir kesin sayı **yazma**.
- `verisiz_binalar`: sayaç verisi olmayan binalar ("Veri yoksa gri", Bölüm 5.2.6). Kişi tahmini alanı **yoktur**; `0` da yazılmaz. `neden`: `"sayac_verisi_yok" | "sayac_arizali" | "abonelik_yok"` (gerekirse yenisi eklenebilir). Bir bina iki listede birden bulunmaz. Alan eskiden yoktu; okuyan kod yokluğunu boş liste saymalı.
- `hasar_olasiligi`: Rol 3'ün `mahalleler.json` dosyasındaki zemin ağırlığından gelir. Rol 2 bunu okuyup binaya kopyalar.
- `veri_yasi_dk` / `veri_durumu` (#26): tahminin dayandığı son sayaç okumasının deprem anından kaç dakika önce geldiği ve `"guncel" | "eski"` (eşik `config.VERI_ESKI_ESIK_DK`). Bu **verinin yaşıdır, hayatta kalma süresi değildir**; arayüzde "x dk önceki veri" diye gösterilir. Model deprem gecesini sadece o ana kadar gelmiş veriyle tahmin eder. `verisiz_binalar`'da `veri_durumu: "yok"`, `veri_yasi_dk` yazılmaz. İki alan da eski dosyalarla uyum için isteğe bağlıdır.
- `meta.kilit_bitis`: acil durum kilidinin kendiliğinden kapanacağı saat (Bölüm 5.1.5). Bu saat geçtiyse okuyan taraf binaları **göstermez**; arayüz ayrıca `modules.sayac.kilit.acik_mi()` ile kilidin güncel durumuna bakar.
- `meta.dogrulama`: modelin sentetik veri üzerindeki doğrulama sonuçları (sunumdaki tek sayı `f1_makro`).
- `aktif_hane_min` / `aktif_hane_max` (#49): deprem anında binanın kaç hanesinde biri olduğu, kişi aralığıyla aynı simülasyondan (%80). Bina düzeyinde sayı; **hangi dairenin dolu olduğu yoktur ve dışarı çıkmaz.** `aktif_hane_max <= daire_sayisi`.
- **Kamera ile birleştirme (apartman kapsamı):** kamerası olan binalarda isteğe bağlı alanlar (Bölüm 7.2.1):
  - `kamera_iceride` (int): kilitli alandaki son kamera sayımı. **4 daireden küçük binalarda yazılmaz** (`config.KUCUK_BINA_DAIRE_ESIGI`); orada sadece birleşik aralık görünür.
  - `birlesik_min` / `birlesik_max` (int): sayaç dağılımı ile kamera sayımının olasılıksal birleşimi, %80 aralık. `birlesik_min <= birlesik_max`.
  - `kaynak_uyumu`: `"uyumlu" | "tutarsiz" | "kamera_yok"`. `"tutarsiz"` ise birleşik aralık iki kaynağın aralıklarının **birleşimi** olur ve arayüz "kamera ve sayaç uyuşmuyor, kontrol edin" der.
  - `kamera_guncelleme`: kamera sayımının zamanı (verinin yaşı gibi gösterilir).
  - Arama sırası ve ekran, `birlesik_*` varsa onu, yoksa `kisi_*`'yi kullanır. Hiçbir bina sadece kameraya dayanarak aramadan çıkarılmaz.
- `meta.veri_kaynagi`: bina tahminlerinin tüketim kaynağı: `"lcl_tuketim+sentetik_etiket"` (gerçek Londra eğrileri, model sentetik etiketle eğitildi) ya da `"sentetik"`. Etiketler sentetik olduğu için iki durumda da `meta.sentetik = true` kalır.
- **Daire düzeyinde alan yasaktır** (Bölüm 5).

### 4.2 `denetim_kaydi.json` (Rol 2 yazar)

```json
{
  "meta": {"uretici": "rol2", "zaman": "..."},
  "kayitlar": [
    {"zaman": "2026-12-14T03:05:12", "kim": "AFAD-Koordinasyon", "islem": "kilit_acildi", "bina_id": null,
     "gerekce": "Afet ilanı", "bitis": "2026-12-14T05:05:12", "ozet": "3f1c…"},
    {"zaman": "2026-12-14T03:06:40", "kim": "AFAD-Koordinasyon", "islem": "okuma", "bina_id": "B001",
     "gerekce": "Arama kurtarma önceliklendirme", "ozet": "a92e…"}
  ]
}
```

- Kayıtlara sadece ekleme yapılır; kayıt silinmez ya da değiştirilmez. Kayıtları `modules/sayac/kilit.py` yazar; başka modül bu dosyaya doğrudan yazmaz.
- `islem`: `"kilit_acildi" | "okuma" | "okuma_reddedildi" | "kilit_kapatildi"` (elle) `| "kilit_kapandi"` (süre doldu, `kim: "sistem"`) `| "bina_durumu_bildirildi"` (#49) `| "kurcalama_tespit"` (#30).
- `bitis`: sadece `kilit_acildi` kaydında, kilidin kapanacağı saat.
- `ozet`: sha256 zinciri, `sha256(önceki_ozet + kayıt)`. Özensiz silme ya da değiştirmeyi `kilit.kaydi_dogrula()` yakalar; zinciri baştan hesaplayan birine karşı tam koruma için son özetin ayrıca saklanması gerekir. Sunumda bundan fazlası iddia edilmez (Bölüm 5.2).
- Bina verisini ekranda gösteren her arayüz `kilit.binalari_oku()` ile oturum ve kilit açılışı başına bir okuma kaydı düşer (Bölüm 5.1.4). Şu anki arayüz (#69) veriyi tarayıcıda simüle ettiği için kilidi de tarayıcıda simüle eder; gerçek veriye bağlandığında bu kapıdan geçmek zorundadır. Bu, Bölüm 4'teki "modüller birbirinin fonksiyonunu çağırmaz" kuralının bilinçli istisnasıdır: kilit, okumaların geçtiği tek kapıdır.

### 4.2.1 `bina_durumu.json` (Rol 2 yazar, #49)

Sahadan bildirilen bina durumu. **Sistem bina hasarını tahmin etmez** (5.2.4); bu bilgi ekipten gelir.

```json
{
  "meta": {"uretici": "rol2", "zaman": "...", "sentetik": true},
  "bildirimler": [
    {"bina_id": "B012", "durum": "yikik", "kim": "AKUT ekip 3", "zaman": "2026-12-14T03:40:00", "kaynak": "arayuz"}
  ]
}
```

- `durum`: `"yikik" | "saglam"`. Sadece ekleme; bir binanın **son** bildirimi geçerlidir.
- Yazan tek kapı `modules/sayac/kilit.bina_durumu_bildir()`; her bildirim denetim kaydına `islem: "bina_durumu_bildirildi"` olarak da düşer.
- Kilit kapalıyken de bildirim yapılabilir; kişi ve hane aralıkları ise yalnızca kilit açıkken gösterilir.
- Listelerde yıkık bildirilen binalar en üstte, sağlam bildirilenler en altta (`kilit.oncelik_sirala()`).

### 4.3 `mahalleler.json` (Rol 3 yazar)

```json
{
  "meta": {"uretici": "rol3", "zaman": "...", "sentetik": false},
  "mahalleler": [
    {
      "mahalle": "Kızılay",
      "zemin_duyarliligi": "yuksek",
      "zemin_agirligi": 1.0,
      "hasar_olasiligi": 0.35,
      "yasli_orani": 0.14,
      "ruzgar_sogugu_c": -22,
      "risk_kademesi": "Kritik"
    }
  ]
}
```

- `zemin_duyarliligi`: `"yuksek" | "orta" | "dusuk"`.
- `risk_kademesi`: `"Kritik" | "Yüksek" | "Orta"`. **Dakika cinsinden süre alanı yoktur ve eklenmeyecek.**

### 4.4 `merkezler.json` (Rol 3 yazar)

```json
{
  "meta": {"uretici": "rol3", "zaman": "..."},
  "merkezler": [
    {"merkez_id": "M01", "ad": "Örnek İlkokulu", "tur": "okul", "lat": 39.75, "lon": 39.49, "kapasite": 300}
  ]
}
```

`tur`: `"okul" | "cami" | "spor_salonu" | "diger"`.

Bağımlılık grafı alanları (#27, Rol 3 `bagimlilik.py` yazar; eski dosyalarda yok, okuyan kod yokluğunu `true`/`false` varsayılanıyla okur):

| Alan | Tür | Anlamı |
|---|---|---|
| `elektrik_var` | bool | Senaryoda merkezin bulunduğu mahallenin elektriği var mı |
| `jenerator_gerekli` | bool | Elektrik yok ve merkezin ısıtması elektriğe bağımlı (`config.ELEKTRIGE_BAGIMLI_ISITMA`) |
| `erisim_var` | bool | Merkeze giden yol açık mı; `false` ise atama oraya kimseyi göndermez |
| `zemin_duyarliligi` | `"yuksek" \| "orta" \| "dusuk"` | Merkezin bulunduğu bölgenin zemin duyarlılığı (#38; mahalleyi bağımlılık grafı bulur, bulunamazsa `"orta"`) |
| `bina_kontrolu_gerekli` | bool | Zemin duyarlılığı yüksek bölgede; kullanmadan önce bina kontrolü gerekli |

`mahalleler.json` ayrıca `gaz_var` (bool) taşır; `false` ise risk puanına `config.GAZ_KESIK_RISK_EK` eklenir. Kesintiler gerçek veri değil, `config.py`'deki senaryo varsayımıdır (`GAZ_KESIK_MAHALLELER`, `ELEKTRIK_KESIK_MAHALLELER`, `ERISIMI_KAPALI_MERKEZLER`); çıktıda `meta.senaryo_kesintileri` ile işaretlenir ve sunumda "senaryo" diye anılır.

### 4.5 `merkez_doluluk.json` (Rol 1 yazar)

```json
{
  "meta": {"uretici": "rol1", "zaman": "...", "kaynak": "webcam"},
  "merkezler": [
    {"merkez_id": "M01", "iceride": 212, "giren_toplam": 240, "cikan_toplam": 28, "guncelleme": "2026-12-14T03:40:02"}
  ]
}
```

Kapasite bilgisi bu dosyada yok, `merkezler.json`'dan alınır.

**Apartman kapsamında:** kamera artık ısınma merkezinde değil. Bu dosya sahte veriden (`data/mock/`) ya da merkez görevlisinin elle girişinden gelir; ihtiyaç hesabı (4.9) değişmeden çalışır. Elle girişte `meta.kaynak = "elle"`.

### 4.6 `atamalar.json` (Rol 3 yazar)

```json
{
  "meta": {"uretici": "rol3", "zaman": "..."},
  "atamalar": [
    {"mahalle": "Kızılay", "risk_kademesi": "Kritik", "merkez_id": "M01", "kisi": 120, "mesafe_m": 850}
  ],
  "uyarilar": ["M02 kapasitesinin %90'ına ulaştı, yeni gelenler M03'e yönlendiriliyor"]
}
```

- `mesafe_m`: kuş uçuşu gerçek mesafe. `zemin_cezali_maliyet` (#38, isteğe bağlı): atamanın sıraladığı maliyet, `mesafe_m × (1 + config.ZEMIN_CEZASI[merkezin zemin duyarlılığı])`. Zemin duyarlılığı yüksek bölgedeki merkez elenmez, son tercih olur ve `uyarilar`'a "M02: zemin duyarlılığı yüksek bölgede, kullanmadan önce bina kontrolü gerekli" düşer. Bu bir bina dayanıklılığı iddiası değildir (5.2.4): arayüzde ve sunumda "depreme dayanıklı bölge" değil, "zemin duyarlılığı düşük bölge" denir.

### 4.7 `harita.geojson` (Rol 4, statik harita altlığı)

Modül çıktısı değil, demo bölgesinin sabit altlığı. `python -m modules.ortak.harita_verisi` OSM'den (Overpass) çeker ve `data/raw/cache/harita.geojson`'a yazar; `--mock` ile repodaki yedek `data/mock/harita.geojson` da güncellenir. Arayüz önce önbelleği, yoksa yedeği okur; sokak haritasını internetten çekmez.

```json
{
  "type": "FeatureCollection",
  "meta": {"uretici": "rol4", "zaman": "...", "kaynak": "OpenStreetMap (Overpass)",
           "atif": "© OpenStreetMap katkıcıları (ODbL)", "sinir": [39.738, 39.476, 39.762, 39.508]},
  "features": [
    {"type": "Feature", "properties": {"tur": "mahalle", "ad": "Kızılay"}, "geometry": {"type": "Point", "coordinates": [39.4855, 39.7448]}},
    {"type": "Feature", "properties": {"tur": "bina", "bina_turu": "yes"}, "geometry": {"type": "Polygon", "coordinates": [[...]]}},
    {"type": "Feature", "properties": {"tur": "yol", "ana": true}, "geometry": {"type": "LineString", "coordinates": [...]}}
  ]
}
```

- Bölge `config.HARITA_SINIRI`'dan gelir. GeoJSON koordinat sırası `[boylam, enlem]`'dir (diğer dosyalardaki `lat`/`lon` alanlarının tersi).
- Atıf (`meta.atif`) haritada görünmek zorundadır (ODbL lisansı).
- `data/mock/` altındaki mahalle, bina ve merkez konumları bu altlıktaki gerçek konumlara oturtulmuştur; adlar ve sayılar uydurmadır.

### 4.8 `deprem.json` (Rol 3 yazar, #48)

Akışın başlangıcı: Kandilli'den (KRDAE) gelen olay, etkilenen bölge ve **afet ilanı önerisi**. `python -m modules.toplanma.kandilli` yazar; `--cevrimdisi` ile `data/mock/deprem.json`'daki simüle olayı, `--elle --buyukluk 6.8 --lat .. --lon ..` ile elle girileni kullanır. Kandilli'ye ulaşılamazsa kendiliğinden mock'a düşer.

```json
{
  "meta": {"uretici": "rol3", "zaman": "...", "kaynak": "kandilli | mock | elle", "sentetik": false},
  "olay": {"zaman": "2026-12-14T03:00:00", "buyukluk": 6.8, "buyukluk_turu": "Mw", "derinlik_km": 10.0,
           "lat": 39.748, "lon": 39.496, "yer": "ERZINCAN MERKEZ (SİMÜLE)", "kaynak_kimligi": "..."},
  "etkilenen_mahalleler": ["Kızılay", "Atatürk"],
  "etki_yaricapi_km": 29.6,
  "demo_bolgesinde": true,
  "afet_ilani_onerisi": true,
  "aciklama": "M6.8 demo bölgesini etkiliyor: otomatik afet ilanı koşulu sağlanıyor"
}
```

- **Kandilli erken uyarı değildir:** olay tespit edilip çözüldükten sonra (dakikalar içinde) yayınlanır. AYAZ için müdahale tetikleyicisidir; sunumda "erken uyarı" denmez.
- `afet_ilani_onerisi`: büyüklük `config.DEPREM_ALARM_ESIGI` ve üstü **ve** demo bölgesinin merkezi etki yarıçapında. Alan adı geriye uyum için aynı kaldı; anlamı artık **otomatik afet ilanı koşulu** (14 Aralık ekip kararı, #69):
  - `kaynak = "kandilli"` ve `afet_ilani_onerisi = true` ise kilit kendiliğinden açılır; denetim kaydına `islem: "kilit_acildi"`, `kim: "sistem (Kandilli)"`, gerekçede olayın kimliği ve büyüklüğüyle düşer. Kilit `KILIT_SURESI_DK` sonra kapanır (5.1.5).
  - `kaynak = "mock"` ya da `"elle"` olayı otomatik ilan **vermez**; Kandilli'ye ulaşılamazsa mock olaya düşülse bile kilit açılmaz. Bu durumda ilanı görevli elle verir (onay penceresiyle). Sahte bir deprem kimsenin verisini açmamalı.
  - Görevli otomatik açılan kilidi her an `kilit_kapatildi` ile kapatabilir.
  - Demo: "Deprem simüle et" simüle bir olay kullanır; orada ilan görevli onayıyla verilir ve ekranda "Simülasyon" etiketi görünür.
  - Şu an otomatik açılışı #69'daki arayüz tarayıcıda simüle ediyor; `modules/sayac/kilit.py`'de karşılığı (ör. `otomatik_afet_ilani(deprem)`) henüz yok.
- `etki_yaricapi_km`: **yaklaşık, varsayım**. `config.ETKI_YARICAPI_*` katsayılarıyla büyüklükten hesaplanır (Wells & Coppersmith 1994 yüzey kırığı uzunluğu bağıntısından esinli, alt sınırlı). Hasar ya da şiddet haritası değildir.
- Olay demo bölgesi dışındaysa `demo_bolgesinde: false`, `etkilenen_mahalleler` boş, `aciklama` "demo bölgesi dışında" der.
- `kaynak` `"mock"` ya da `"elle"` ise `meta.sentetik` **true** olmak zorunda (şema doğrular) ve arayüzde etiket görünür.
- Demo `config.DEPREM_ZAMANI` ile uyumlu: mock olayın saati odur (sayaç modeli deprem anına göre çalışır).

### 4.10 `bina_kamera.json` (Rol 1 yazar, **kilitli alan**: `data/raw/cache/bina_kamera.json`, paylaşılmaz)

Apartman girişindeki kameranın (ya da kamera simülatörünün) bina başına sayımı. Kamera düzenli (`config.KAMERA_GONDERIM_SN`) yazar; deprem anında sinyal gitse de son sayı merkezdedir. Dosya **`data/shared/`'a konmaz, arayüz ve başka modül doğrudan okumaz**; sadece Rol 2'nin kilit modülü afet ilanında okuyup birleştirir (Bölüm 5.1.7).

```json
{
  "meta": {"uretici": "rol1", "zaman": "...", "kaynak": "webcam | simulasyon", "sentetik": true},
  "binalar": [
    {"bina_id": "B012", "iceride": 21, "giren_toplam": 140, "cikan_toplam": 119,
     "son_sifirlama": "2026-12-13T04:00:00", "gecis_sifirlamadan_beri": 259,
     "hata": {"duyarlilik": 0.94, "kesinlik": 0.97, "kaynak": "dogruluk_testi_2026-12-14"},
     "guncelleme": "2026-12-14T02:59:30"}
  ]
}
```

- Her bina için **sadece son değer** tutulur; geçmiş saklanmaz (kimin ne zaman çıktığı deseni oluşmasın).
- `iceride` sıfırın altına inmez (#31). `son_sifirlama` ve `gecis_sifirlamadan_beri` birleştirmede belirsizliği büyütür (birikme).
- `hata`: Rol 1'in doğruluk testinden (#53) ölçülen oranlar; ölçüm yoksa `null` ve birleştirme varsayılan belirsizliği kullanır.
- Simülatörden geliyorsa `kaynak = "simulasyon"`, `sentetik = true`.

### 4.9 `ihtiyac.json` (Rol 4 yazar, `modules/lojistik/ihtiyac.py`)

Isınma merkezindeki kişi sayısından (Rol 1 kamera, `merkez_doluluk.json`) günlük yardım ihtiyacı. AGİS rotası (#23) soba ve jeneratör dağıtımını buradan okur.

```json
{
  "meta": {"uretici": "rol4", "zaman": "...", "sentetik": true, "katsayilar_dogrulandi": true,
           "katsayilar": {"su_litre_gun": 15, "gida_kcal_gun": 2100, "kapali_alan_m2": 4.5, "battaniye_adet": 2, "kisi_basina_soba": 25},
           "varsayimlar": ["battaniye_adet: ilave battaniye sayısı (1) ekip varsayımı", "kisi_basina_soba: ekip varsayımı"],
           "katsayi_kaynagi": "Sphere El Kitabı 2018 (Türkçe): su s.130, gıda s.225, yaşam alanı s.286, battaniye s.291; ..."},
  "merkezler": [
    {"merkez_id": "M01", "ad": "...", "kisi": 212, "kapasite": 300, "doluluk_orani": 0.707, "sentetik": false,
     "ihtiyac": {"su_litre_gun": 3180, "gida_kcal_gun": 445200, "battaniye_adet": 424, "soba_adet": 9,
                 "jenerator_adet": 1, "gereken_kapali_alan_m2": 954.0}}
  ],
  "toplam": {"su_litre_gun": 7290, "battaniye_adet": 972}
}
```

- İhtiyaç, merkezde **şu an** bulunan kişiden hesaplanır; yoldaki kişiler dahil değildir.
- Katsayılar `config.IHTIYAC_KISI_BASI`'nda, Sphere El Kitabı 2018 (Türkçe) sayfalarıyla: su 15 L/gün, gıda 2.100 kcal/gün, yaşam alanı soğuk iklimde 4,5 m² (asgari 3,5; soğuk/kentsel 4,5–5,5), battaniye en az 1 + soğukta ilave. Soba sayısı ve ilave battaniye adedi ekip varsayımıdır ve `meta.varsayimlar`'da listelenir; sunumda "varsayım" diye anılır (Bölüm 5.2). `katsayilar_dogrulandi: false` ise arayüz ve sunum sayıları kesin değer gibi göstermez.
- Satır bazında `sentetik`: sayım webcam'den değil sahte veriden geliyorsa `true`.


---

## 5. Değişmez kurallar

Bu kurallar projenin hikâyesinin ta kendisi. Zaman baskısı altında bile esnetme.

### 5.1 Gizlilik

1. **Kamera görüntüsü diske yazılmaz, ağa gönderilmez.** Kare bellekte işlenir; dışarı çıkan tek şey sayılardır. Demo ekranında gösterilen görüntü zaten bulanıklaştırılmış olmalı.
2. **Sayaç modülü afet ilanı yokken `binalar` listesini boş üretir.** Normal günde hiçbir doluluk tahmini dışarı çıkmaz.
3. **Paylaşılan çıktıda daire veya kişi düzeyinde bilgi olmaz.** En küçük birim binadır.
4. **Kilit açıkken her okuma `denetim_kaydi.json`'a yazılır.** Kaydı silen ya da değiştiren kod yazılmaz.
5. Kilit belirli bir süre sonra otomatik kapanır (`config.KILIT_SURESI_DK`).
6. Ham veri setleri (`data/raw/`) repoya girmez.
7. **Apartman kamerası sayısı kilitli alanda durur.** Kamera sayıyı düzenli gönderir (deprem anında sinyal gidebilir), ama merkez onu `data/raw/cache/bina_kamera.json`'da tutar: normal günde hiçbir ekranda görünmez, hiçbir paylaşılan dosyaya yazılmaz. Sadece afet ilanında, sayaçla birleştirilip `binalar.json` üzerinden paylaşılır ve her okuma denetim kaydına düşer. Bina başına sadece son değer saklanır. Yüzlerin bulanık olması yetmez: "bina şu an boş" bilgisi yüzsüz de kötüye kullanılabilir.
8. **Küçük binalarda kamera sayısı ayrı gösterilmez** (`config.KUCUK_BINA_DAIRE_ESIGI`, 4 daire): orada sayı neredeyse kişi düzeyine iner; sadece birleşik aralık gösterilir.
9. **Otomatik afet ilanı sadece gerçek Kandilli olayıyla** (4.8): eşik ve etki koşulu sağlanırsa kilit kendiliğinden açılır ve bu açılış denetim kaydına `kim: "sistem (Kandilli)"` olarak düşer. Mock, elle girilmiş ya da simüle olay kilidi kendiliğinden açmaz. Kandilli erken uyarı değildir; ilan, olay yayınlandıktan sonra (dakikalar içinde) verilir ve sunumda böyle anlatılır.

### 5.2 Dürüstlük

1. **Kesin hayatta kalma süresi verilmez.** Sadece risk kademesi.
2. Kişi tahmini her zaman **aralık** olarak gösterilir.
3. Sentetik veri kullanılıyorsa arayüzde görünür bir **"Sentetik veri"** etiketi olur (`meta.sentetik == true` ise).
4. Zemin katmanı "zemin duyarlılığı ağırlığı" olarak adlandırılır, **bina hasar tahmini olarak sunulmaz.**
5. YerNabzı (uydu ile zemin izleme) yapılmış bir iş olarak değil, **yol haritası** olarak sunulur. "Bu sistem olsaydı kimse ölmezdi" gibi cümleler kullanılmaz.
7. **Simülasyon açıkça söylenir.** "Deprem simüle et" ile üretilen sayaç ve kamera verileri rastgeledir (tohumlu, tekrarlanabilir); bütün çıktılarda `meta.sentetik = true`, `meta.kaynak = "simulasyon"` olur, arayüzde "Simülasyon" etiketi görünür ve sunumda simülatörlerin nasıl çalıştığı anlatılır. Simülasyon sonuçları doğruluk kanıtı olarak sunulmaz; doğruluk ECO ve sentetik test sonuçlarıyla anlatılır.
6. **Veri yoksa gri.** Sayaç verisi olmayan bina haritadan düşürülmez, `0 kişi` sayılmaz. `verisiz_binalar` listesinde yer alır, haritada gri görünür ve yanında **"Veri yok, insan olmadığı anlamına gelmez"** yazar. Atama ve özetlerde bu binalar "bilinmiyor" olarak ayrıca belirtilir.

---

## 6. Senaryo sabitleri (`config.py`)

Bütün modüller aynı senaryoyu kullanır. Sabitleri modüllere gömme, buradan oku.

```python
DEPREM_ZAMANI = "2026-12-14T03:00:00"
HAVA_SICAKLIK_C = -15
HAVA_RUZGAR_KMH = 20
MERKEZ_LAT, MERKEZ_LON = 39.75, 39.49   # Erzincan merkez (yaklaşık), harita başlangıcı
KILIT_SURESI_DK = 120
GUVEN_DUZEYI = 0.80

# Özşahin ve Eroğlu (2019) — deprem duyarlılığı en yüksek mahalleler
YUKSEK_DUYARLI_MAHALLELER = ["Atatürk", "İnönü", "Karaağaç", "Kızılay", "Yenimahalle"]
ZEMIN_AGIRLIGI = {"yuksek": 1.0, "orta": 0.6, "dusuk": 0.3}
TABAN_HASAR_OLASILIGI = 0.35   # yüksek duyarlı mahalle için; diğerleri ağırlıkla ölçeklenir
ZEMIN_CEZASI = {"yuksek": 0.5, "orta": 0.2, "dusuk": 0.0}   # atama maliyeti çarpanı (#38; varsayım)
VERI_ESKI_ESIK_DK = 60         # sayaç verisi bundan eskiyse "eski" (#26; verinin yaşı, süre tahmini değil)
```

---

## 7. Modül özellikleri

### 7.1 Rol 1 — `modules/kamera/`

**Amaç:** Apartman girişindeki kameradan, kimseyi kaydetmeden binada kaç kişi olduğunu saymak (kapsam 14 Aralık'ta ısınma merkezinden apartmana taşındı).

- Çıktı `data/raw/cache/bina_kamera.json` (4.10, **kilitli alan**), `config.KAMERA_GONDERIM_SN` aralıkla; bina başına sadece son değer. `data/shared/`'a yazılmaz.
- **Kamera simülatörü (demo):** Aynı dosyayı aynı biçimde, `kaynak: "simulasyon"` ile üretir. Her kameralı bina için sayaç simülasyonunun "gerçek" kişi sayısından başlayıp ölçülmüş hata oranlarıyla (#53) gürültülü bir sayım üretir: kaçırılan ve çift sayılan geçişler, sıfırlamadan beri birikme. Tohumlu (`config.SIM_TOHUM`), tekrarlanabilir. Nasıl çalıştığı sunumda anlatılır.
- Webcam ile canlı sayım ve aşağıdaki gizlilik adımları aynen geçerli; demoda tek webcam tek bir binayı temsil edebilir.

- Webcam (`cv2.VideoCapture(0)`) ile kare al.
- Yüzleri MediaPipe ile tespit edip güçlü bir şekilde bulanıklaştır (Gauss ya da pikselleştirme). Bulanıklaştırma, kare başka herhangi bir işleme girmeden önce yapılır.
- Kişi tespiti ve takibi: YOLO (`ultralytics`, küçük model) ya da MediaPipe. Ekranda sanal bir çizgi; çizgiyi yukarıdan aşağı geçen "giren", tersi "çıkan".
- Birkaç saniyede bir `merkez_doluluk.json` yaz.
- Demo görünümü: solda bulanık canlı görüntü ve sayaç, sağda "sunucuya giden veri" (sadece JSON).
- **Bonus:** Bulanık karelerde bir yüz tanıma modelinin kişiyi tanıyıp tanıyamadığını ölç; oran sunuma girer.
- Performans: Kare boyutunu küçült (ör. 640 piksel genişlik); her kareye tespit yapmak gerekmez.

### 7.2 Rol 2 — `modules/sayac/`

**Amaç:** Akıllı sayaç verisinden, depremden önceki saatlere bakarak her binada kaç kişi olabileceğini güven aralığıyla tahmin etmek.

**Veri (`veri.py`), ilk 45 dakika:**
1. IDEAL (İngiltere, 255 hane, elektrik ve gaz) ya da ECO (İsviçre, doluluk etiketli) veri setine erişmeyi dene; `data/raw/` altına indir.
2. Erişilemezse **etiketli sentetik veri üret.** Her ev için taban yük (buzdolabı, modem), akşam aktif kullanım olayları (ışık, ocak, TV), uyku saati ve bazı evlerde "tatilde, boş" günler olsun. Etiket: her saat için `dolu: 0/1`.
3. Karar 13:15'te verilir ve `meta.sentetik` buna göre yazılır.

**Model (`model.py`):**
1. `taban_yuk`: Son birkaç haftanın %5'lik dilimi.
2. `aktif = tuketim - taban_yuk` (negatifler sıfırlanır).
3. Özellikler: akşam penceresinde (18:00–00:00) aktif enerji, son aktivite zamanı ile deprem arasındaki fark, son 3 gündeki aktif gün sayısı, bugünkü desenin evin normal desenine benzerliği.
4. Sınıflandırıcı: lojistik regresyon ya da küçük bir random forest → `p_dolu`.
5. **Gece tuzağı:** Deprem anındaki tüketim seviyesini tek başına özellik olarak kullanma; uyuyan dolu ev ile boş ev o anda aynı görünür.
6. Bina toplamı: daireler bağımsız Bernoulli × hane büyüklüğü; simülasyon (ör. 2.000 tekrar) ile %80 aralık → `kisi_min`, `kisi_max`.
7. Doğrulama: dolu/boş ayrımı için doğruluk ve F1; sunuma girecek tek sayı burada üretilir.
8. Sayaç verisi olmayan ya da tahmin üretilemeyen binalar `binalar` yerine `verisiz_binalar` listesine yazılır (Bölüm 5.2.6). Sentetik veride birkaç binayı bilerek verisiz bırak ki demo bu durumu gösterebilsin.

### 7.2.1 Kamera ile olasılıksal birleştirme (Rol 2)

Afet ilanında kilit modülü `bina_kamera.json`'u (4.10) okur ve her kameralı bina için sayaç tahminiyle birleştirir:

1. **Önsel (sayaç):** Bina için zaten üretilen simülasyon örnekleri N₁…N₂₀₀₀ (7.2, adım 6).
2. **Gözlem (kamera):** Sayım C, hata σ: `σ² = σ₀² + k × gecis_sifirlamadan_beri`. σ₀ ölçülmüş hatadan (`hata`) ya da `config.KAMERA_HATA_SIGMA0`; k = `config.KAMERA_BIRIKME_K` (ikisi de varsayım, sunumda öyle anılır). Kaçırma eğilimi varsa C, duyarlılıkla düzeltilir (C / duyarlılık).
3. **Ağırlık:** `wᵢ ∝ exp(−(Nᵢ − C)² / 2σ²)`; ağırlıklı %10 ve %90 yüzdeliklerinden `birlesik_min` / `birlesik_max`.
4. **Tutarsızlık:** Etkin ağırlık oranı (`(Σw)² / (n·Σw²)`) `config.KAYNAK_TUTARSIZ_ESIGI`'nin altındaysa birleştirme yapılmaz: `kaynak_uyumu = "tutarsiz"`, birleşik aralık iki aralığın birleşimi olur. Kamerası olmayan bina `"kamera_yok"`, birleşik alan yazılmaz.
5. **Arama güvenliği:** Birleşik aralık sadece bilgi verir; hiçbir bina sadece kameraya dayanarak aramadan çıkarılmaz. Küçük binada (5.1.8) `kamera_iceride` yazılmaz.
6. Okuma denetim kaydına düşer (kilit tek kapı). Testler: uyumlu durumda aralığın daraldığı, tutarsız durumda birleşime döndüğü, küçük binada sayının yazılmadığı.

**Kilit (`kilit.py`):**
- `afet_ilan_et(kim, gerekce)`: kilidi açar, kayıt düşer.
- `binalari_oku(kim, gerekce)`: kilit açıksa bina düzeyinde sonuç döner ve her çağrıyı kaydeder; kapalıysa boş liste.
- Kilit `KILIT_SURESI_DK` sonra otomatik kapanır.

### 7.3 Rol 3 — `modules/toplanma/`

**İlk iş (12:30–13:15): zemin katmanı (`zemin.py`)**
- `config.YUKSEK_DUYARLI_MAHALLELER` "yuksek", geri kalan mahalleler varsayılan olarak "orta".
- `hasar_olasiligi = TABAN_HASAR_OLASILIGI * ZEMIN_AGIRLIGI[duyarlilik]`.
- Mahalle sınırları OSM'de varsa poligon, yoksa mahalle adına göre elle atama.

**Merkezler (`merkezler.py`):**
- OSMnx ile Erzincan merkezinden `amenity=school`, `amenity=place_of_worship` (`religion=muslim`), `leisure=sports_centre` / `sports_hall` çek.
- Kapasite: bina alanı varsa alan/2 m², yoksa tür bazlı sabit (okul 300, cami 150, spor salonu 500). Bunların kaba varsayımlar olduğunu kodda yorumla belirt.
- İnternet yoksa ya da OSM yavaşsa: `data/mock/merkezler.json` ile devam et.

**Risk (`risk.py`):**
- Rüzgâr soğuğu: standart formül (sıcaklık ve rüzgâr hızından).
- Basit puan: rüzgâr soğuğu, yaşlı oranı ve hasar olasılığının normalize edilmiş ağırlıklı toplamı → eşiklerle "Kritik / Yüksek / Orta".
- Yaşlı oranı: ilçe düzeyi veri ya da makul sabit; kaynağı yorumda belirt.

**Atama (`atama.py`):**
- Önce Kritik mahalleler. Her mahalle, kapasitesi olan en yakın merkeze (açgözlü).
- Mesafe zemin cezalıdır (#38): `mesafe × (1 + config.ZEMIN_CEZASI[merkezin bölgesinin zemin duyarlılığı])`. Zemin duyarlılığı yüksek bölgedeki merkez son tercih olur, elenmez; kişi gönderilirse `uyarilar`'a bina kontrolü uyarısı düşer. Açgözlü ve PuLP sürümü aynı maliyeti kullanır.
- `merkez_doluluk.json` okunur; doluluk kapasitenin %90'ını geçerse yeni gelenler bir sonraki merkeze, `uyarilar` listesine mesaj eklenir.
- `binalar.json` içindeki `verisiz_binalar` 0 kişi sayılmaz; mahallede verisiz bina varsa `uyarilar` listesine "Kızılay: 3 binada veri yok" gibi mesaj eklenir.
- Zaman kalırsa PuLP ile toplam mesafeyi en aza indiren sürüm.

### 7.4 Rol 4 — `modules/ortak/` ve arayüz

**İlk iş (12:30–12:45):** Repo iskeleti, `schemas.py`, `io.py`, `config.py` ve `data/mock/` altında Bölüm 4'teki her dosya için sahte örnek.

**Arayüz (`taslak/ayaz_deprem_simulasyonu.html`, #69):**
- Tek sayfa, MapLibre GL JS (`taslak/vendor/`). `python taslak/sunucu.py` ile `127.0.0.1:8765`'te açılır; sunucu sadece `taslak/`'ı sunar ve `/api/deprem` ile canlı Kandilli verir. Doğrudan dosya olarak da açılır (canlı Kandilli olmadan).
- Normal gün 3B (uydu + arazi + OSM binaları, kişi verisi kilitli); deprem 2B, binalar olası kişi aralığının üst ucuna göre renkli, verisiz bina gri ("Veri yok, insan olmadığı anlamına gelmez").
- Bina kartı: kişi ve aktif hane aralığı, verinin yaşı, kamera sayımı (küçük binada yok), kaynak uyumu, yıkık/sağlam bildirimi; öncelik listesi ve denetim kaydı.
- Kişi, sayaç, kamera ve saha verileri tarayıcıda tohumlu simülasyon; "Simülasyon · sentetik veri" etiketi her zaman görünür.
- OSM verisini `taslak/uret_sim.py` sayfaya gömer. Uydu (Esri), arazi ve fontlar internetten gelir.

**Sunum:** 3 dakikalık demo akışı (proje dokümanı, Bölüm 7), vizyon slaytı (Bölüm 8), jüri soruları (Bölüm 10).

### 7.5 "Deprem simüle et" akışı (Rol 4 düzenler, `modules/simulasyon/`)

Donanım olmadığı için demo uçtan uca simülasyonla çalışır. Arayüzdeki **"Deprem simüle et"** düğmesi (ya da `python -m modules.simulasyon.calistir --tohum 2026`) sırayla:

1. **Deprem:** `python -m modules.toplanma.kandilli --cevrimdisi` (simüle M6.8, `deprem.json`).
2. **Sayaç simülatörü (Rol 4):** Depremden önceki saatler için daire başına tüketim üretir (LCL eğrileri varsa onlardan, yoksa sentetik), `data/raw/sim/` altına. Her bina için "gerçek" doluluk da üretilir ama **sadece kamera simülatörüne ve test raporuna** gider, paylaşılmaz.
3. **Kamera simülatörü (Rol 1):** O gerçek kişi sayısından gürültülü kamera sayımı → `data/raw/cache/bina_kamera.json` (4.10).
4. **Afet ilanı:** Simülasyonda görevli onaylar (arayüzde onay penceresi); kilit açılır, denetim kaydına düşer. Gerçek Kandilli olayında bu adım otomatiktir (4.8, 5.1.9).
5. **Sayaç modeli + birleştirme (Rol 2):** Simüle tüketimden tahmin, kamera ile birleştirme → `binalar.json`.
6. **Toplanma ve ihtiyaç:** `toplanma.run --cevrimdisi`, `lojistik.ihtiyac`.
7. **Arayüz** yeni dosyaları okur; "Simülasyon" etiketi görünür (5.2.7).

Kurallar: Her adım tek başına da çalışır ve eksik girdide `data/mock/`'a düşer. Aynı tohum aynı sonucu verir (prova ile demo aynı). Simülatörler daire düzeyinde veriyi sadece `data/raw/sim/` içinde tutar; paylaşılan çıktılar bina düzeyindedir (5.1.3). Simüle "gerçek" sayı ile tahmin arasındaki fark sunumda gösterilebilir ama **doğruluk kanıtı olarak sunulmaz** (5.2.7).

---

## 8. Kurulum ve çalıştırma

Python 3.11 önerilir.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Modüller (her biri data/shared/ altına yazar)
python -m modules.sayac.run
python -m modules.toplanma.run
python -m modules.kamera.run     # webcam açar

# Arayüz
python taslak/sunucu.py          # http://127.0.0.1:8765
```

`requirements.txt` başlangıç listesi:

```
pandas
numpy
scikit-learn
osmnx
networkx
opencv-python
mediapipe
ultralytics
pulp
pydantic
requests
```

Bir paket kurulamazsa (ör. `mediapipe`), o modülün sahibine haber ver ve sahte dosyayla devam et. Kimse kurulumla bir saatten fazla uğraşmasın.

---

## 9. Çalışma düzeni

**Git:**
- Her rolün kendi dalı var: `rol1-kamera`, `rol2-sayac`, `rol3-toplanma`, `rol4-arayuz`.
- Küçük ve sık commit. `main`'e birleştirmeyi Rol 4 yapar.
- 18:00'den sonra `main`'e sadece çalıştığı doğrulanmış değişiklik girer. 19:30'dan sonra sadece hata düzeltme.
- Commit mesajı: `[rol2] taban yük hesabı eklendi` gibi.

**Kod:**
- Fonksiyon ve değişken adları Türkçe veya İngilizce olabilir, ama bir modül içinde tutarlı ol. JSON alan adları Bölüm 4'teki gibi kalır.
- Her `run.py` tek başına çalışabilmeli ve eksik girdi dosyası varsa `data/mock/`'a düşmeli.
- Ağır bağımlılık ekleme; eklersen `requirements.txt`'i aynı committe güncelle.
- Sihirli sayıları `config.py`'ye koy.

**Kontrol noktaları:**

| Saat | Olması gereken |
|---|---|
| 12:45 | Veri sözleşmeleri kesin, `data/mock/` dolu |
| 13:15 | Rol 2 veri kararını verdi; Rol 3 zemin katmanını bitirdi |
| 15:30 | Her modül kendi JSON'unu üretiyor (girdileri sahte olsa da) |
| 18:00 | **Entegrasyon tamam, ana özellikler donduruldu.** Ek işler ancak şimdi başlar |
| 19:30 | **Kod dondu.** Sadece demo cilası ve hata düzeltme |
| 20:00–21:30 | Sunum ve en az iki tam prova |

18:00'de ana akış uçtan uca çalışmıyorsa ek işlere başlanmaz; bütün ekip entegrasyona döner.

---

## 10. Claude Code için notlar

- Bir görev verildiğinde önce hangi rolün klasöründe çalıştığını belirle ve o rolün sözleşmelerine uy.
- Bölüm 4'teki bir alanı silmeni ya da yeniden adlandırmanı gerektiren bir istek gelirse, yapmadan önce bunun diğer üç modülü bozacağını söyle.
- Bölüm 5'teki kuralları ihlal edecek bir kısayol önerme: kareyi diske yazmak, daire düzeyinde çıktı, dakika cinsinden süre, sentetik veriyi gerçekmiş gibi göstermek gibi.
- Her yeni modül kodu, girdi dosyası yoksa `data/mock/`'a düşen bir yedekle yazılsın.
- Uzun süren işlemlerde (OSM indirme, model eğitimi) ilerleme yazdır ve sonucu önbelleğe al (`data/raw/cache/`).
- Kesin bilmediğin bir dış bilgiyi (veri seti adresi, API uç noktası) uydurma; kontrol edilmesi gerektiğini belirt.

---

## 11. Kaynaklar

- ur Rehman U (2026). Benchmarking energy management models for smart cities. *Electrical Engineering* 108:478. https://doi.org/10.1007/s00202-026-03811-x
- Özşahin E, Eroğlu İ (2019). Erzincan kentinde yerel zemin özelliklerinin deprem duyarlılığına etkisi. *Doğal Afetler ve Çevre Dergisi* 5(1):41–57. https://doi.org/10.21324/dacd.428012
- Subaşı Duman E, İkizler S (2014). Assessment of liquefaction potential of Erzincan Province and its vicinity, Turkey. *Natural Hazards* 73(3):1863–1887. https://doi.org/10.1007/s11069-014-1170-z
- Büyükakpınar P ve ark. (2025). Seismic, field, and remote sensing analysis of the 13 February 2024 Çöpler gold mine landslide, Erzincan, Türkiye. *The Seismic Record* 5(2):165–174. https://doi.org/10.1785/0320250007
- Wells DL, Coppersmith KJ (1994). New empirical relationships among magnitude, rupture length, rupture width, rupture area, and surface displacement. *Bulletin of the Seismological Society of America* 84(4):974–1002. (Etki yarıçapı varsayımının esin kaynağı, #48.)
- Pullinger M ve ark. (2021). The IDEAL household energy dataset. *Scientific Data* 8:146. https://doi.org/10.1038/s41597-021-00921-y

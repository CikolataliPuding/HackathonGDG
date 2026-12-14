# AYAZ — Web Arayüzü Tasarımı

Mevcut tek sayfalık arayüzün yerine; **sade, göze hitap eden, mobil uyumlu** ve **role göre açılan** yeni bir Streamlit arayüzü. Bugünkü demo için yazıldı: 19:30 kod dondurmaya kadar uygulanabilecek kadar küçük tutuldu.

| Karar | Seçim |
|---|---|
| Teknoloji | Streamlit (1.68), `st.navigation` ile role göre sayfalar |
| Eski arayüz | Silinir; yerine bu tasarım gelir. Kilit, denetim kaydı, afet ilanı gibi hazır fonksiyonlar korunur ve yeniden kullanılır |
| Kullanıcılar | Koordinasyon görevlisi, sahadaki arama ekibi, ısınma merkezi görevlisi, lojistik / yardım ekibi |
| Rol | Girişte hazır: kullanıcının rolü önceden atanmış; kayıt olan kullanıcıya rolü koordinasyon görevlisi verir |
| Tema | Cihaza göre otomatik (açık / koyu) |
| Yayın | Kendi alt alan adımızda web üzerinden; telefonda tarayıcıdan açılır |

---

## 1. İlkeler

1. **Bir ekran, bir iş.** Her rol sadece kendi işini görür. Sahadaki ekip denetim kaydını, merkez görevlisi bina verisini görmez.
2. **Önce telefon.** Her ekran 360 px genişlikte tek sütun olarak tasarlanır, masaüstünde genişler. Dokunma hedefleri en az 44 px, yazı en az 16 px.
3. **Sayılar büyük, metin az.** Her ekranın üstünde en fazla 3–4 büyük sayı; ayrıntı bir dokunuş aşağıda.
4. **Kurallarımız ekranda görünür** (CLAUDE.md 5):
   - Kişi sayısı her zaman **aralık** ("18–32 kişi"), tek sayı yok
   - "Sentetik veri" etiketi her sayfada, veri sentetikse
   - Gri bina: "Veri yok, insan olmadığı anlamına gelmez"
   - Dakika cinsinden hayatta kalma süresi yok; sadece risk kademesi
   - Zemin katmanı "zemin duyarlılığı"dır, bina hasar tahmini değil
   - Bina durumu sahadan bildirilir, sistem tahmin etmez
5. **En az yetki.** Bina düzeyindeki kişi tahmini sadece kilit açıkken ve sadece buna ihtiyacı olan rollere gösterilir; her gösterim denetim kaydına düşer.

---

## 2. Giriş ve roller

### 2.1 Giriş akışı

```
┌──────────────────────────┐
│          AYAZ            │
│  Kış depremi koordinasyon│
│                          │
│  Kullanıcı adı [       ] │
│  Parola        [       ] │
│                          │
│  [      Giriş yap      ] │
│                          │
│  Hesabın yok mu? Kayıt ol│
│                          │
│  ⚠ Sentetik veriyle demo │
└──────────────────────────┘
```

- Giriş yapan kullanıcı **doğrudan kendi rolünün ana sayfasına** gider; rol seçme ekranı yok.
- **Kayıt ol:** ad, kurum, kullanıcı adı, parola. Yeni hesap `onay_bekliyor` durumunda açılır ve hiçbir veri görmez. Koordinasyon görevlisi "Kullanıcılar" sayfasından rolü atar.
- Kullanıcı kendi rolünü **seçemez**: kendini "koordinasyon" yapan biri afet ilan edip kilidi açabilirdi.
- Denetim kaydındaki `kim` alanı artık **giriş yapan kullanıcı** olur (bugün elle yazılıyor). Bu, gizlilik hikâyesini güçlendirir: "her okumayı kimin yaptığı kayıtlı".

### 2.2 Hesapların saklanması (bugün için)

- `data/raw/kullanicilar.json` (repoya girmez): kullanıcı adı, ad, kurum, rol, durum, **parola özeti** (`hashlib.scrypt`, kullanıcı başına rastgele tuz). Parola düz metin olarak hiçbir yerde tutulmaz; Python standart kütüphanesi yeter, yeni paket gerekmez.
- Demo için dört hazır hesap (her rolden bir). Parolaları repoya ve sunum slaytına **yazılmaz**; sunucuda ortam değişkeninden ya da `.streamlit/secrets.toml`'dan (repoya girmez) okunur.
- Oturum `st.session_state`'te; "Çıkış" düğmesi her sayfada.
- Art arda 5 hatalı girişte 1 dakika bekleme.
- **Hackathon sonrası:** Streamlit'in yerleşik `st.login` (OpenID Connect) ile kurumların kendi kimlik sistemine bağlanmak; kendi parola tablomuzu tutmamak.

### 2.3 Rol – yetki tablosu

| | Koordinasyon | Saha ekibi | Isınma merkezi | Lojistik |
|---|---|---|---|---|
| Deprem olayı, afet ilanı önerisi | ✅ görür | ✅ görür | ✅ görür | ✅ görür |
| **Afet ilan et / kilidi kapat** | ✅ | — | — | — |
| Mahalle riski | ✅ | ✅ | — | — |
| Bina kişi ve aktif hane aralığı | ✅ (kilit açıkken) | ✅ (kilit açıkken, seçtiği mahallede) | — | — |
| Yıkık / sağlam bildirimi | ✅ | ✅ | — | — |
| Merkez doluluğu (kamera) | ✅ tümü | ✅ tümü | ✅ **kendi merkezi** | ✅ tümü |
| Sayımı elle düzeltme | — | — | ✅ kendi merkezi | — |
| İhtiyaç listesi | ✅ | — | ✅ kendi merkezi | ✅ |
| Rota (AGİS) | ✅ | — | — | ✅ |
| Denetim kaydı | ✅ | — | — | — |
| Kullanıcılar ve rol atama | ✅ | — | — | — |

Isınma merkezi görevlisinin hesabına **merkez kimliği** de atanır (ör. M01); sadece o merkezi görür.

---

## 3. Ekranlar

Her rolün sayfaları `st.navigation` ile verilir; kullanıcı sadece kendi sayfalarını görür. Telefonda sayfalar üst menüde, masaüstünde yan menüde.

Her sayfanın tepesinde aynı **durum şeridi**:

```
┌──────────────────────────────────────┐
│ ● DEPREM  M6.8 Erzincan · 03:00      │  ← normal günde gri "Normal gün"
│ Kilit açık · 1 sa 58 dk sonra kapanır│
│ ⚠ Sentetik veri · Son veri 12 sn önce│
└──────────────────────────────────────┘
```

### 3.1 Koordinasyon görevlisi (masaüstü öncelikli, telefonda da açılır)

**Sayfalar:** Genel bakış · Binalar · Merkezler · Denetim kaydı · Kullanıcılar

**Genel bakış**

```
Masaüstü                                          Telefon
┌───────────────────────────────────────────┐    ┌──────────────────┐
│ Durum şeridi                              │    │ Durum şeridi     │
├──────────┬──────────┬──────────┬──────────┤    ├────────┬─────────┤
│ Kritik   │ Kişi     │ Merkez   │ Yıkık    │    │Kritik 5│Kişi     │
│ mahalle  │ (aralık) │ doluluğu │ bildirim │    │        │680–1113 │
│   5      │ 680–1113 │  %39     │   2      │    ├────────┼─────────┤
├──────────┴──────────┴──────────┴──────────┤    │Merkez  │Yıkık 2  │
│                                           │    │ %39    │         │
│              HARİTA (büyük)               │    ├────────┴─────────┤
│                                           │    │  HARİTA (yarım   │
│                                           │    │  ekran yüksekliği)│
├───────────────────────────────────────────┤    ├──────────────────┤
│ Afet ilanı önerisi: M6.8 demo bölgesinde  │    │ [ Afet ilan et ] │
│ [ Afet ilan et ]   (onay penceresi)       │    └──────────────────┘
└───────────────────────────────────────────┘
```

- **Afet ilan et:** `st.dialog` ile onay penceresi (gerekçe); `kim` giriş yapan kullanıcıdır. Onaydan sonra sayaç ve toplanma çalışır (bugünkü akış).
- **Binalar:** yıkık bildirilenler en üstte (kırmızı çarpı), sonra bildirimsiz, en altta sağlam; her satırda kişi aralığı, aktif hane ("7–10 / 12"), verinin yaşı. Gri binalar ayrı bölümde ama **yıkık bildirilmişse onlar da en üste çıkar** ("kişi sayısı bilinmiyor, yine de arayın").
- **Merkezler:** her merkez için doluluk çubuğu, jeneratör / bina kontrolü uyarıları, ihtiyaç özeti.
- **Denetim kaydı:** son kayıtlar; kurcalama tespit edildiyse kırmızı uyarı.
- **Kullanıcılar:** onay bekleyenler; rol ve (merkez görevlisi için) merkez atama.

### 3.2 Sahadaki arama ekibi (telefon)

**Sayfalar:** Binalar · Bildir

```
┌──────────────────────────┐
│ Durum şeridi             │
│ Mahalle: [ Kızılay   ▾ ] │
├──────────────────────────┤
│ ✕ B012  YIKIK bildirildi │
│   15–25 kişi · 6–7/8 hane│
│   veri 21 dk önce        │
├──────────────────────────┤
│ ● B014                   │
│   18–32 kişi · 9–11/12   │
├──────────────────────────┤
│ ◌ B901  Veri yok         │
│   insan yok demek değil  │
├──────────────────────────┤
│ (dokununca bina kartı)   │
└──────────────────────────┘

Bina kartı (st.dialog)
┌──────────────────────────┐
│ B014 · Kızılay           │
│ 18–32 kişi (%80 aralık)  │
│ 12 dairenin 9–11'inde    │
│ biri vardı               │
│ Veri: 21 dk önce         │
│ Zemin duyarlılığı: yüksek│
│                          │
│ [   ✕ YIKIK BİLDİR    ]  │  ← kırmızı, tam genişlik
│ [     Sağlam bildir   ]  │
│ Not: [ Telsiz, ekip 3 ]  │
└──────────────────────────┘
```

- Önce **mahalle seçimi**: ekip sadece çalıştığı mahallenin binalarını görür (en az yetki, telefonda okunur liste).
- Liste sırası: yıkık → bildirimsiz (kişi aralığı büyükten küçüğe) → sağlam.
- Kilit kapalıysa liste yerine: "Afet ilanı yok: bina düzeyinde tahmin paylaşılmıyor. Bina durumu yine bildirilebilir."
- Harita bu rolde küçük ve isteğe bağlı ("Haritada göster"); telefonda liste daha hızlı.

### 3.3 Isınma merkezi görevlisi (telefon)

**Sayfa:** Merkezim (tek sayfa)

```
┌──────────────────────────┐
│ Durum şeridi             │
│ M01 · 27 Mayıs İlkokulu  │
├──────────────────────────┤
│   İÇERİDE                │
│     212                  │  ← en büyük sayı
│   ██████████░░░ %71      │  kapasite 300
│   Son sayım 3 sn önce    │
├──────────────────────────┤
│ Bu gece gereken          │
│ 🟦 Battaniye   424       │
│ 🟦 Soba          9       │
│ 🟦 Su       3.180 L      │
│ 🟦 Jeneratör     1       │
│ Kaynak: Sphere 2018;     │
│ soba sayısı varsayım     │
├──────────────────────────┤
│ ⚠ Zemin duyarlılığı      │
│ yüksek: bina kontrolü    │
├──────────────────────────┤
│ [ Sayımı düzelt ]        │  ← elle sayım (#51)
└──────────────────────────┘
```

- Sadece **kendi merkezi**; bina ya da mahalle verisi yok.
- Kamera görüntüsü burada da **gösterilmez**; sadece sayı.
- Kapasitenin %90'ı aşılınca kırmızı uyarı: "Yeni gelenleri M03'e yönlendirin".

### 3.4 Lojistik / yardım ekibi (telefon)

**Sayfa:** Dağıtım (tek sayfa)

```
┌──────────────────────────┐
│ Durum şeridi             │
│ Toplam: 972 battaniye ·  │
│ 21 soba · 1 jeneratör    │
├──────────────────────────┤
│ 1) M01  212 kişi  %71    │
│    424 battaniye, 9 soba,│
│    1 jeneratör           │
│    [ Rotayı göster ]     │  ← AGİS (#23) hazırsa
├──────────────────────────┤
│ 2) M02  138 kişi  %92 ⚠  │
│ ...                      │
└──────────────────────────┘
```

- Merkezler **ihtiyacın aciliyetine** göre sıralı: jeneratör gereken → doluluğu yüksek → diğerleri.
- Yolu kapalı merkez (bağımlılık grafı) işaretli: "Yol kapalı, alternatif rota gerekli".
- Rota düğmesi AGİS (#23) gelince çalışır; gelmezse gizlenir.

---

## 4. Görsel dil

### 4.1 Tema (otomatik)

Streamlit 1.68 `[theme.light]` ve `[theme.dark]` bölümlerini destekliyor; tema cihazın ayarını izler. `.streamlit/config.toml`'daki sabit `base = "dark"` kaldırılır:

```toml
[theme.light]
primaryColor = "#d6336c"
backgroundColor = "#ffffff"
secondaryBackgroundColor = "#f1f4f8"
textColor = "#0f1b2d"

[theme.dark]
primaryColor = "#ff5c8a"
backgroundColor = "#0a2540"
secondaryBackgroundColor = "#12355c"
textColor = "#f4f8fc"
```

Kendi HTML parçalarımızdaki renkler (kartlar, şerit) `@media (prefers-color-scheme: dark)` ile iki temaya uyarlanır.

### 4.2 Anlam renkleri (iki temada aynı anlam)

| Anlam | Renk | Kullanım |
|---|---|---|
| Kritik risk / yıkık | Kırmızı | Kademe, yıkık çarpısı, %90 üstü doluluk |
| Yüksek risk | Turuncu | Kademe |
| Orta risk | Sarı | Kademe |
| Veri yok | Gri, kesikli kenar | "Veri yok, insan olmadığı anlamına gelmez" |
| Merkez | Mavi → turuncu | Doluluk (renk körlerine uygun; kırmızı-yeşil yok) |
| Eski veri | Turuncu kenar | "90 dk önceki veri" |

Renk tek başına anlam taşımaz: her renkli öğenin yanında metin ya da simge de var.

### 4.3 Bileşenler

- **Büyük sayı kartı:** etiket (14 px) + sayı (32 px) + alt satır (13 px). Telefonda 2×2, masaüstünde 4'lü.
- **Liste satırı:** tam genişlik, 56 px yükseklik, sol tarafta durum simgesi.
- **Birincil düğme:** tam genişlik, 48 px. Sayfada en fazla bir tane (ör. "Afet ilan et", "Yıkık bildir").
- **Onay pencereleri:** `st.dialog`; geri alınamayan işlemler (afet ilanı, yıkık bildirimi) her zaman onay ister.

### 4.4 Mobil kurallar

- `layout="wide"` kalır; 768 px altında sütunlar alt alta (`st.columns` kendiliğinden yapar, kendi CSS'imizde `@media (max-width: 768px)`).
- Harita telefonda ekranın en fazla yarısı (`height=320`), masaüstünde 560.
- Tablolar (`st.dataframe`) telefonda yerine **kart listesi**; tablo sadece masaüstünde.
- Otomatik yenileme (5 sn) telefonda da açık; harita yeniden çizilmez (bugünkü `st.fragment` yaklaşımı).

---

## 5. Web'de yayın

- **Adres:** ekibin alt alan adı (ör. `ayaz.<alan-adi>`); Streamlit bir sunucuda çalışır, önünde ters vekil (Caddy ya da nginx).
- **HTTPS zorunlu:** parolalar ağ üzerinden gidiyor. Caddy Let's Encrypt sertifikasını kendisi alır.
- **Girişsiz hiçbir veri görünmez:** giriş sayfası dışındaki her sayfa oturum ister. Sentetik veri olsa bile bina düzeyinde tahmin açık bir adreste herkese gösterilmez.
- **"İndirme":** Streamlit uygulaması mağazadan indirilen bir uygulama değil; telefonda tarayıcıdan açılır. Tarayıcının **"Ana ekrana ekle"** özelliğiyle uygulama gibi bir simge oluşur. Sunumda "indirilebilir uygulama" değil "telefondan açılan web uygulaması" denmeli.
- **İnternet kesintisi hikâyesi (#45) korunur:** web sürümü ekiplerin uzaktan erişimi için; koordinasyon dizüstü bilgisayarında internetsiz de çalışır (yerel kurulum aynı kod).
- **Demo sonrası:** demo hesapları kapatılır, sunucu durdurulur.
- **Ayarlar:** `server.enableXsrfProtection = true` (varsayılan), `server.enableCORS` varsayılan; `secrets.toml` ve `data/raw/` repoya girmez.

---

## 6. Ne yapılır, ne yapılmaz (bugün)

**Bugün (19:30'a kadar, en az):**
1. Eski `app/streamlit_app.py` silinir; yeni yapı:
   ```
   app/
   ├── streamlit_app.py      # giriş + st.navigation (role göre sayfalar)
   ├── oturum.py             # giriş, kayıt, parola özeti, rol kontrolü
   ├── bilesenler.py         # durum şeridi, kartlar, liste satırı, tema CSS'i
   └── sayfalar/
       ├── koordinasyon.py   # Genel bakış, Binalar, Merkezler, Denetim, Kullanıcılar
       ├── saha.py           # Binalar, Bildir
       ├── merkez.py         # Merkezim
       └── lojistik.py       # Dağıtım
   ```
2. Giriş + dört demo hesabı + rol bazında sayfalar
3. Durum şeridi ve büyük sayı kartları
4. Saha: mahalle seçimi, bina listesi, bina kartı, yıkık/sağlam bildirimi
5. Merkez: kendi merkezi, içeride, ihtiyaç listesi
6. Lojistik: ihtiyaç sıralaması
7. Otomatik tema
8. Mevcut fonksiyonlar korunur: `kilit_suresi_doldu`, `bina_okumasini_kaydet`, `afet_ilan_et`, `normal_gune_don`, harita altlığı (`altlik_ekle`, yerel Leaflet)

**Sonraya:**
- Kayıt ol + rol atama ekranı (bugün demo hesaplarıyla yetinilir)
- Sayımı elle düzeltme (#51)
- Rota (AGİS, #23)
- `st.login` ile kurum kimlik sistemi
- Sunum modu (eski arayüzdeki 6 adım) yeni yapıya taşınır

---

## 7. Kontrol listesi (birleştirmeden önce)

- [ ] Girişsiz hiçbir sayfa açılmıyor (adres çubuğuna sayfa yolu yazınca da)
- [ ] Isınma merkezi ve lojistik hesabıyla bina verisi hiçbir yerde görünmüyor
- [ ] Bina verisi sadece kilit açıkken; her gösterim denetim kaydında, `kim` = giriş yapan kullanıcı
- [ ] Kişi sayıları her yerde aralık; daire düzeyinde bilgi yok
- [ ] "Sentetik veri" etiketi her sayfada
- [ ] Telefonda (360 px) yatay kaydırma yok, düğmeler en az 44 px
- [ ] Açık ve koyu temada metin okunuyor
- [ ] Parolalar repoda yok; `data/raw/kullanicilar.json` ve `secrets.toml` `.gitignore`'da
- [ ] İnternet kapalıyken yerel kurulumda harita ve sayfalar çalışıyor
- [ ] `pytest`, `ruff`, `scripts/gizlilik_kontrol.py` temiz; giriş, rol yetkileri ve bina verisinin gizlenmesi için AppTest testleri

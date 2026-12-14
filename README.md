# AYAZ

**Kış gecesi depreminde yıkılan apartmanda kaç kişi olabileceğini söyleyen karar destek sistemi.** AYAZ, bir binadaki kişi sayısını iki kaynaktan tahmin eder: depremden önceki saatlerin akıllı sayaç tüketimi ve apartman girişindeki kameranın anonim sayımı. İki kaynağı olasılıksal olarak birleştirir. Sahadan "yıkık" bildirilen bina listenin en üstüne çıkar ve arama ekibi o binadaki kişi aralığını görür. Bu veriye yalnızca afet ilanından sonra, süreli bir kilit ve silinemeyen bir denetim kaydıyla erişilir.

**Hackathon durumu, Aralık 2026:** Uçtan uca akış tek bir dizüstünde **internetsiz** çalışıyor: deprem verisi, sayaç tahmini, kamera sayımı, birleştirme, yıkık/sağlam bildirimi ve arayüz. Donanım olmadığı için sayaç ve apartman kamerası verisi **simülasyondur**. Tüketim eğrileri gerçek Londra akıllı sayaç verisinden alınmıştır, webcam ile canlı sayım ise ayrıca çalışıyor. Sistem canlı bir kurumla bağlantılı değildir ve gerçek bir afette kullanılmamıştır. Rol bazlı yeni web arayüzü ve AGİS dağıtım rotası henüz tamamlanmadı.

[Nasıl çalışır](#nasıl-çalışır) · [Ekranlar](#ekranlar) · [Mimari](#mimari) · [Doğrulama durumu](#doğrulama-durumu) · [Yerel çalıştırma](#yerel-çalıştırma) · [Gizlilik sınırları](#gizlilik-sınırları) · [Sınırlar](#sınırlar-ve-sonraki-adımlar) · [Proje rehberi (CLAUDE.md)](CLAUDE.md)

## Sorun

Kışın gece olan bir depremden sonra enkazdan sağ çıkanlar için ikinci tehlike soğuktur. Erzincan'da bir aralık gecesi hava −15 °C, rüzgâr soğuğuyla hissedilen sıcaklık −24 °C olabilir. Elektrik ve doğalgaz kesilir; yaşlılar ve hasarlı binadan çıkamayanlar birkaç saat içinde hipotermi riskine girer.

Arama ekibi yıkılmış bir apartmanın önüne geldiğinde ilk sorusu şudur: içeride kaç kişi olabilir? Gece 03:00'te insanlar uyuyordur. O anki elektrik tüketimi dolu evle boş evi ayırt etmez, nüfus kaydı ise kimin o gece evde olduğunu söylemez. Bu sorunun yanıtı, ekibin ne kadar süre ve kaç kişiyle arayacağını belirler.

Bu bilgi akıllı sayaçlarda ve apartman girişlerindeki kameralarda zaten var. Ama bu veriyi normal günde açmak ciddi bir gizlilik sorunudur: "bu bina şu an boş" bilgisi, yüzler bulanık olsa da kötüye kullanılabilir.

AYAZ bu iki şeyi birbirinden ayırır. Normal günde hiçbir doluluk tahmini dışarı çıkmaz, kamera sayısı kilitli alanda bekler. Afet ilanında görevli kilidi açar. Her okuma kayda geçer ve kilit iki saat sonra kendiliğinden kapanır.

## Nasıl çalışır

1. **Deprem bilgisi.** Kandilli Rasathanesi'nin (KRDAE) son depremler listesi okunur. Demo bölgesini etkileyen olay için yaklaşık bir etki yarıçapı ve etkilenen mahalleler hesaplanır, ardından görevliye **afet ilanı önerisi** sunulur. Kararı görevli verir. Kandilli erken uyarı değildir; olay çözüldükten dakikalar sonra yayınlanır. İnternet yoksa simüle bir olay kullanılır.
2. **Afet ilanı ve kilit.** Görevli ilan verince kilit açılır. Açılış, her okuma ve kapanış SHA-256 zincirli denetim kaydına düşer. Kilit 120 dakika sonra kendiliğinden kapanır.
3. **Akıllı sayaç.** Model, depremden önceki saatlerin tüketiminden her dairenin dolu olma olasılığını tahmin eder. Akşam aktivitesine bakar, deprem anındaki tüketime tek başına güvenmez: uyuyan dolu ev ile boş ev o an aynı görünür. Bina başına kişi ve aktif hane sayısı tek bir sayı olarak değil, **%80 güven aralığıyla** verilir.
4. **Apartman girişi kamerası.** Kamera görüntüyü cihazda anonimleştirir, binaya giren ve çıkan kişileri sayar. Sayı düzenli olarak merkeze gönderilir, ama **kilitli alanda** durur ve sadece afet ilanında açılır. Bina başına yalnızca son sayı tutulur.
5. **Birleşik tahmin.** Sayaç dağılımı ile kamera sayısı olasılıksal olarak birleştirilir. Kameranın hatası, son sıfırlamadan beri geçen kişi sayısıyla büyür. İki kaynak uyuşmazsa birleştirme yapılmaz; ekranda "kamera ve sayaç uyuşmuyor, kontrol edin" uyarısı çıkar. Hiçbir bina sadece kameraya dayanarak aramadan çıkarılmaz.
6. **Yıkık / sağlam bildirimi.** Sistem bina hasarını tahmin etmez; bu bilgi sahadan gelir. Yıkık bildirilen bina listenin en üstüne çıkar ve arama ekibi o binadaki kişi ile aktif hane aralığını görür. Sayaç verisi olmayan bina **gri** görünür ve "veri yok, insan olmadığı anlamına gelmez" notu taşır.
7. **Bağlam.** Arka planda mahalle soğuk riski hesaplanır. Bunun için zemin duyarlılığı (Özşahin ve Eroğlu 2019), rüzgâr soğuğu, yaşlı oranı ve gaz kesintisi kullanılır; sonuç Kritik / Yüksek / Orta kademesidir ve dakika cinsinden süre verilmez. Ayrıca ısınma merkezlerine yönlendirme ve merkez başına günlük ihtiyaç (Sphere El Kitabı 2018) hesaplanır.

Bu adımların hepsi uygulanmış ve yerelde test edilmiştir. Gerçek bir dağıtım şirketi ya da kurumla bağlantı yoktur.

```mermaid
flowchart LR
    K[Kandilli / simüle deprem] --> O{Afet ilanı<br/>önerisi}
    O -->|görevli onaylar| L[Kilit açılır<br/>denetim kaydı]
    S[Sayaç tüketimi<br/>kişi dağılımı] --> L
    AK[Apartman kamerası<br/>kilitli alan] --> L
    L --> BR[Olasılıksal birleştirme<br/>uyuşmazlık uyarısı]
    BR --> B[Bina kişi ve<br/>aktif hane aralıkları]
    Y[Sahadan yıkık / sağlam<br/>bildirimi] --> SIR[Arama sırası:<br/>yıkık bina en üstte]
    B --> SIR
    SIR --> E[Koordinasyon ve<br/>saha ekranı]
    Z[Zemin + hava + yaşlı oranı] -.bağlam.-> R[Mahalle risk, merkez<br/>atama, ihtiyaç]
    R -.-> E
```

**Örnek (simülasyon, tohum 2026).** Simüle demo olayı Erzincan merkezinde 03:00'te M6.8'dir. Etki yarıçapı yaklaşık 30 km'dir ve demo bölgesindeki 7 mahallenin hepsi etkilenir. İnönü'deki 15 daireli B013 binası için sayaç modeli **30–44 kişi** der. Kamera **39** sayar. İki kaynak uyumludur ve birleşik aralık **37–41 kişi, 11–13 aktif hane** olur. Bina yıkık bildirilirse listenin en üstüne çıkar ve arama ekibi bu aralığı görür. Bu rakamlar simülatörün ürettiği veriden gelir ve doğruluk kanıtı değildir; doğruluk aşağıdaki [doğrulama tablosunda](#doğrulama-durumu) ayrıca anlatılır.

## Ekranlar

Arayüz Streamlit ile yazılmıştır ve `streamlit run app/streamlit_app.py` ile açılır.

| Bölüm | Ne gösterir |
|---|---|
| Üst şerit | **Normal gün / DEPREM** anahtarı, senaryo saati ve sıcaklığı, gerekiyorsa "Sentetik veri" etiketi |
| Harita | Açılıp kapanan katmanlar: mahalle riski, bina kişi aralıkları (verisizler gri), merkezler ve doluluk, atama okları |
| Kim nerede? | Bina listesi: sayaç, kamera ve birleşik aralık, kaynak uyumu; kilit kapalıyken boş |
| Risk | Mahalle kademeleri, rüzgâr soğuğu, zemin duyarlılığı |
| Merkezler | Kapasite, doluluk, jeneratör ve bina kontrolü uyarıları |
| Denetim kaydı | Kilidin açılışı, her okuma, kapanış; zincirin sağlam olup olmadığı |
| Kamera | Bulanık canlı görüntü, sayım ve "sunucuya giden veri" (sadece sayılar) |
| Sunum modu | Demoyu 6 adımda sırayla açar |

Harita internetsiz çalışır: altlık repodaki `data/mock/harita.geojson` dosyasından, Leaflet ise `app/static/` klasöründen yüklenir. Açık bir genel demo adresi yoktur. Rol bazlı yeni web arayüzü henüz geliştiriliyor ([tasarım belgesi](docs/ARAYUZ_TASARIMI.md)). Bu arayüzde koordinasyon, saha ekibi, ısınma merkezi ve lojistik için ayrı sayfalar, girişli hesaplar, büyük "Yıkık bildir / Sağlam bildir" düğmeleri ve "Deprem simüle et" düğmesi olacak.

## Mimari

Dört modül birbirinin fonksiyonunu çağırmaz; yalnızca `data/shared/` altındaki JSON dosyaları üzerinden konuşur. Bir dosya yoksa okuyan taraf `data/mock/`'taki sahte örneğe düşer. Bu sayede bir modül çökse bile demo açılır.

| Modül | Yazdığı dosya | Görevi |
|---|---|---|
| `modules/kamera/` (Rol 1) | `data/raw/cache/bina_kamera.json` (kilitli alan, paylaşılmaz) | Apartman girişinde anonim giren-çıkan sayımı, sayım doğruluğu testi, kamera simülatörü |
| `modules/sayac/` (Rol 2) | `binalar.json`, `denetim_kaydi.json`, `bina_durumu.json` | Doluluk modeli, kamera ile olasılıksal birleştirme, kilit, denetim kaydı, yıkık/sağlam bildirimi |
| `app/` (Rol 2) | — | Streamlit arayüzü |
| `modules/toplanma/` (Rol 3) | `deprem.json`, `mahalleler.json`, `merkezler.json`, `atamalar.json` | Kandilli, zemin, bağımlılık grafı (gaz/elektrik/yol), risk, ısınma merkezine atama |
| `modules/simulasyon/` (Rol 4) | sadece `data/raw/sim/` | "Deprem simüle et" akışı ve sayaç simülatörü |
| `modules/lojistik/` (Rol 4) | `ihtiyac.json` | Isınma merkezi başına günlük ihtiyaç |
| `modules/ortak/` (Rol 4) | — | Şemalar, atomik JSON yazma, harita altlığı |

Her dosyanın alanları ve kuralları [CLAUDE.md, Bölüm 4](CLAUDE.md#4-veri-sözleşmeleri-en-önemli-bölüm)'te yazılıdır. Bir alan eklenebilir, ama silinemez ya da yeniden adlandırılamaz. Şemalar `modules/ortak/schemas.py`'de pydantic ile doğrulanır.

### Bir gecenin akışı

```mermaid
sequenceDiagram
    participant G as Görevli
    participant D as Deprem (Kandilli)
    participant K as Kilit + denetim kaydı
    participant S as Sayaç + kamera
    participant A as Arama ekibi
    participant E as Ekran
    D->>G: M6.8, demo bölgesinde: afet ilanı önerisi
    G->>K: Afet ilanı (kim, gerekçe)
    K->>S: Kilit açık (120 dk), kamera sayısı okunur
    S->>K: Birleşik kişi ve aktif hane aralıkları
    K->>E: Okuma kayda geçer, binalar görünür
    A->>K: B013 yıkık (bildirim kayda geçer)
    K->>E: B013 listenin en üstünde: 37–41 kişi
    Note over K: 120 dk sonra kilit kendiliğinden kapanır,<br/>binalar listesi boşalır
```

## Doğrulama durumu

| Katman | Kanıt | Sonuç |
|---|---|---|
| Sözleşmeler ve modüller | `pytest` | 310 test geçti |
| Kod kalitesi ve gizlilik | `ruff check .`, `scripts/gizlilik_kontrol.py`, gitleaks, SonarCloud | Her PR'da CI'da çalışıyor, geçiyor |
| Doluluk modeli, sentetik etiket | `python -m modules.sayac.model` | Makro F1 0,87 (modelin görmediği haneler); dolu evi "boş" sanma %0,47 (eşik 0,3) |
| Doluluk modeli, **gerçek etiket** | ECO veri seti, ETH Zürih, 5 hane, 149 kış gecesi | AUC 0,89, makro F1 0,79. Örnek küçük; kesin doğruluk iddiası değildir |
| Model dayanıklılığı | `python -m modules.sayac.model --dayaniklilik` | Akşamları az aktif hanelerde makro F1 0,73'e düşüyor (bilinen sınır) |
| Kamera ile birleştirme | `pytest` (birleştirme testleri) | Uyumlu durumda aralık daralıyor, uyuşmazlıkta iki aralığın birleşimine dönüyor, küçük binada kamera sayısı yazılmıyor |
| Kamera sayım doğruluğu | `python -m modules.kamera.run --dogruluk` | Ölçüm aracı hazır; sonuç kameraya, açıya ve ışığa bağlı. Simülatörün hata oranları varsayımdır |
| Uçtan uca akış | `python -m modules.simulasyon.calistir --tohum 2026` | Altı adım ~7 sn'de tamamlanıyor; aynı tohum aynı sonucu veriyor |
| İnternetsiz demo | `toplanma --cevrimdisi`, yerel Leaflet, harita altlığı repoda | Tarayıcıda dışarıya istek yok |
| Gerçek kurum verisi | Dağıtım şirketi sayaç verisi, AFAD entegrasyonu | **Yok.** Bu bir prototip |

Model ayrıntıları ve sunumda söylenecek cümleler: [modules/sayac/SUNUM_NOTLARI.md](modules/sayac/SUNUM_NOTLARI.md). Veri kararı: [modules/sayac/VERI_KARARI.md](modules/sayac/VERI_KARARI.md).

## Yerel çalıştırma

Python 3.11 önerilir.

```bash
git clone https://github.com/CikolataliPuding/HackathonGDG.git
cd HackathonGDG
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Tek komutla demo verisi** (deprem → sayaç ve kamera simülatörü → afet ilanı → model → atama → ihtiyaç):

```bash
python -m modules.simulasyon.calistir --tohum 2026
streamlit run app/streamlit_app.py
```

Arayüz açıldığında DEPREM anahtarı afet ilanını ister ve kilidi açar. Bütün simülasyon çıktılarında `meta.sentetik = true` yazar ve arayüzde etiket görünür.

<details>
<summary>Modülleri tek tek çalıştırmak</summary>

```bash
python -m modules.toplanma.kandilli              # Kandilli; ulaşılamazsa simüle olaya düşer
python -m modules.toplanma.kandilli --cevrimdisi # doğrudan simüle M6.8
python -m modules.toplanma.run --cevrimdisi      # zemin, merkezler, risk, atama (OSM'ye gitmeden)
python -m modules.sayac.lcl --indir              # (bir kez, internetle) gerçek Londra kış eğrileri, ~25 MB
python -m modules.sayac.run --afet               # kilidi açar, bina aralıklarını yayınlar
python -m modules.sayac.run --kapat              # kilidi elle kapatır, binaları boşaltır
python -m modules.toplanma.run --cevrimdisi      # sayaçtan gelen nüfusla tekrar
python -m modules.kamera.simulator --goster      # apartman kamera simülatörü (kilitli alana yazar)
python -m modules.kamera.run                     # webcam ile canlı sayım; q çıkış, k kişi kutuları
python -m modules.lojistik.ihtiyac
```

Sıra önemlidir. Sayaç, hasar olasılığını toplanmanın çıktısından okur; toplanma da nüfusu sayaçtan.

</details>

**Demoya temiz başlamak.** Denetim kaydı ayrı bir "çapa" dosyasıyla doğrulanır. Önceki denemelerden kalan kayıtlar "BOZUK" görünmesin diye ikisini birlikte silin:

```bash
rm data/shared/denetim_kaydi.json data/raw/cache/sayac_denetim_capa.json
# PowerShell: Remove-Item data/shared/denetim_kaydi.json, data/raw/cache/sayac_denetim_capa.json
```

> **OpenCV 5'e geçmeyin:** 5.x'te kamera modülünün kullandığı Haar yüz tespiti yok. `requirements.txt` OpenCV'yi 5'in altına sabitler. Daha önce 5.x kurulduysa: `pip install --force-reinstall "opencv-python<5" "opencv-contrib-python<5"`. Kamera modelleri ilk çalıştırmada `data/raw/models/` altına iner, bu yüzden demodan önce bir kez internetle çalıştırın.

### Kontroller

```bash
ruff check .
pytest
python scripts/gizlilik_kontrol.py
```

CI her PR'da bu üçünü, gitleaks sızmış anahtar taramasını ve SonarCloud analizini çalıştırır. Gizlilik kontrolü şunları yakalar: repoya giren görüntü ya da video dosyası, `data/raw/` altından giren dosya, diske kare yazan kod ve "sentetik" etiketi eksik çıktı.

## Senaryo ayarları

Bütün modüller aynı senaryoyu `config.py`'den okur.

| Ayar | Değer |
|---|---|
| Deprem anı | 14 Aralık 2026, 03:00 |
| Hava | −15 °C, rüzgâr 20 km/sa |
| Kilit süresi | 120 dk |
| Güven düzeyi | %80 |
| Zemin duyarlılığı yüksek mahalleler | Atatürk, İnönü, Karaağaç, Kızılay, Yenimahalle (Özşahin ve Eroğlu 2019) |
| Afet ilanı önerisi eşiği | M5.0 ve demo bölgesinde |
| Dolu sayma eşiği | 0,3 (dolu evi "boş" sanmak daha tehlikeli olduğu için 0,5 değil) |
| Gaz / elektrik / yol kesintileri | Senaryo varsayımı, çıktıda `meta.senaryo_kesintileri` ile işaretli |

## Repo haritası

```
.
├── app/                  Streamlit arayüzü, yerel Leaflet (app/static/)
├── modules/
│   ├── ortak/            Şemalar, JSON okuma/yazma, harita altlığı
│   ├── kamera/           Apartman kamerası: gizlilik, sayım, doğruluk testi, simülatör
│   ├── sayac/            Veri, model, kamera ile birleştirme, kilit ve denetim kaydı
│   ├── toplanma/         Kandilli, zemin, OSM merkezleri, bağımlılık grafı, risk, atama
│   ├── lojistik/         İhtiyaç hesabı
│   └── simulasyon/       "Deprem simüle et" akışı, sayaç simülatörü
├── data/
│   ├── mock/             Sahte örnek JSON'lar ve harita altlığı (repoda)
│   ├── shared/           Modül çıktıları (repoda değil)
│   └── raw/              İndirilen veri, modeller, önbellek, kilitli alan (repoda değil)
├── docs/                 Arayüz tasarım belgesi
├── scripts/              CI gizlilik kontrolü
├── taslak/               İlk arayüz taslağı (tek HTML)
├── tests/                pytest
├── config.py             Senaryo sabitleri
└── CLAUDE.md             Proje rehberi, veri sözleşmeleri, değişmez kurallar
```

| Katman | Teknoloji | Sorumluluk |
|---|---|---|
| Arayüz | Streamlit, streamlit-folium, Leaflet | Harita, paneller, afet ilanı, yıkık/sağlam bildirimi, sunum modu |
| Model | scikit-learn, NumPy, pandas | Doluluk olasılığı, bina aralığı simülasyonu, kamera ile olasılıksal birleştirme |
| Mekân | OSMnx, OpenStreetMap | Merkezler, mahalleler, harita altlığı |
| Optimizasyon | PuLP (CBC) | Mesafeyi en aza indiren atama, açgözlü yedekle |
| Kamera | OpenCV, MediaPipe, Ultralytics YOLO | Yüz bulanıklaştırma, kişi takibi, çizgi geçiş sayımı |
| Sözleşme | pydantic | Paylaşılan her JSON'un şema doğrulaması |

## Gizlilik sınırları

- **Normal günde hiçbir doluluk tahmini dışarı çıkmaz.** Sayaç modülü afet ilanı yokken bina listesini boş yayınlar.
- **En küçük birim binadır.** Paylaşılan hiçbir dosyada daire ya da kişi düzeyinde alan yoktur. 4 daireden küçük binada kamera sayısı ayrıca gösterilmez.
- **Her okuma kayda geçer.** Kilit açıkken bina verisini ekranda göstermek denetim kaydına bir okuma düşürür. Kayıt sadece eklenir ve SHA-256 ile zincirlidir. Özensiz silme ya da değiştirme yakalanır, ama zinciri baştan hesaplayan birine karşı tam koruma iddia edilmez.
- **Kilit kendiliğinden kapanır.** 120 dakika sonra bina listesi boşalır.
- **Görüntü cihazdan çıkmaz.** Kamera kareyi bellekte işler, yüzleri her şeyden önce bulanıklaştırır ve dışarıya yalnızca sayıları gönderir.
- **Apartman kamerası kilitli alanda durur.** Bina başına yalnızca son sayı tutulur ve `data/raw/cache/` altında kalır. Bu sayıyı sadece kilit modülü, afet ilanında sayaçla birleştirmek için okur. Yüzlerin bulanık olması yetmez: "bina şu an boş" bilgisi yüzsüz de kötüye kullanılabilir.
- **Isınma merkezinde kamera yok.** Merkezdeki kişi sayısı sahte veriden ya da merkez görevlisinin elle girişinden gelir.
- **Ham veri repoya girmez.** `data/raw/` ve `data/shared/` git dışındadır; CI bunu her PR'da denetler.

## Sınırlar ve sonraki adımlar

AYAZ bir hackathon prototipidir. Sınırları açıkça şunlardır:

- **Veri.** Tüketim eğrileri gerçektir (Low Carbon London). Doluluk etiketleri sentetiktir, demo binaları ise gerçek OSM bina şekillerine oturtulmuş sentetik binalardır. Gerçek bir dağıtım şirketinin verisiyle çalışılmamıştır. Gerçek etiketli sınama 5 hanelik küçük bir örnektir.
- **Simülasyon.** "Deprem simüle et" ile üretilen sayaç ve kamera verileri tohumlu rastgeledir. Simüle "gerçek" sayı ile tahmin arasındaki fark doğruluk kanıtı olarak sunulmaz.
- **Kamera.** Birleştirmedeki kamera hata katsayıları ve simülatörün kaçırma/çift sayma oranları varsayımdır. Gerçek bir apartman girişinde ölçülmemiştir.
- **Zemin.** Zemin katmanı mahalle düzeyinde bir duyarlılık ağırlığıdır, bina hasar tahmini değildir. Sistem hangi binanın yıkıldığını tahmin etmez; bu bilgi sahadan bildirilir.
- **Süre.** Kesin hayatta kalma süresi verilmez, yalnızca risk kademesi verilir.
- **Katsayılar.** Kapasite (tür başına üst sınırlı), yaşlı oranı, kesinti senaryosu, kamera hata oranları ve soba sayısı varsayımdır ve kodda öyle işaretlidir.
- **Kandilli.** Kandilli erken uyarı değildir. Sayfa yalnızca HTTP ile sunulur; biçimi değişirse sistem simüle olaya düşer.

Üretime geçmeden önce gerekenler: dağıtım şirketi ve AFAD ile veri paylaşım protokolü, KVKK hukuki değerlendirmesi, gerçek etiketli daha büyük bir sınama, sahada kamera doğruluk ölçümü ve güvenlik incelemesi.

Yol haritasında şunlar var: rol bazlı mobil uyumlu web arayüzü ([tasarım](docs/ARAYUZ_TASARIMI.md)) ve kar, enkaz ve sıvılaşma riskli yolları atlayan **AGİS soba ve jeneratör dağıtım rotası**. Bir sonraki adım ise **YerNabzı**: uydu radar (Sentinel-1 InSAR) ile zemin hareketini izleyip zemin katmanını güncel tutmak. YerNabzı yapılmış bir iş değil, bir yol haritası maddesidir. Deprem gecesi internetin ilk çöken altyapılardan biri olması da tasarımın merkezindedir: bir merkezin bütün durumu ~100 bayttır ve SMS ya da telsizle iletilebilir.

## Ekip ve hackathon

GDG Erzincan Akıllı Şehir Hackathonu, Aralık 2026. Ekip 4 kişiden oluşuyor; kim ne yaptı: [GOREV_DAGILIMI.md](GOREV_DAGILIMI.md).

| Rol | Alan |
|---|---|
| Rol 1 | Apartman girişi kamerası: KVKK uyumlu sayım, doğruluk testi, kamera simülatörü |
| Rol 2 | Akıllı sayaç: doluluk modeli, kamera ile birleştirme, kilit, denetim kaydı, web arayüzü |
| Rol 3 | Toplanma: Kandilli deprem verisi, zemin, ısınma merkezleri, bağımlılık grafı, risk, atama |
| Rol 4 | Entegrasyon, sayaç simülatörü ve "Deprem simüle et" akışı, ihtiyaç hesabı, sunum |

## Kaynaklar ve atıflar

- Özşahin E, Eroğlu İ (2019). Erzincan kentinde yerel zemin özelliklerinin deprem duyarlılığına etkisi. *Doğal Afetler ve Çevre Dergisi* 5(1):41–57. https://doi.org/10.21324/dacd.428012
- Subaşı Duman E, İkizler S (2014). Assessment of liquefaction potential of Erzincan Province and its vicinity, Turkey. *Natural Hazards* 73(3):1863–1887. https://doi.org/10.1007/s11069-014-1170-z
- Wells DL, Coppersmith KJ (1994). Magnitude, rupture length… *BSSA* 84(4):974–1002 (etki yarıçapı varsayımının esin kaynağı).
- Kleiminger W, Beckel C, Santini S (2015). Household occupancy monitoring using electricity meters. *UbiComp*. ECO veri seti, DOI 10.5905/ethz-1007-35, CC BY 4.0.
- Low Carbon London akıllı sayaç verisi, UK Power Networks, London Datastore, CC BY 4.0.
- Sphere Derneği (2018). *Sphere El Kitabı* (Türkçe): su, gıda, barınma ve battaniye katsayıları.
- Kandilli Rasathanesi ve Deprem Araştırma Enstitüsü (KRDAE), son depremler listesi.
- Harita verisi © OpenStreetMap katkıcıları (ODbL). Leaflet lisansı: [app/static/LEAFLET_LICENSE](app/static/LEAFLET_LICENSE).

Tam kaynak listesi: [CLAUDE.md, Bölüm 11](CLAUDE.md#11-kaynaklar).

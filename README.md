# AYAZ

**Kış gecesi depreminde yıkılan apartmanda kaç kişi olabileceğini söyleyen karar destek sistemi.** AYAZ, bir binadaki kişi sayısını iki kaynaktan tahmin eder: depremden önceki saatlerin akıllı sayaç tüketimi ve apartman girişindeki kameranın anonim sayımı. İki kaynağı olasılıksal olarak birleştirir. Sahadan "yıkık" bildirilen bina listenin en üstüne çıkar ve arama ekibi o binadaki kişi aralığını görür. Bu veriye yalnızca afet ilanı sisteme geldikten sonra, süreli bir kilit ve silinemeyen bir denetim kaydıyla erişilir.

**Hackathon durumu, Aralık 2026:** Uçtan uca akış tek bir dizüstünde **internetsiz** çalışıyor: afet ilanı, sayaç tahmini, kamera sayımı, birleştirme, yıkık/sağlam bildirimi ve arayüz. Donanım olmadığı için sayaç ve apartman kamerası verisi **simülasyondur**. Tüketim eğrileri gerçek Londra akıllı sayaç verisinden alınmıştır, webcam ile canlı sayım ise ayrıca çalışıyor. Sistem canlı bir kurumla bağlantılı değildir ve gerçek bir afette kullanılmamıştır. Rol bazlı yeni web arayüzü henüz tamamlanmadı.

![Deprem görünümü: binalar olası kişi aralığına göre renkli, sağda bir binanın sayaç + kamera birleşik tahmini](docs/gorseller/arayuz-deprem.jpg)
<sub>Deprem görünümü (simülasyon, sentetik veri). Binalar %80 aralığın üst ucuna göre renkli; halkalar sahadan yıkık bildirilen binalar. Sağdaki kartta İnönü'deki 12 daireli binada sayaç 16–32, kamera 29 kişi diyor; birleşik tahmin 27–33 kişi. Uydu görüntüsü: Esri World Imagery · Bina ve yol verisi © OpenStreetMap katkıcıları (ODbL)</sub>

[Nasıl çalışır](#nasıl-çalışır) · [Ekranlar](#ekranlar) · [Mimari](#mimari) · [Doğrulama durumu](#doğrulama-durumu) · [Yerel çalıştırma](#yerel-çalıştırma) · [Gizlilik sınırları](#gizlilik-sınırları) · [Sınırlar](#sınırlar-ve-sonraki-adımlar) · [Proje rehberi (CLAUDE.md)](CLAUDE.md)

## Sorun

Kışın gece olan bir depremden sonra enkazdan sağ çıkanlar için ikinci tehlike soğuktur. Erzincan'da bir aralık gecesi hava −15 °C, rüzgâr soğuğuyla hissedilen sıcaklık −24 °C olabilir. Elektrik ve doğalgaz kesilir; yaşlılar ve hasarlı binadan çıkamayanlar birkaç saat içinde hipotermi riskine girer.

Arama ekibi yıkılmış bir apartmanın önüne geldiğinde ilk sorusu şudur: içeride kaç kişi olabilir? Gece 03:00'te insanlar uyuyordur. O anki elektrik tüketimi dolu evle boş evi ayırt etmez, nüfus kaydı ise kimin o gece evde olduğunu söylemez. Bu sorunun yanıtı, ekibin ne kadar süre ve kaç kişiyle arayacağını belirler.

Bu bilgi akıllı sayaçlarda ve apartman girişlerindeki kameralarda zaten var. Ama bu veriyi normal günde açmak ciddi bir gizlilik sorunudur: "bu bina şu an boş" bilgisi, yüzler bulanık olsa da kötüye kullanılabilir.

AYAZ bu iki şeyi birbirinden ayırır. Normal günde hiçbir doluluk tahmini dışarı çıkmaz, kamera sayısı kilitli alanda bekler. Afet ilanı sisteme geldiği anda kilit açılır. Her okuma kayda geçer ve kilit iki saat sonra kendiliğinden kapanır.

![Normal gün: Erzincan merkez 3B, kilit kapalı, hiçbir binada kişi verisi yok](docs/gorseller/arayuz-normal-gun.jpg)
<sub>Normal gün, kilit kapalı: binalar sadece şekil olarak görünür, hiçbir bina için kişi verisi gösterilmez. Uydu görüntüsü: Esri World Imagery · Bina ve yol verisi © OpenStreetMap katkıcıları (ODbL)</sub>

## Nasıl çalışır

1. **Otomatik afet ilanı.** Kandilli Rasathanesi'nin (KRDAE) bildirdiği deprem eşiği (M5.0) geçip demo bölgesini etkiliyorsa afet ilanı sisteme doğrudan gider ve kilit onay beklemeden açılır. Açılış denetim kaydına `sistem (Kandilli)` olarak, her okuma ve kapanış da SHA-256 zincirli kayda düşer. Kilit 120 dakika sonra kendiliğinden kapanır. Kandilli erken uyarı değildir; olay çözüldükten dakikalar sonra yayınlanır. Kandilli'ye ulaşılamazsa sahte bir deprem otomatik ilan vermez. Demoda olayı **Deprem simüle et** düğmesi üretir.
2. **Akıllı sayaç.** Model, depremden önceki saatlerin tüketiminden her dairenin dolu olma olasılığını tahmin eder. Akşam aktivitesine bakar, deprem anındaki tüketime tek başına güvenmez: uyuyan dolu ev ile boş ev o an aynı görünür. Bina başına kişi ve aktif hane sayısı tek bir sayı olarak değil, **%80 güven aralığıyla** verilir.
3. **Apartman girişi kamerası.** Kamera görüntüyü cihazda anonimleştirir, binaya giren ve çıkan kişileri sayar. Sayı düzenli olarak merkeze gönderilir, ama **kilitli alanda** durur ve sadece afet ilanında açılır. Bina başına yalnızca son sayı tutulur.

   ![Webcam ile canlı sayım, iki an: kişi çizgiyi geçmeden önce sayaç 0, geçtikten sonra giren ve çıkan 1; oklar ekrandaki sayacı ve sunucuya giden JSON alanlarını gösteriyor](docs/gorseller/kamera-canli-sayim.jpg)
   <sub>Webcam ile canlı sayım, iki an. Solda kişi kırmızı çizgiyi henüz geçmemiş: sayaç 0. Sağda çizgiyi geçip dönmüş: giren 1, çıkan 1. Üstteki ok ekrandaki sayacı, alttaki ok sunucuya giden tek veriyi gösteriyor: `iceride`, `giren_toplam`, `cikan_toplam`. Yüzler cihazda bulanıklaştırılır, görüntü kaydedilmez; arka plandaki kişiler README için ayrıca bulanıklaştırıldı. JSON'daki `merkezler` / `M01`, kameranın ilk sürümündeki dosya biçimidir; apartman kamerası aynı sayıları bina başına kilitli alana yazar.</sub>

4. **Birleşik tahmin.** Sayaç dağılımı ile kamera sayısı olasılıksal olarak birleştirilir. Kameranın hatası, son sıfırlamadan beri geçen kişi sayısıyla büyür. İki kaynak uyuşmazsa birleştirme yapılmaz; ekranda "kamera ve sayaç uyuşmuyor, kontrol edin" uyarısı çıkar. Hiçbir bina sadece kameraya dayanarak aramadan çıkarılmaz.
5. **Yıkık / sağlam bildirimi.** Sistem bina hasarını tahmin etmez; bu bilgi sahadan gelir. Yıkık bildirilen bina listenin en üstüne çıkar ve arama ekibi o binadaki kişi ile aktif hane aralığını görür. Sayaç verisi olmayan bina **gri** görünür ve "veri yok, insan olmadığı anlamına gelmez" notu taşır.

Bu adımların hepsi uygulanmış ve yerelde test edilmiştir. Gerçek bir dağıtım şirketi ya da kurumla bağlantı yoktur.

```mermaid
flowchart LR
    K[Kandilli: deprem<br/>M5.0 ve üstü] -->|otomatik afet ilanı| L[Kilit açılır<br/>denetim kaydı]
    S[Sayaç tüketimi<br/>kişi dağılımı] --> L
    AK[Apartman kamerası<br/>kilitli alan] --> L
    L --> BR[Olasılıksal birleştirme<br/>uyuşmazlık uyarısı]
    BR --> B[Bina kişi ve<br/>aktif hane aralıkları]
    Y[Sahadan yıkık / sağlam<br/>bildirimi] --> SIR[Arama sırası:<br/>yıkık bina en üstte]
    B --> SIR
    SIR --> E[Koordinasyon ve<br/>saha ekranı]
```

**Örnek (simülasyon, tohum 2026).** Simüle deprem 03:00'te olur, afet ilanı sisteme gelir ve kilit açılır. İnönü'deki 15 daireli B013 binası için sayaç modeli **30–44 kişi** der. Kamera **39** sayar. İki kaynak uyumludur ve birleşik aralık **37–41 kişi, 11–13 aktif hane** olur. Bina yıkık bildirilirse listenin en üstüne çıkar ve arama ekibi bu aralığı görür. Bu rakamlar simülatörün ürettiği veriden gelir ve doğruluk kanıtı değildir; doğruluk aşağıdaki [doğrulama tablosunda](#doğrulama-durumu) ayrıca anlatılır.

## Ekranlar

**Yeni arayüz (3B harita, tek sayfa).** Bu arayüz `taslak/ayaz_deprem_simulasyonu.html` dosyasında; `python taslak/sunucu.py` ile `http://127.0.0.1:8765` adresinde açılır (PR #69).

| Görünüm | Ne gösterir |
|---|---|
| Normal gün (3B) | Uydu görüntüsü ve arazi üstünde binalar. Kilit kapalı; binanın üstüne gelince sadece tür ve adres görünür |
| Deprem | Harita 2B'ye geçer, binalar olası kişi aralığının üst ucuna göre renklenir (0–5, 6–15, 16–30, 31–60, 60+). Verisiz bina gri |
| Bina kartı | Kişi ve aktif hane aralığı (%80), sayaç verisinin yaşı, kamera sayımı, kaynak uyumu, adres, "Yıkık bildir / Sağlam bildir" |
| Öncelik | Yıkık bildirilen binalar en üstte; sahadan gelen bildirimleri AFAD doğrular |
| Denetim kaydı | Kilidin açılışı, her okuma ve bildirim |
| Üst şerit | Saat, hava, kilit durumu ve kapanış saati, Kandilli bağlantısı, "Simülasyon · sentetik veri" etiketi, sokak arama, "Deprem simüle et" |

Kişi, sayaç, kamera ve saha verileri bu sayfada tohumlu simülasyondur. Uydu görüntüsü, arazi ve sokak adı fontları internetten gelir; internet yoksa sayfa OSM yol ve binalarıyla açılır.

## Mimari

Dört modül birbirinin fonksiyonunu çağırmaz; yalnızca `data/shared/` altındaki JSON dosyaları üzerinden konuşur. Bir dosya yoksa okuyan taraf `data/mock/`'taki sahte örneğe düşer. Bu sayede bir modül çökse bile demo açılır.

| Modül | Yazdığı dosya | Görevi |
|---|---|---|
| `modules/kamera/` (Rol 1) | `data/raw/cache/bina_kamera.json` (kilitli alan, paylaşılmaz) | Apartman girişinde anonim giren-çıkan sayımı, sayım doğruluğu testi, kamera simülatörü |
| `modules/sayac/` (Rol 2) | `binalar.json`, `denetim_kaydi.json`, `bina_durumu.json` | Doluluk modeli, kamera ile olasılıksal birleştirme, kilit, denetim kaydı, yıkık/sağlam bildirimi |
| `taslak/` | — | 3B tek sayfa arayüz (MapLibre) ve canlı Kandilli için yerel sunucu (`sunucu.py`) |
| `modules/simulasyon/` (Rol 4) | sadece `data/raw/sim/` | "Deprem simüle et" akışı ve sayaç simülatörü |
| `modules/ortak/` (Rol 4) | — | Şemalar, atomik JSON yazma, harita altlığı |

Her dosyanın alanları ve kuralları [CLAUDE.md, Bölüm 4](CLAUDE.md#4-veri-sözleşmeleri-en-önemli-bölüm)'te yazılıdır. Bir alan eklenebilir, ama silinemez ya da yeniden adlandırılamaz. Şemalar `modules/ortak/schemas.py`'de pydantic ile doğrulanır.

### Bir gecenin akışı

```mermaid
sequenceDiagram
    participant AI as Kandilli
    participant K as Kilit + denetim kaydı
    participant S as Sayaç + kamera
    participant A as Arama ekibi
    participant E as Ekran
    AI->>K: M6.8, demo bölgesinde: otomatik afet ilanı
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
| Uçtan uca akış | `python -m modules.simulasyon.calistir --tohum 2026` | ~7 sn'de tamamlanıyor; aynı tohum aynı sonucu veriyor |
| İnternetsiz demo | MapLibre ve OSM bina/yol verisi sayfanın içinde | Uydu, arazi ve sokak adı fontları internetten gelir; internet yoksa sayfa OSM yol ve binalarıyla açılır |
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

**Tek komutla demo verisi** (sayaç ve kamera simülatörü → afet ilanı → sayaç modeli ve kamera ile birleştirme):

```bash
python -m modules.simulasyon.calistir --tohum 2026
python taslak/sunucu.py            # arayüz: http://127.0.0.1:8765
```

`calistir` akışın Python tarafını (sayaç modeli, kamera ile birleştirme, kilit, denetim kaydı) `data/shared/` altına yazar. Arayüz kişi, sayaç, kamera ve saha verisini tarayıcıda aynı mantıkla tohumlu simüle eder ve "Deprem simüle et" düğmesiyle çalışır; `sunucu.py` ona canlı Kandilli verisini verir. Bütün simülasyon çıktılarında `meta.sentetik = true` yazar ve arayüzde etiket görünür.

<details>
<summary>Modülleri tek tek çalıştırmak</summary>

```bash
python -m modules.sayac.lcl --indir              # (bir kez, internetle) gerçek Londra kış eğrileri, ~25 MB
python -m modules.kamera.simulator --goster      # apartman kamera simülatörü (kilitli alana yazar)
python -m modules.sayac.run --afet               # afet ilanı: kilidi açar, birleşik bina aralıklarını yayınlar
python -m modules.sayac.run --kapat              # kilidi elle kapatır, binaları boşaltır
python -m modules.kamera.run                     # webcam ile canlı sayım; q çıkış, k kişi kutuları
```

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
| Kilit süresi | 120 dk |
| Güven düzeyi | %80 |
| Dolu sayma eşiği | 0,3 (dolu evi "boş" sanmak daha tehlikeli olduğu için 0,5 değil) |
| Küçük bina eşiği | 4 daireden küçük binada kamera sayısı ayrıca gösterilmez |
| Simülasyon tohumu | 2026 (aynı tohum aynı sonucu verir) |

## Repo haritası

```
.
├── modules/
│   ├── ortak/            Şemalar, JSON okuma/yazma, harita altlığı
│   ├── kamera/           Apartman kamerası: gizlilik, sayım, doğruluk testi, simülatör
│   ├── sayac/            Veri, model, kamera ile birleştirme, kilit ve denetim kaydı
│   └── simulasyon/       "Deprem simüle et" akışı, sayaç simülatörü
├── data/
│   ├── mock/             Sahte örnek JSON'lar ve harita altlığı (repoda)
│   ├── shared/           Modül çıktıları (repoda değil)
│   └── raw/              İndirilen veri, modeller, önbellek, kilitli alan (repoda değil)
├── docs/                 README görselleri
├── scripts/              CI gizlilik kontrolü
├── taslak/               Arayüz: 3B tek sayfa (MapLibre), yerel sunucu, OSM verisi üretici
├── tests/                pytest
├── config.py             Senaryo sabitleri
└── CLAUDE.md             Proje rehberi, veri sözleşmeleri, değişmez kurallar
```

| Katman | Teknoloji | Sorumluluk |
|---|---|---|
| Arayüz | MapLibre GL JS, OpenStreetMap, Esri uydu görüntüsü | 3B harita, bina kartı, öncelik listesi, yıkık/sağlam bildirimi, denetim kaydı |
| Model | scikit-learn, NumPy, pandas | Doluluk olasılığı, bina aralığı simülasyonu, kamera ile olasılıksal birleştirme |
| Harita | OpenStreetMap | Bina şekilleri ve harita altlığı |
| Kamera | OpenCV, MediaPipe, Ultralytics YOLO | Yüz bulanıklaştırma, kişi takibi, çizgi geçiş sayımı |
| Sözleşme | pydantic | Paylaşılan her JSON'un şema doğrulaması |

## Gizlilik sınırları

- **Normal günde hiçbir doluluk tahmini dışarı çıkmaz.** Sayaç modülü afet ilanı yokken bina listesini boş yayınlar. Kilidi açabilen tek şey afet ilanıdır.
- **En küçük birim binadır.** Paylaşılan hiçbir dosyada daire ya da kişi düzeyinde alan yoktur. 4 daireden küçük binada kamera sayısı ayrıca gösterilmez.
- **Her okuma kayda geçer.** Kilit açıkken bina verisini ekranda göstermek denetim kaydına bir okuma düşürür. Kayıt sadece eklenir ve SHA-256 ile zincirlidir. Özensiz silme ya da değiştirme yakalanır, ama zinciri baştan hesaplayan birine karşı tam koruma iddia edilmez.
- **Kilit kendiliğinden kapanır.** 120 dakika sonra bina listesi boşalır.
- **Görüntü cihazdan çıkmaz.** Kamera kareyi bellekte işler, yüzleri her şeyden önce bulanıklaştırır ve dışarıya yalnızca sayıları gönderir.
- **Apartman kamerası kilitli alanda durur.** Bina başına yalnızca son sayı tutulur ve `data/raw/cache/` altında kalır. Bu sayıyı sadece kilit modülü, afet ilanında sayaçla birleştirmek için okur. Yüzlerin bulanık olması yetmez: "bina şu an boş" bilgisi yüzsüz de kötüye kullanılabilir.
- **Ham veri repoya girmez.** `data/raw/` ve `data/shared/` git dışındadır; CI bunu her PR'da denetler.

## Sınırlar ve sonraki adımlar

AYAZ bir hackathon prototipidir. Sınırları açıkça şunlardır:

- **Veri.** Tüketim eğrileri gerçektir (Low Carbon London). Doluluk etiketleri sentetiktir, demo binaları ise gerçek OSM bina şekillerine oturtulmuş sentetik binalardır. Gerçek bir dağıtım şirketinin verisiyle çalışılmamıştır. Gerçek etiketli sınama 5 hanelik küçük bir örnektir.
- **Simülasyon.** "Deprem simüle et" ile üretilen sayaç ve kamera verileri tohumlu rastgeledir. Simüle "gerçek" sayı ile tahmin arasındaki fark doğruluk kanıtı olarak sunulmaz.
- **Kamera.** Birleştirmedeki kamera hata katsayıları ve simülatörün kaçırma/çift sayma oranları varsayımdır. Gerçek bir apartman girişinde ölçülmemiştir.
- **Hasar.** Sistem hangi binanın yıkıldığını tahmin etmez; bu bilgi sahadan bildirilir.
- **Kesinlik.** Kesin kişi sayısı verilmez, her zaman aralık verilir.
- **Afet ilanı.** İlan Kandilli eşiğinden otomatik verilir; resmi bir kurum kararıyla bağlantılı değildir. Eşik ve etki yarıçapı varsayımdır.

Üretime geçmeden önce gerekenler: dağıtım şirketi ve AFAD ile veri paylaşım protokolü, resmi afet ilanı ile bağlantı, KVKK hukuki değerlendirmesi, gerçek etiketli daha büyük bir sınama, sahada kamera doğruluk ölçümü ve güvenlik incelemesi.

## Ekip ve hackathon

GDG Erzincan Akıllı Şehir Hackathonu, Aralık 2026. Ekip 4 kişiden oluşuyor; kim ne yaptı: [GOREV_DAGILIMI.md](GOREV_DAGILIMI.md).

| Rol | Alan |
|---|---|
| Rol 1 | Apartman girişi kamerası: KVKK uyumlu sayım, doğruluk testi, kamera simülatörü |
| Rol 2 | Akıllı sayaç: doluluk modeli, kamera ile birleştirme, kilit, denetim kaydı, web arayüzü |
| Rol 3 | Deprem senaryosu ve demo verisinin harita konumları |
| Rol 4 | Entegrasyon, sayaç simülatörü ve "Deprem simüle et" akışı, sunum |

## Kaynaklar ve atıflar

- Kleiminger W, Beckel C, Santini S (2015). Household occupancy monitoring using electricity meters. *UbiComp*. ECO veri seti, DOI 10.5905/ethz-1007-35, CC BY 4.0.
- Schaffer M ve ark. (2025). AAU doluluk veri seti, Zenodo 10.5281/zenodo.15180141, CC BY 4.0.
- Low Carbon London akıllı sayaç verisi, UK Power Networks, London Datastore, CC BY 4.0.
- Kandilli Rasathanesi ve Deprem Araştırma Enstitüsü (KRDAE), son depremler listesi.
- Harita verisi © OpenStreetMap katkıcıları (ODbL). Uydu görüntüsü (yeni arayüz ve README görselleri): Esri World Imagery. MapLibre lisansı: [taslak/vendor/MAPLIBRE_LICENSE.txt](taslak/vendor/MAPLIBRE_LICENSE.txt).

Tam kaynak listesi: [CLAUDE.md, Bölüm 11](CLAUDE.md#11-kaynaklar).

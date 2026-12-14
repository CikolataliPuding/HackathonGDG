# AYAZ: Kış Depremi İçin Hayatta Kalma Planlama Sistemi

GDG Erzincan Akıllı Şehir Hackathonu, Aralık 2026.

Kışın gece olan bir depremden sonra insanların soğuktan ölmesini önlemek için karar destek sistemi: zemin duyarlılığına göre hasar senaryosu, akıllı sayaçtan güven aralıklı bina doluluk tahmini (gizliliği koruyan acil durum kilidiyle), mahalle bazında soğuk riski, ısınma merkezlerine yönlendirme ve merkez doluluğunu anonim sayan kamera.

- Proje rehberi ve veri sözleşmeleri: [`CLAUDE.md`](CLAUDE.md)
- Kim ne yapıyor: [`GOREV_DAGILIMI.md`](GOREV_DAGILIMI.md)

## Kurulum

Python 3.11 önerilir.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

> **OpenCV 5'e geçmeyin (#8):** OpenCV 5.x'te kamera modülünün kullandığı Haar yüz tespiti yok ve bulanıklaştırma çöküyor. `requirements.txt` hem `opencv-python` hem `opencv-contrib-python` paketini (mediapipe bunu kendisi çekiyor) 5'in altına sabitliyor. Ortamınızda daha önce 5.x kurulduysa:
>
> ```bash
> pip install --force-reinstall "opencv-python<5" "opencv-contrib-python<5"
> python -c "import cv2; print(cv2.__version__)"   # 4.x görünmeli
> ```

Kamera için model dosyaları `data/raw/models/` altına iner (repoya girmez); demodan önce bir kez internetle çalıştırın.

## Çalıştırma

Modüller birbirini sadece `data/shared/` altındaki JSON'lar üzerinden görür; bir dosya yoksa arayüz `data/mock/`'taki sahte örneğe düşer. Sıra önemli: sayaç, mahallelerin hasar olasılığını toplanmanın çıktısından okur; toplanma da nüfusu sayaçtan.

```bash
# 1) Toplanma: zemin, ısınma merkezleri, risk, atama (OSM'ye gitmeden)
python -m modules.toplanma.run --cevrimdisi

# 2a) (İsteğe bağlı, bir kez, internetle) gerçek Londra kış tüketim eğrileri (~25 MB, data/raw/lcl/).
#     Yoksa sayaç sentetik tüketimle çalışır. Model her durumda sentetik etiketle eğitilir.
python -m modules.sayac.lcl --indir

# 2) Sayaç: normal günde binalar boş yayınlanır (gizlilik).
#    Afet ilanı kilidi açar, bina aralıklarını yayınlar ve hemen döner; kilit 120 dk sonra
#    kendiliğinden kapanır (arka plandaki izleyici binalar.json'ı boşaltır,
#    günlüğü data/raw/cache/sayac_izleyici.log).
python -m modules.sayac.run --afet
python -m modules.sayac.run --afet --izleyicisiz  # arka plan izleyicisi olmadan (arayüz açıksa süre dolunca yine boşalır)
python -m modules.sayac.run --kapat               # kilidi elle kapat, binaları boşalt
python -m modules.sayac.run --sifirla             # demo öncesi temiz denetim kaydı (eski kayıt ve çapası data/raw/arsiv/'e taşınır)

# 3) Toplanma tekrar: sayaçtan gelen binalarla
python -m modules.toplanma.run --cevrimdisi

# 4) Kamera: webcam açar, yüzleri cihazda bulanıklaştırır, merkez_doluluk.json'a 3 sn'de bir sadece sayıları yazar
python -m modules.kamera.run                      # varsayılan merkez M01, dikey çizgi, kamera 0
python -m modules.kamera.run --merkez M01 --cizgi yatay --kamera 1
#    q: çıkış, k: kişi kutularını aç/kapat. Program yeniden başlarsa sayım sıfırdan başlar.

# 5) Arayüz (repo kökünden: .streamlit/config.toml yerel Leaflet'i ve temayı açar)
streamlit run app/streamlit_app.py
#    DEPREM anahtarı afet ilanı ister (kim / gerekçe) ve kilidi açar; kapatınca kilit kapanır.
#    "Sunum modu" demo adımlarını sırayla açar. Kartlar ve harita 5 sn'de bir kendiliğinden yenilenir.
#    Harita internetsiz çalışır: altlık data/*/harita.geojson, Leaflet app/static/'ten gelir.
```

### Demoya temiz başlamak

Denetim kaydı ayrı bir dosyadaki "çapa" ile doğrulanır. Önceki denemelerden kalan kayıtlar demoda karışmasın ya da "BOZUK" görünmesin diye ikisini **birlikte** silin:

```bash
rm data/shared/denetim_kaydi.json data/raw/cache/sayac_denetim_capa.json
# PowerShell: Remove-Item data/shared/denetim_kaydi.json, data/raw/cache/sayac_denetim_capa.json
python -m modules.sayac.run --kapat               # kilit açık kaldıysa kapat
```

### Harita altlığı (internetsiz)

Arayüz sokak haritasını internetten çekmez; `data/mock/harita.geojson`'daki yolları, binaları ve mahalle adlarını çizer (© OpenStreetMap katkıcıları). Bölgeyi değiştirmek ya da veriyi yenilemek için (internet gerekir):

```bash
python -m modules.ortak.harita_verisi --yenile --mock
```

Not: Harita kütüphanesi (Leaflet) hâlâ CDN'den yükleniyor; tamamen internetsiz demo için yerel kopyası gerekiyor (#20).

### Kontroller

```bash
ruff check .
pytest
python scripts/gizlilik_kontrol.py
```

CI her PR'da bu üçünü ve sızmış anahtar taramasını çalıştırır.

## Yapı

```
app/                 Streamlit arayüzü
modules/ortak/       Şemalar, JSON yardımcıları, harita altlığı (Rol 4)
modules/kamera/      KVKK uyumlu giriş/çıkış sayımı (Rol 1)
modules/sayac/       Akıllı sayaç doluluk tahmini, acil durum kilidi, denetim kaydı (Rol 2)
modules/toplanma/    Zemin, merkezler, risk, atama (Rol 3)
modules/lojistik/    Ek iş: AGİS rotası
scripts/             CI yardımcıları (gizlilik kontrolü)
taslak/              Arayüz tasarım taslağı (tek HTML dosyası, tarayıcıda açılır)
data/mock/           Sahte örnek JSON'lar ve harita altlığı (repoda)
data/shared/         Modül çıktıları (repoda değil)
data/raw/            İndirilen veri setleri, modeller, önbellek (repoda değil)
config.py            Senaryo sabitleri
```

Bütün sayılar sentetik veri üzerindedir; arayüz bunu "Sentetik veri" etiketiyle gösterir.

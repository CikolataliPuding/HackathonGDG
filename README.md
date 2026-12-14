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

## Çalıştırma

```bash
# Modüller (her biri data/shared/ altına yazar)
python -m modules.sayac.run
python -m modules.toplanma.run
python -m modules.kamera.run     # webcam açar

# Arayüz (data/shared/ yoksa data/mock/'tan okur)
streamlit run app/streamlit_app.py

# Sözleşme testleri
pytest
```

## Yapı

```
app/                 Streamlit arayüzü (Rol 4)
modules/ortak/       Şemalar ve JSON yardımcıları (Rol 4)
modules/kamera/      KVKK uyumlu giriş/çıkış sayımı (Rol 1)
modules/sayac/       Akıllı sayaç doluluk tahmini, kilit, denetim kaydı (Rol 2)
modules/toplanma/    Zemin, merkezler, risk, atama (Rol 3)
modules/lojistik/    Ek iş: AGİS rotası
data/mock/           Sahte örnek JSON'lar (repoda)
data/shared/         Modül çıktıları (repoda değil)
data/raw/            İndirilen veri setleri (repoda değil)
config.py            Senaryo sabitleri
```

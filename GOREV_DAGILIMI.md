# AYAZ — Görev Dağılımı

Arkadaşlar, repo iskeletini kurdum. Herkes kendi klasöründe, kendi dalında çalışıyor; birbirimizi sadece `data/shared/` altındaki JSON'lar üzerinden görüyoruz. Ayrıntılar `CLAUDE.md`'de, burası kimin ne yapacağının kısa listesi.

> **Altın kural:** JSON alanlarını silmiyoruz, adını değiştirmiyoruz. Alan eklemek serbest. Bir şey değişecekse önce bana yazın; `schemas.py`, `data/mock/` ve `CLAUDE.md`'yi aynı committe güncelleriz.

## Hazır olanlar (Rol 4, ben)

- Klasör yapısı, `.gitignore`, `requirements.txt`, `config.py`
- `modules/ortak/io.py`: `yaz_json()` (atomik yazar), `oku_json()` (önce `shared`, yoksa `mock`)
- `modules/ortak/schemas.py`: her dosyanın pydantic şeması + `dogrula(ad, veri)`
- `data/mock/`: altı dosyanın hepsi için sahte örnek (+ `binalar_normal_gun.json`)
- Her modülde geçici `run.py`: sahte dosyayı `data/shared/`'a kopyalıyor. Kendi kodunuzla değiştirin.
- `app/streamlit_app.py`: ilk çalışan arayüz (harita, katmanlar, sekmeler)
- `tests/test_sozlesmeler.py`: sözleşme testleri (`pytest`)

Çıktınızı yazmadan önce şunu çağırırsanız sözleşmeyi bozup bozmadığınızı hemen görürsünüz:

```python
from modules.ortak.io import yaz_json, meta
from modules.ortak.schemas import dogrula

veri = {"meta": meta("rol2", sentetik=True, afet_ilani=True), "binalar": [...]}
dogrula("binalar.json", veri)
yaz_json("binalar.json", veri)
```

---

## Rol 1 — Kamera · dal: `rol1-kamera` · klasör: `modules/kamera/`

**Çıktı:** `data/shared/merkez_doluluk.json`

- [ ] Webcam'den kare al, 640 px genişliğe küçült
- [ ] MediaPipe ile yüzleri bul, **her şeyden önce** bulanıklaştır
- [ ] YOLO (küçük model) ya da MediaPipe ile kişi tespiti + takip
- [ ] Sanal çizgi: yukarıdan aşağı = giren, tersi = çıkan
- [ ] Birkaç saniyede bir `merkez_doluluk.json` yaz (varsayılan `M01`)
- [ ] Demo görünümü: solda bulanık görüntü + sayaç, sağda sunucuya giden JSON
- [ ] Bonus: bulanık karede yüz tanıma başarı oranı (sunuma girer)

**Yapma:** kareyi diske yazma, ağa gönderme.

## Rol 2 — Akıllı sayaç · dal: `rol2-sayac` · klasör: `modules/sayac/`

**Çıktı:** `data/shared/binalar.json`, `data/shared/denetim_kaydi.json`
**Okur:** `mahalleler.json` (`hasar_olasiligi` binaya kopyalanır)

- [ ] **13:15'e kadar** veri kararı: IDEAL / ECO mu, etiketli sentetik mi? `meta.sentetik` buna göre
- [ ] `veri.py`: veri seti yükleme ya da sentetik üretim (`data/raw/` altına)
- [ ] `model.py`: taban yük, aktif kullanım, özellikler, sınıflandırıcı → `p_dolu`
- [ ] Gece tuzağı: deprem anındaki tüketimi tek başına özellik yapma
- [ ] Bina toplamı: simülasyonla %80 aralık → `kisi_min`, `kisi_max`
- [ ] Doğruluk ve F1 (sunuma girecek tek sayı)
- [ ] `kilit.py`: `afet_ilan_et()`, `binalari_oku()`, `KILIT_SURESI_DK` sonra otomatik kapanma
- [ ] Denetim kaydına sadece ekleme
- [ ] **Yeni — "Veri yoksa gri":** Sayaç verisi olmayan binaları `binalar` yerine `verisiz_binalar` listesine yaz (kişi tahmini yok, 0 da değil). Sentetik veride birkaç binayı bilerek verisiz bırak. Örnek: `data/mock/binalar.json`

**Yapma:** afet ilanı yokken bina yazma, daire düzeyinde alan, tek kesin kişi sayısı.

## Rol 3 — Toplanma · dal: `rol3-toplanma` · klasör: `modules/toplanma/`

**Çıktı:** `data/shared/mahalleler.json`, `merkezler.json`, `atamalar.json`
**Okur:** `merkez_doluluk.json`

- [ ] **13:15'e kadar** `zemin.py`: duyarlılık + `hasar_olasiligi`
- [ ] `merkezler.py`: OSMnx ile okul / cami / spor salonu, kapasite varsayımları yorumda; internet yoksa mock
- [ ] `risk.py`: rüzgâr soğuğu (standart formül), yaşlı oranı (kaynak yorumda), kademe eşikleri
- [ ] `atama.py`: önce Kritik, açgözlü en yakın merkez, %90 dolulukta yönlendirme + `uyarilar`
- [ ] `binalar.json` içindeki `verisiz_binalar`'ı 0 kişi sayma; verisiz bina olan mahalle için `uyarilar`'a mesaj ekle
- [ ] Zaman kalırsa PuLP sürümü

**Not:** Mock `mahalleler.json`'a haritada gösterebilmek için mahalle başına `lat`/`lon` (merkez noktası) ekledim. Zorunlu değil ama yazarsanız arayüz mahalleyi ve atama oklarını çizebiliyor.

**Yapma:** dakika cinsinden süre alanı, zemin katmanını "bina hasar tahmini" diye sunmak.

## Rol 4 — Entegrasyon, arayüz, sunum · dal: `rol4-arayuz` · ben

- [x] İskelet, ortak kod, mock dosyalar, ilk arayüz
- [ ] Otomatik yenileme
- [ ] Haritada merkez doluluk çubukları, mahalle poligonları (Rol 3'ten gelirse)
- [ ] "Normal gün" ↔ "DEPREM" geçişinin demoda temiz görünmesi
- [ ] Dalları `main`'e birleştirme, 18:00 entegrasyon kontrolü
- [ ] Sunum: 3 dk demo akışı, vizyon slaytı (YerNabzı = yol haritası), jüri soruları
- [ ] Takılan olursa destek

## Ek işler (sadece 18:00 kontrolü geçilirse)

- AGİS rotası (`modules/lojistik/`): soba/jeneratör dağıtımı, kar/enkaz/sıvılaşma riskli yolları atlama. Varsayılan Rol 1 ve Rol 3; bitiren alır.

---

## Takvim

| Saat | Olması gereken |
|---|---|
| 12:45 | Sözleşmeler kesin, `data/mock/` dolu ✅ |
| 13:15 | Rol 2 veri kararını verdi; Rol 3 zemin katmanını bitirdi |
| 15:30 | Her modül kendi JSON'unu üretiyor |
| 18:00 | Entegrasyon tamam, ana özellikler donduruldu |
| 19:30 | Kod dondu, sadece cila ve hata düzeltme |
| 20:00–21:30 | Sunum + en az iki tam prova |

## Git düzeni

- Kendi dalınızda küçük ve sık commit: `[rol2] taban yük hesabı eklendi`
- `main`'e ben birleştiriyorum. 18:00'den sonra sadece çalıştığı doğrulanmış değişiklik, 19:30'dan sonra sadece hata düzeltme.
- `data/raw/`, `data/shared/`, video ve görüntü dosyaları repoya girmez.
- Her PR'da CI çalışıyor: lint (`ruff`), sözleşme testleri (`pytest`), gizlilik kontrolü (`python scripts/gizlilik_kontrol.py`) ve sızmış anahtar taraması. Kırmızıysa birleştirmiyorum; push etmeden önce ilk üçünü kendinizde çalıştırın.
- Paket kurulamıyorsa bir saatten fazla uğraşmayın, bana yazın, mock'la devam edin.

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


## Güncel durum (14 Aralık, öğleden sonra)

| Rol | `main`'de | Açık PR | Açık issue'lar |
|---|---|---|---|
| Rol 1 · Kamera | Tamamı (#3) | — | #8 OpenCV 5, #9 merkez kimliği |
| Rol 2 · Sayaç + Arayüz | Tamamı (#5, #24) | — | #26 veri yaşı; arayüz: #16, #17, #19, #20 |
| Rol 3 · Toplanma | Geçici iskelet | #2 (nüfus hatası #12 bekleniyor) | #12, #13, #14, #15, #9, #27 bağımlılık grafı (Rol 4 ile) |
| Rol 4 · Entegrasyon | İskelet, CI, "Veri yoksa gri", taslak, harita altlığı (#25) | — | #18 tek komutla demo, #21 belgeler, #22 sunum, #8 OpenCV sabitleme, #27 (Rol 3 ile) |

Bütün issue'lar: https://github.com/CikolataliPuding/HackathonGDG/issues — başlıklarında rol yazıyor.

> **Arayüz Rol 2'de:** `app/` ve arayüzle ilgili bütün işler (#16 DEPREM düğmesi, #17 otomatik yenileme, #19 komuta merkezi yerleşimi, #20 Leaflet'in yerel kopyası) Rol 2'ye geçti. Ben `modules/ortak/` (harita altlığı dahil), entegrasyon, belgeler ve sunumda kalıyorum. Arayüzde korunması gerekenler: harita oluşturan `tiles=None` + `altlik_ekle(harita)` satırları, kilit süresi dolunca binaları gizleyen kısım ve okumaları denetim kaydına yazan `bina_okumasini_kaydet` (oturum başına bir kez).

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

_`main`'de (#3): kare alma, yüz ve baş bölgesi bulanıklaştırma, YOLO + ByteTrack sayımı (dikey çizgi, soldan sağa giren), demo görünümü, `merkez_doluluk.json` yazımı (`python -m modules.kamera.run --merkez M01`), testler. Kalan: #8, #9; program yeniden başlayınca sayım sıfırdan başlıyor._

**Yapma:** kareyi diske yazma, ağa gönderme.

## Rol 2 — Akıllı sayaç · dal: `rol2-sayac` · klasör: `modules/sayac/`

**Çıktı:** `data/shared/binalar.json`, `data/shared/denetim_kaydi.json`
**Okur:** `mahalleler.json` (`hasar_olasiligi` binaya kopyalanır)

- [x] **13:15'e kadar** veri kararı: etiketli sentetik (`modules/sayac/VERI_KARARI.md`)
- [x] `veri.py`: sentetik üretim (`data/raw/` altına)
- [x] `model.py`: taban yük, aktif kullanım, özellikler, sınıflandırıcı → `p_dolu`
- [x] Gece tuzağı: deprem anındaki tüketimi tek başına özellik yapma
- [x] Bina toplamı: simülasyonla %80 aralık → `kisi_min`, `kisi_max`
- [x] Doğruluk ve F1 (makro F1 0,87; sadece 03:00 tüketimi 0,44)
- [x] `kilit.py`: `afet_ilan_et()`, `binalari_oku()`, `KILIT_SURESI_DK` sonra otomatik kapanma
- [x] Denetim kaydına sadece ekleme (sha256 zinciri)
- [x] #10 kilit kapanınca `binalar.json` boşalsın (`--afet` artık açık kalıp izliyor; hemen çıkmak için `--beklemeden`)
- [x] #11 denetim kaydına çapa, sunum notu düzeltildi
- [ ] #26 Veri yaşı ve durumu: `binalar.json`'a `veri_yasi_dk` ve `veri_durumu` (ana akış, ~20 dk)
- [ ] Arayüz: #16 DEPREM düğmesi, #17 otomatik yenileme, #19 komuta merkezi yerleşimi, #20 Leaflet'in yerel kopyası
- [x] **Yeni — "Veri yoksa gri":** Sayaç verisi olmayan binaları `binalar` yerine `verisiz_binalar` listesine yaz (kişi tahmini yok, 0 da değil). Sentetik veride birkaç binayı bilerek verisiz bırak. Örnek: `data/mock/binalar.json`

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

_PR #2'de tamamlananlar: zemin, OSM merkezleri ve mahalle sınırları, rüzgâr soğuğu ve risk, açgözlü ve PuLP atama, "Veri yoksa gri" uyarıları. Kalan: #12 (birleştirmeden önce), #13, #14, #15, #9._

**Not:** Mock `mahalleler.json`'da mahalle başına `lat`/`lon` var; artık OSM'deki gerçek mahalle konumları. Yazarsanız arayüz mahalleyi ve atama oklarını gerçek haritada doğru yere çizer.

**Yapma:** dakika cinsinden süre alanı, zemin katmanını "bina hasar tahmini" diye sunmak.

## Rol 4 — Entegrasyon, arayüz, sunum · dal: `rol4-arayuz` · ben

- [x] İskelet, ortak kod, mock dosyalar, ilk arayüz
- [x] CI (ruff, pytest, gizlilik kontrolü, gitleaks), SonarCloud bulguları
- [x] "Veri yoksa gri", kilit süresine uyan arayüz, bina okumalarının denetim kaydına düşmesi
- [x] Arayüz taslağı (`taslak/`) ve harita altlığı (`modules/ortak/harita*.py`, `data/mock/harita.geojson`)
- [ ] #18 Demo tek komutla başlasın
- [ ] #21 Belgeler (README ve CLAUDE.md güncellendi; Rol 1/3 alanları PR'lar birleşince, proje dokümanı PDF'i eksik)
- [ ] #22 Sunum: 3 dk demo akışı, vizyon slaytı (YerNabzı = yol haritası), jüri soruları
- [ ] Dalları `main`'e birleştirme, 18:00 entegrasyon kontrolü
- [ ] Takılan olursa destek

- [ ] #27 Bağımlılık grafı (Rol 3 ile, 15:30–18:00)

Arayüzle ilgili her şey (#16, #17, #19, #20) Rol 2'ye geçti.

## AfetMesh'ten eklenenler

| Parça | AYAZ'a nasıl girer | Kim, ne zaman | Süre | Issue |
|---|---|---|---|---|
| "Veri yoksa gri" | Sayaç verisi olmayan bina haritada gri; "veri yok, insan olmadığı anlamına gelmez" | Rol 4, ana akış | 15 dk | ✅ `main`'de |
| Veri yaşı ve durumu | `binalar.json`'a `veri_yasi_dk`, `veri_durumu` (güncel / eski / yok); "Bu tahmin 40 dakika önceki veriye dayanıyor" | Rol 2, ana akış | 20 dk | #26 |
| Bağımlılık grafı | Gaz, elektrik, yol kesintisinin zincirleme etkisi; merkezlere `elektrik_var`, `jenerator_gerekli` | Rol 3 ya da Rol 4, 15:30–18:00 | 45 dk | #27 |
| AGİS dinamik rotası | Maliyet = süre + sıvılaşma riski + yoğunluk; kapalı yollar graftan çıkar; `rotalar.json` | Ek iş, 18:00 sonrası | 60–90 dk | #23 |

## Ek işler (sadece 18:00 kontrolü geçilirse)

- #23 AGİS dinamik rotası (`modules/lojistik/`): soba/jeneratör dağıtımı, maliyet = süre + sıvılaşma riski + yoğunluk, kapalı yollar graftan çıkar. Girdisi #27. Varsayılan Rol 1 ve Rol 3; bitiren alır.

---

## Takvim

| Saat | Olması gereken |
|---|---|
| 12:45 | Sözleşmeler kesin, `data/mock/` dolu ✅ |
| 13:15 | Rol 2 veri kararını verdi; Rol 3 zemin katmanını bitirdi ✅ |
| 15:30 | Her modül kendi JSON'unu üretiyor (Rol 2 ✅; Rol 1 #7, Rol 3 PR #2 bekliyor) |
| 18:00 | Entegrasyon tamam, ana özellikler donduruldu |
| 19:30 | Kod dondu, sadece cila ve hata düzeltme |
| 20:00–21:30 | Sunum + en az iki tam prova |

## Git düzeni

- Kendi dalınızda küçük ve sık commit: `[rol2] taban yük hesabı eklendi`
- `main`'e ben birleştiriyorum. 18:00'den sonra sadece çalıştığı doğrulanmış değişiklik, 19:30'dan sonra sadece hata düzeltme.
- `data/raw/`, `data/shared/`, video ve görüntü dosyaları repoya girmez.
- Her PR'da CI çalışıyor: lint (`ruff`), sözleşme testleri (`pytest`), gizlilik kontrolü (`python scripts/gizlilik_kontrol.py`) ve sızmış anahtar taraması. Kırmızıysa birleştirmiyorum; push etmeden önce ilk üçünü kendinizde çalıştırın.
- Paket kurulamıyorsa bir saatten fazla uğraşmayın, bana yazın, mock'la devam edin.

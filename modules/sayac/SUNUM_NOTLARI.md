# Rol 2 — Sunum notları (akıllı sayaç)

> Bütün sayılar **sentetik veri** üzerindedir (bkz. `VERI_KARARI.md`). Sunumda böyle söylenir.
> Kaynak: `python -m modules.sayac.model` (tohum 42), ayrıntı `data/raw/cache/sayac_metrikler.json`.

## Sunuma girecek tek sayı

**Makro F1 = 0.87** (dolu/boş ayrımı, modelin hiç görmediği hanelerde).
Sadece "dolu" sınıfının F1'i 0.95; ama evlerin çoğu dolu olduğu için bu sayı şişkin.
Makro F1 boş evleri bulmayı da ölçtüğü için dürüst olan budur.

## Veri: ne gerçek, ne sentetik?

- Demodaki binaların tüketimi **gerçek**: Londra'daki akıllı sayaç verisinden (Low Carbon London, 5.567 hane,
  CC BY 4.0) 127 hanenin kış gecelerinden alınmış 28 günlük eğriler, sentetik dairelere atanmış.
- Etiket (evde kimse var mı?) **sentetik**: gerçek veri setinde böyle bir bilgi yok. Doğruluk sayısı
  (makro F1 0,87) etiketli sentetik veride ölçüldü; gerçek Londra verisinde doğruluk iddia edilmez.
- Söylenecek cümle: *"Model gerçek Londra sayaç eğrileri üzerinde çalışıyor; doğruluğu etiketli sentetik veride
  ölçtük. Gerçek etiketli 5 İsviçre hanesinde (ECO) de sınadık: AUC 0,89."*

## Gerçek etiketli veride sınama (ECO, ETH Zürih)

Model **sadece sentetik veriyle** eğitildi, sonra hiç görmediği 5 gerçek İsviçre hanesinin kış gecelerinde
(Kasım 2012–Ocak 2013, 149 gece, 14'ünde ev boş) gerçek doluluk etiketiyle sınandı:

| | Bizim model | Sadece 03:00 tüketimi | "Herkes evde" |
|---|---|---|---|
| Ayırt etme gücü (AUC) | **0,89** | 0,68 | 0,50 |
| Makro F1 | **0,79** | | ~0,48 |
| Doğruluk | 0,91 | | 0,91 |

- Gece tuzağı gerçek veride de var: 03:00 tüketimi tek başına zayıf (AUC 0,68).
- Doğruluk yanıltıcı: evlerin %91'i dolu olduğu için "herkes evde" demek de %91 doğru. Bu yüzden AUC ve makro F1.
- Sınır: 5 hane, 14 boş gece; küçük bir örnek. Uyku ayrıca işaretlenmemiş. "Gerçek veride işe yarıyor" diyebiliriz,
  "kesin doğruluk şu" diyemeyiz.
- Kaynak: Kleiminger, Beckel, Santini (2015), UbiComp; veri DOI 10.5905/ethz-1007-35, CC BY 4.0.

İkinci, küçük örnek: **AAU (Aalborg Üniversitesi, Danimarka)**, saatlik elektrik + günlükle toplanmış saatlik doluluk,
6 ev, 53 gece (10 boş). AUC 1,0, makro F1 0,83 (eşik 0,3'te 0,94); sadece 03:00 tüketimi AUC 0,89.
**Dikkat:** örnek çok küçük, dönem bahar–yaz ve boş gecelerin çoğu muhtemelen günlerce süren yokluk (tatil); bu
durumda ayırt etmek kolay. Asıl gerçek sınama kıştaki ECO'dur. Kaynak: Schaffer ve ark. (2025), Zenodo
10.5281/zenodo.15180141, CC BY 4.0. DRED (TU Delft, 1 ev) bugün erişilemedi, eklenmedi.

## Hangi hata daha tehlikeli? (#39)

Dolu evi "boş" sanmak tehlikeli (o bina arama sırasında geri düşer); boş evi "dolu" sanmak sadece fazladan
arama. Bu yüzden eşik 0,5 değil **0,3** (`config.DOLU_ESIGI`), sadece test haneleriyle seçildi:

| Eşik (test haneleri, 2.374 gece) | Dolu evi "boş" sanma | Boş evi "dolu" sanma | Makro F1 |
|---|---|---|---|
| 0,5 | 27 (%1,42) | 154 | 0,867 |
| **0,3** | **9 (%0,47)** | 195 | 0,841 |
| 0,15 | 9 (%0,47) | 198 | 0,838 |
| "Herkes evde" | 0 | 476 (hepsi) | 0,444 |
| Gerçek veri, ECO, eşik 0,3 (149 gece) | 4 / 135 (%3) | 3 / 14 | 0,866 |

- Söylenecek cümle: *"Model hiçbir binayı aramadan çıkarmaz, sadece arama sırasını belirler."* Eşik sadece raporlama
  içindir; bina kişi aralığı olasılıktan simüle edilir.
- Sınır: gerçek veride (ECO) tehlikeli hata sentetiktekinden yüksek (%3'e karşı %0,5); örnek küçük (5 hane).

## Kendi verimizin dışında: dayanıklılık (#40)

Varsayılan ayarlarda eğitilen model, **yeniden ayarlanmadan** farklı ayarlarla üretilmiş verilerde
(`python -m modules.sayac.model --dayaniklilik`):

| Senaryo | Makro F1 | AUC | Dolu evi "boş" sanma (eşik 0,3) | Aralık kapsama (hedef %80) |
|---|---|---|---|---|
| Farklı tohum, aynı ayarlar | 0,885 | 0,951 | %0,7 | %80 |
| Uyku 2 saat geç | 0,897 | 0,984 | %0,2 | %79 |
| Uyku 1 saat erken | 0,865 | 0,918 | %0,9 | %94 |
| Deprem gecesi tatil %20 (%8 yerine) | 0,894 | 0,950 | %0,6 | %78 |
| Akşam aktivitesi yarıya, taban gürültülü | **0,727** | 0,895 | %0,2 | %89 |

- En büyük düşüş: akşamları az aktif (ör. yaşlı) hanelerde F1 0,73'e iniyor. Model akşam aktivitesine dayandığı için
  beklenen bir sınır; ayırt etme gücü (AUC 0,90) yine de korunuyor.
- Tatil oranı artınca aralık kapsaması %78'e iniyor (hedefin biraz altında).

## Harita

Binalar uydurma noktalar değil: her sentetik bina, kendi mahallesindeki **gerçek bir OSM bina şekline** oturtuldu
(büyük apartman büyük tabana). Adlar, daire sayıları ve kişiler sentetik; konumlar gerçek binalar.

## Gece tuzağı (en güçlü hikâye)

| Yaklaşım | Makro F1 |
|---|---|
| Sadece deprem anındaki (03:00) tüketime bakmak | **0.44** (yazı-turadan kötü) |
| Bizim model: önceki akşamın davranışı | **0.87** |

Söylenecek cümle: *"Gece 3'te uyuyan dolu ev ile boş ev sayaçta aynı görünür: ikisinde de
sadece buzdolabı çalışır. Biz o ana değil, önceki akşama bakıyoruz: ışık yandı mı, ocak açıldı mı,
bugün evin normal gününe benziyor mu?"*

## Model seçimi

| Model | Makro F1 | Brier (olasılık kalitesi, düşük iyi) |
|---|---|---|
| Lojistik regresyon | 0.84 | 0.073 |
| Random forest (200 ağaç, derinlik 6) | **0.87** | **0.062** |

3 farklı sentetik veri tohumunda da RF önde (+0.03 makro F1), seçilen model RF.
Seçim kodda otomatik: RF anlamlı biçimde iyi değilse daha basit model kalır.

## Kişi aralığı

- Bina başına %80 güven aralığı: 2.000 simülasyon (her daire dolu mu? x kaç kişi?).
- Gerçek sayının aralığın içinde kalma oranı: **%84–92** (hedef %80). Aralıklar bilerek biraz
  geniş: arama-kurtarmada insanı kaçırmak, fazladan aramaktan daha kötü.
- Tek bir kesin sayı asla verilmez.

## Gizlilik (jüri sorusu: "Bu bir gözetim sistemi değil mi?")

1. Normal günde hiçbir tahmin dışarı çıkmaz: `binalar` listesi boş.
2. Sadece afet ilanıyla açılan kilit, 120 dakika sonra kendiliğinden kapanır.
3. Kilit açıkken her okuma kim / ne zaman / neden olarak kaydedilir; reddedilen okuma da kaydedilir.
   Süre dolunca paylaşılan bina dosyası kendiliğinden boşaltılır.
4. Kayıttaki değişiklik fark edilir: her kayıt bir öncekinin özetini (sha256) taşır, son özet de
   ayrı bir dosyada ("çapa") tutulur. Her yeni kayıttan önce ikisi karşılaştırılır; bir kayıt
   silinmiş ya da değiştirilmişse önce kalıcı bir "kurcalama tespit" kaydı düşülür ve bu sonraki
   yazmalarla kaybolmaz. **Sınır:** çapa şimdilik aynı bilgisayarda; iki dosyayı birden silen ya da
   değiştiren biri bunu gizleyebilir. Tam koruma için son özet ayrıca, örneğin ayrı bir sunucuda
   saklanmalı. Jüriye bundan fazlası söylenmez.
5. En küçük birim bina. Daire ya da kişi düzeyinde hiçbir şey paylaşılmaz.

## "Sayaç verisi gerçek zamanlı mı?" (jüri sorusu, #26)

Hayır, ve arayüz bunu saklamıyor: her binanın yanında "40 dk önceki veri" yazar. Akıllı sayaçlar
veriyi gecikmeyle iletir; 60 dakikadan eski veriye dayanan binalar turuncu kenarlıkla ayrı
işaretlenir (sentetik veride 36 binanın 6'sı). Model deprem gecesini sadece o ana kadar gelmiş
veriyle tahmin eder. Bu verinin yaşıdır, hayatta kalma süresi değildir.

## "Veri yoksa gri"

Sayaç verisi olmayan bina (4/40) haritadan düşmez, 0 kişi sayılmaz; gri gösterilir:
"Veri yok, insan olmadığı anlamına gelmez." Nedeni de yazılır: sayaç yok / arızalı / abonelik yok.

## Dürüst sınırlar (sorulursa)

- Veri sentetik; gerçek sayaç verisiyle (ör. IDEAL, 255 hane) yeniden eğitilmesi gerekir.
- Hane büyüklüğü bilinmiyor, dağılımdan çekiliyor; gerçek kullanımda nüfus kaydı ortalamaları kullanılır.
- Isıtma elektrikliyse gece tüketimi daha bilgilendirici olabilir; senaryomuzda ısınma doğalgazla.

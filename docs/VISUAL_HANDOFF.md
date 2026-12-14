# AYAZ görsel katman devri

## Claude Code için entegrasyon

Yerel taban `origin/rol2-web` kaydı `c5e66f1`. GitHub güncelliği ağ kısıtı yüzünden doğrulanamadı. Birleştirmeden önce güncel rol2-web ile özellikle harita.js farkını kontrol et. Bu dal ana HTML, uygulama, stil, sunucu ve veri dosyalarını değiştirmez.

1. Görsel dalın commit’ini entegrasyon dalına al. `app/web/harita.js` yanında `gorsel.css`, `vendor/gsap.min.js` ve lisans bildirimini birlikte taşı.
2. Mevcut MapLibre → harita.js → uygulama.js sırasını koru. CSS ve GSAP yerel olarak harita.js tarafından yüklenir. HTML eklemesi gerekmez. GSAP hazır değilse MapLibre flyTo devreye girer.
3. Kökten `python -m app.web_sunucu` çalıştır. [Yerel ekran](http://127.0.0.1:8600/) açıldığında kilit kapalıyken yalnız yol, mahalle ve ilgili bölümün toplu verileri görünür. Demo ortamında afet ilan et, Kim nerede bölümünde bina seç, Isınma bölümüne geç, ardından kilidi kapat. Gerçek bir afet ilanı gerekmez.
4. Kamera kararını mevcut gözlemci ve `AyazHarita.bolumeGec` verir. Tekerlek sayfayı kaydırır. Harita düğmeleri, sürükleme ve çift tık ile elle gezilebilir. Veri yenilemeleri kamerayı hareket ettirmez. Azaltılmış hareket tercihi uçuşu, yörüngeyi, dalgayı ve yön parçacıklarını kapatır.
5. Mevcut beş fonksiyonun imzası korunur. Yeni API isteği yok. Kapalı kilit, kapanan özet ya da süre sonu özel kaynağı ve açılır kutuyu temizler. Ağ hatasında üst panelin de eski kişisel verileri kaldırması uygulama.js sahibinin sorumluluğundadır.

## Veri ve yorum

- Yerel OSM örneği 1.242 bina poligonu, 535 yol ve 13 mahalle noktası içerir. Kapsam kısmi. Bina yüksekliği ayak izi alanından temsili hesaplanır. Yakındaki poligona bağlama yaklaşık eşleştirmedir. Eşleşmeyen kayıt altıgen işaretle gösterilir. Bina kimliği doğrulanmış adres sayılmaz.
- Dolu bölüm kişi aralığının alt sınırını, yarı saydam kabuk üst sınırını kodlar. Gri veri yok anlamına gelir. Bu durum insan olmadığı anlamına gelmez. Senaryo halkaları idari sınır veya fiziksel etki tahmini değildir.
- Isınma çizgileri mahalle ile atanan merkezi bağlar. Saha güzergâhı ya da araç takibi yoktur. Merkez etiketleri doluluk yüzdesini gösterir. Gaz kesintisi mor kesikli çizgidir.
- Mevcut veride sayısal arazi modeli, kat sayısı, ortofoto veya fotogrametri yok. Harita düz zeminde çalışır. Ağ erişimi olmadan dış sağlayıcı kapsamı ve kullanım hakları doğrulanamadı. Uydu, dağ, araç, termal ve akustik katmanlar üretilmedi. Yeni bir ölçüm akışı olmadan bunları canlı gibi gösterme.
- GSAP 3.15.0 paket arşivi yerel npm önbelleğindeki SHA-512 ile doğrulandı. Dağıtılan gsap.min.js SHA-256 değeri `92BB9A96476F983D212A2BC4F54C889039C1696DD4461D40A736860938570FBB`. Lisans bağlantısı vendor/GSAP_LICENSE.txt içindedir.

## Ayrı Remotion sunumu

`app/web/gorsel/video` dizininde yeni kurulumda ağ erişimi olan bir ortamda `npm install` ve `npm run build` çalıştır. Bu worktree içinde derleme hazır. Çevrimdışı demoya dist/player.js çıktısını da götür. dist ve node_modules Git'e eklenmez. [Oynatıcı](http://127.0.0.1:8600/gorsel/video/index.html) ayrı açılır. Sunum 600 kare, 30 fps, 1600 × 900. Elle başlar. Zaman çubuğu, duraklatma ve tam ekran Player üzerinden yönetilir. Yol geometrisi ve örnek atamalar derleme anında alınır. Canlı bina API'si kullanılmaz. Değişiklik sonrası yeniden derle. Dağıtım öncesinde Remotion lisans koşullarını değerlendir.

## Doğrulama

Playwright Chromium ile 1440 × 900 ve 1920 × 1080 boyutlarında ekran görüntüleri incelendi. Proje HTML/JS/CSS dosyaları, sunucunun ozet() çıktısı ve mock veriler Playwright istek yakalama ile sağlandı. Giriş, zemin, bina, ısınma, kapatmada popup temizliği, azaltılmış hareket ve normal kamera geçişi denendi. Remotion oynat/duraklat ve süre ilerlemesi kontrol edildi. JS hatası görülmedi. Yazılımsal WebGL ekran okuma uyarıları verdi. Yerel TCP erişimi engellendiği için gerçek HTTP bağlantısı, yazan API uçları, fiziksel GPU üzerinde 30 fps ve uçtan uca saha akışı doğrulanmadı.

## 3B arazi ön izlemesi

AYAZ.cmd bağımsız sunucuyu 8618 portunda açar. #arazi sahnesi ön izlemeye özeldir. Alternatif olarak video derlemesinden sonra gorsel dizininde python offline.py ile arazi.html üretilebilir. HTML içindeki temel harita çevrimdışıdır. Arazi için ilk açılışta ağ gerekir.

Ön izleme, arazi seçildiğinde AWS Terrain Tiles (Terrarium) ve EOX Sentinel-2 2016–17 katmanlarını tarayıcıdan ister. Yalnızca karo koordinatları kullanılır. Cache API varsa indirilen karolar yerelde saklanır. Çevrimdışı kapsam garanti edilmez. Dikey ölçek 1× iken doğal oranlar amaçlanır. Daha yüksek değerler görsel abartıdır. İki kaynak da alınamazsa düz yol katmanına dönülür. Sağlayıcı atıfları sayfanın altında kalmalıdır. Operasyon uygulamasında bu dış istekler başlatılmaz.

Playwright ile sabit kodlanmış bir test karosunda arazi motoru, yön, eğim, ölçek, uydu seçimi ve bina ekranına dönüş denendi. Bağlantı hatası ayrıca sınandı. Gerçek Erzincan karolarına bu ortamdan ulaşılamadı.

### Türkiye → Erzincan uçuşu

Arazi ekranında Türkiye, Ova ve Erzincan düğmeleri hazır kamera açılarını açar. Uçuş geniş plandan şehre iner. Azaltılmış hareket etkinse doğrudan şehre geçilir. Beyaz halka Erzincan merkezini işaretler. Kilit açıkken görünür olan turkuaz altıgenler, OSM örneğindeki bina poligonlarının köşe ortalamalarını 75 metre kenarlı hücrelerde sayar. Renk eşikleri 1, 3, 7 ve 14 bina izidir. Boş alanlarda veri eksik olabilir. Bu katman hasarı veya insan sayısını ölçmez. Uydu ve arazi erişimi için internet ya da önceden yüklenmiş karolar gerekir.

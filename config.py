"""Senaryo sabitleri. Bütün modüller buradan okur; sabitleri modüllere gömmeyin."""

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
# Atamada merkezin bulunduğu bölgenin zemin duyarlılığı cezası (#38): maliyet = mesafe × (1 + ceza).
# VARSAYIM: bina dayanıklılığı verisi yok; zemin duyarlılığı yüksek bölgedeki merkez hasar görmüş olabilir,
# bu yüzden son tercih olur ama elenmez. "Depreme dayanıklı bölge" değil, "zemin duyarlılığı düşük bölge" denir.
ZEMIN_CEZASI = {"yuksek": 0.5, "orta": 0.2, "dusuk": 0.0}

# Merkez doluluk eşiği: bunu geçen merkeze yeni gelen yönlendirilmez (atama + arayüz)
MERKEZ_DOLULUK_ESIGI = 0.90

# Demoda webcam'in temsil ettiği ısınma merkezinin kimliği (issue #9). Kamera (Rol 1) bu kimliği sayar;
# toplanma (Rol 3) seçilen binaya (modules/toplanma/sabitler.KAMERA_MERKEZI_ADI) her zaman bu kimliği verir.
KAMERA_MERKEZ_ID = "M01"

# Arayüz yenileme aralığı (saniye)
ARAYUZ_YENILEME_SN = 5

# Harita altlığı (modules/ortak/harita_verisi.py): demo bölgesi, (güney, batı, kuzey, doğu)
HARITA_SINIRI = (39.738, 39.476, 39.762, 39.508)

# Sayaç verisinin yaşı (#26): son okuma deprem anından bu kadar dakikadan eskiyse "eski".
# Bu verinin yaşıdır, hayatta kalma süresi DEĞİLDİR (5.2.1 mahalle risk kademesi içindir).
VERI_ESKI_ESIK_DK = 60

# Bağımlılık grafı senaryosu (issue #27, modules/toplanma/bagimlilik.py).
# GERÇEK KESİNTİ VERİSİ DEĞİL: demo için senaryo varsayımı; çıktıda ve sunumda "senaryo" diye anılır.
# Gaz: sismik vanaların sarsıntının en şiddetli olduğu (zemin duyarlılığı yüksek) mahallelerde kapandığı varsayılır.
GAZ_KESIK_MAHALLELER = list(YUKSEK_DUYARLI_MAHALLELER)
# Yenimahalle (#41): kameranın saydığı 27 Mayıs İlkokulu burada. Senaryoda elektriği kesik ki demo, kameranın
# saydığı merkezin jeneratör ihtiyacını da göstersin (eski sahte M01'in senaryodaki rolü korunur).
ELEKTRIK_KESIK_MAHALLELER = ["Kızılay", "Atatürk", "Yenimahalle"]
ERISIMI_KAPALI_MERKEZLER = ["M03"]          # merkeze giden yol enkaz ya da kar nedeniyle kapalı
ELEKTRIGE_BAGIMLI_ISITMA = ["okul", "cami", "spor_salonu"]   # kalorifer pompası/kombisi elektrikle çalışır
GAZ_KESIK_RISK_EK = 0.10                    # gaz yoksa mahalle risk puanına eklenir (ısınma yok etkisi)

# Doluluk eşiği (#39): p_dolu bunun altındaysa hane "boş olabilir" sayılır (sadece raporlama;
# bina kişi aralığı olasılıktan simüle edilir, hiçbir bina aramadan çıkarılmaz).
# Seçim sadece test haneleriyle (2.374 gece, 1.898 dolu): eşik 0,5'te dolu evi "boş" sanma 27 (%1,42),
# 0,3'te 9 (%0,47), 0,1'de 5 (%0,26); makro F1 0,867 / 0,841 / 0,826. Tehlikeli hatayı %0,5'in altına
# indiren en yüksek eşik 0,3.
DOLU_ESIGI = 0.3

# Kandilli'den deprem verisi (#48, modules/toplanma/kandilli.py). Kandilli erken uyarı DEĞİLDİR: olay tespit
# edilip çözüldükten sonra (dakikalar içinde) yayınlanır; AYAZ için müdahale tetikleyicisidir.
# Adres ve biçim 14 Aralık 2026'da kontrol edildi: <pre> içinde sabit sütunlu metin tablo, windows-1254,
# sütunlar "Tarih Saat Enlem(N) Boylam(E) Derinlik(km) MD ML Mw Yer Çözüm Niteliği", boş büyüklük "-.-".
# Sayfa yalnızca HTTP ile sunuluyor (14 Aralık 2026: https:// bağlantısı açılmıyor). Çekilen veri kamuya açık
# deprem listesi; giden istekte kişisel veri yok, gelen yanıt sadece okunur ve şemayla doğrulanır.
KANDILLI_URL = "http://www.koeri.boun.edu.tr/scripts/lst0.asp"  # NOSONAR python:S5332, gerekçe yukarıda
KANDILLI_ZAMAN_ASIMI_SN = 10
DEPREM_ALARM_ESIGI = 5.0          # bu büyüklük ve üstü + demo bölgesini etkiliyorsa afet ilanı ÖNERİSİ
# Etki yarıçapı (YAKLAŞIK, VARSAYIM): Wells & Coppersmith (1994) yüzey kırığı uzunluğu bağıntısından esinli
# log10(km) = A + B·M; küçük depremlerde alt sınır. M6.8 -> ~30 km. Hasar ya da şiddet haritası değildir.
ETKI_YARICAPI_A = -3.22
ETKI_YARICAPI_B = 0.69
ETKI_YARICAPI_MIN_KM = 10.0

# İhtiyaç hesabı (modules/lojistik/ihtiyac.py): merkezdeki kişi sayısı × kişi başı ihtiyaç.
# Kaynak: Sphere El Kitabı 2018, Türkçe baskı (docs/Sphere-Handbook-2018-Turkish.pdf; sayfalar PDF sayfasıdır).
IHTIYAC_KISI_BASI = {
    "su_litre_gun": 15,         # Sphere s.130: "Kişi başına günlük minimum 15 litre" (içme + evsel hijyen)
    "gida_kcal_gun": 2100,      # Sphere s.225: "kişi başı günlük 2,100 kCal"
    "kapali_alan_m2": 4.5,      # Sphere s.286: asgari 3,5 m²; soğuk iklim / kentsel ortamda 4,5–5,5 m² -> alt sınır
    # Sphere s.291: en az 1; "soğuk iklimlerde ilave battaniye gereklidir" -> 1 + 1 (ilave sayısı varsayım)
    "battaniye_adet": 2,
}
IHTIYAC_KISI_BASINA_SOBA = 25   # VARSAYIM: Sphere'de sayı yok (s.292 sadece genel termal konfor)
IHTIYAC_KATSAYILARI_DOGRULANDI = True   # su, gıda, kapalı alan el kitabından doğrulandı (14 Aralık)
IHTIYAC_VARSAYIMLAR = ["battaniye_adet: ilave battaniye sayısı (1) ekip varsayımı", "kisi_basina_soba: ekip varsayımı"]
# Apartman kapsamı (14 Aralık, mentor): giriş kamerası + sayaç birleşimi (CLAUDE.md 4.10, 5.1.7–8, 7.2.1, 7.5)
KAMERA_GONDERIM_SN = 60          # kamera sayımı merkeze bu aralıkla yazılır (kilitli alan)
KUCUK_BINA_DAIRE_ESIGI = 4       # bundan az daireli binada kamera sayısı ayrı gösterilmez
KAMERA_HATA_SIGMA0 = 1.0         # VARSAYIM: ölçüm yoksa kamera sayımının taban standart sapması (kişi)
KAMERA_BIRIKME_K = 0.02          # VARSAYIM: sıfırlamadan beri her geçiş başına eklenen varyans
KAYNAK_TUTARSIZ_ESIGI = 0.01     # birleşimde etkin ağırlık bundan küçükse "tutarsiz"
SIM_TOHUM = 2026                 # "Deprem simüle et" varsayılan tohumu (tekrarlanabilir)
SIM_KAMERALI_BINA_ORANI = 0.6    # simülasyonda girişinde kamera olan bina oranı
# VARSAYIM (#61): kamera simülatörünün gürültüsü. Tek kişilik webcam denemesine dayanır, ölçülmüş oran değil;
# #51'deki kontrollü denemeyle (en az 30 giriş, 30 çıkış) güncellenmeli. Duyarlılık: gerçek geçişin sayılma
# olasılığı (1 - kaçırılan). Kesinlik: sayımların gerçek olan payı (1 - çift/fazladan sayılan).
SIM_KAMERA_DUYARLILIK = 0.95
SIM_KAMERA_KESINLIK = 0.97

IHTIYAC_KAYNAK = ("Sphere El Kitabı 2018 (Türkçe): su s.130, gıda s.225, yaşam alanı s.286 (soğuk iklim), "
                  "battaniye s.291; soba ve ilave battaniye ekip varsayımı")

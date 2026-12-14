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
ELEKTRIK_KESIK_MAHALLELER = ["Kızılay", "Atatürk"]
ERISIMI_KAPALI_MERKEZLER = ["M03"]          # merkeze giden yol enkaz ya da kar nedeniyle kapalı
ELEKTRIGE_BAGIMLI_ISITMA = ["okul", "cami", "spor_salonu"]   # kalorifer pompası/kombisi elektrikle çalışır
GAZ_KESIK_RISK_EK = 0.10                    # gaz yoksa mahalle risk puanına eklenir (ısınma yok etkisi)

# Doluluk eşiği (#39): p_dolu bunun altındaysa hane "boş olabilir" sayılır (sadece raporlama;
# bina kişi aralığı olasılıktan simüle edilir, hiçbir bina aramadan çıkarılmaz).
# Seçim sadece test haneleriyle (2.374 gece, 1.898 dolu): eşik 0,5'te dolu evi "boş" sanma 27 (%1,42),
# 0,3'te 9 (%0,47), 0,1'de 5 (%0,26); makro F1 0,867 / 0,841 / 0,826. Tehlikeli hatayı %0,5'in altına
# indiren en yüksek eşik 0,3.
DOLU_ESIGI = 0.3

# İhtiyaç hesabı (modules/lojistik/ihtiyac.py): merkezdeki kişi sayısı × kişi başı ihtiyaç.
# DOĞRULANMADI: su, gıda ve kapalı alan değerleri Sphere El Kitabı (2018) asgari standartlarından
# hatırlanan değerlerdir; el kitabından kontrol edilmeden kesin diye sunulmaz. Battaniye, soba ve
# jeneratör kuralları ekip varsayımıdır. Kontrol edildiğinde IHTIYAC_KATSAYILARI_DOGRULANDI = True yapılır.
IHTIYAC_KISI_BASI = {
    "su_litre_gun": 15,         # içme + temel hijyen (Sphere'e göre olduğu düşünülen asgari)
    "gida_kcal_gun": 2100,      # ortalama enerji ihtiyacı (Sphere'e göre olduğu düşünülen)
    "kapali_alan_m2": 3.5,      # kişi başı kapalı yaşam alanı (Sphere'e göre olduğu düşünülen asgari)
    "battaniye_adet": 2,        # VARSAYIM: kış gecesi, ısıtma yokken kişi başı iki battaniye
}
IHTIYAC_KISI_BASINA_SOBA = 25   # VARSAYIM: bir soba yaklaşık bu kadar kişilik alanı ısıtır
IHTIYAC_KATSAYILARI_DOGRULANDI = False
IHTIYAC_KAYNAK = "Sphere El Kitabı 2018 (su, gıda, kapalı alan; doğrulanmadı) + ekip varsayımı (battaniye, soba)"

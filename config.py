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

# Merkez doluluk eşiği: bunu geçen merkeze yeni gelen yönlendirilmez (atama + arayüz)
MERKEZ_DOLULUK_ESIGI = 0.90

# Demoda webcam'in temsil ettiği ısınma merkezinin kimliği (issue #9). Kamera (Rol 1) bu kimliği sayar;
# toplanma (Rol 3) seçilen binaya (modules/toplanma/sabitler.KAMERA_MERKEZI_ADI) her zaman bu kimliği verir.
KAMERA_MERKEZ_ID = "M01"

# Arayüz yenileme aralığı (saniye)
ARAYUZ_YENILEME_SN = 5

# Harita altlığı (modules/ortak/harita_verisi.py): demo bölgesi, (güney, batı, kuzey, doğu)
HARITA_SINIRI = (39.738, 39.476, 39.762, 39.508)

"""Rol 3'e özgü varsayımlar. Senaryo sabitleri (hava, deprem saati, zemin ağırlıkları) config.py'de.

Buradaki her sayı kaba bir varsayımdır; sunumda "varsayım" diye anılmalı.
Rol 4 isterse bunları config.py'ye taşıyabilir.
"""

import config

# --- OSM arama alanı -----------------------------------------------------------
ARAMA_YARICAPI_M = 4000          # Erzincan merkezinden bu yarıçapta mahalle ve merkez aranır
EN_FAZLA_MERKEZ = 25             # Harita okunur kalsın diye merkeze en yakın N merkez tutulur

# --- Kameranın temsil ettiği merkez (issue #9) --------------------------------
# Kamera (Rol 1) varsayılan olarak KAMERA_MERKEZ_ID'yi sayar. OSM modunda kimlikler uzaklık sırasına
# göre verildiği için M01 başka binaya denk gelebiliyordu. Buraya demoda kameranın temsil edeceği
# binanın OSM adı (ya da adının bir parçası) yazılırsa o bina HER ZAMAN bu kimliği alır, diğerleri
# M02'den başlar. None ise eski davranış: merkeze en yakın bina M01.
KAMERA_MERKEZ_ID = config.KAMERA_MERKEZ_ID
# Ekip kararı (14 Aralık): Yenimahalle'deki (Kritik) Mehmet A.E.-27 Mayıs İlkokulu, kapasite 300.
# Adın bir parçası yeter; büyük/küçük harf ve ü/u farkı önemsiz.
KAMERA_MERKEZI_ADI = "27 Mayıs İlkokulu"

# --- Isınma merkezi kapasitesi -------------------------------------------------
# Bina taban alanı biliniyorsa: kapasite = alan / KISI_BASINA_M2. Acil barınmada kişi başına
# ~2 m² kaba bir yoğunluk varsayımıdır (yatma alanı değil, kısa süreli sığınma).
KISI_BASINA_M2 = 2.0
KAPASITE_ALT = 50
# Tür bazlı üst sınır (issue #13). OSM'de okul alanı çoğunlukla bahçe dahil ARAZİDİR, bina değil;
# alan/2 m² ile 1.500'e kadar şişiyordu. Sınırlar kaba varsayım: okul ~10–15 derslik, cami bir
# mahalle camisi, kapalı spor salonu bir ilçe salonu. Sunumda "varsayım" diye anılmalı.
KAPASITE_UST = {"okul": 400, "cami": 300, "spor_salonu": 800, "diger": 100}
# Alan yoksa tür bazlı sabit (CLAUDE.md 7.3). Kaba varsayım.
VARSAYILAN_KAPASITE = {"okul": 300, "cami": 150, "spor_salonu": 500, "diger": 100}

# --- Nüfus ve barınma ihtiyacı -------------------------------------------------
# binalar.json yoksa (normal gün ya da Rol 2 henüz çıktı üretmediyse) kullanılan temsili
# mahalle nüfusu. Gerçek değer TÜİK ADNKS mahalle nüfuslarından alınmalı.
VARSAYILAN_MAHALLE_NUFUSU = 800

# --- Yaşlı oranı ---------------------------------------------------------------
# 65 yaş üstü oranı. Mahalle bazında veri yoksa tek bir varsayılan kullanılır.
# Kaynak: TÜİK, İstatistiklerle Yaşlılar 2025 (Mart 2026) — Türkiye geneli %11,1.
# Erzincan il ve mahalle değeri bulunamadı; TÜİK ADNKS (yaş grubu, mahalle) tablosundan
# alınırsa YASLI_ORANI sözlüğüne yazılmalı. Mahalle verisi gelene kadar bütün mahalleler
# aynı yaşlı oranını taşır, yani kademe farkını sadece zemin/hasar yaratır.
VARSAYILAN_YASLI_ORANI = 0.111
YASLI_ORANI = {}                  # örn. {"Kızılay": 0.14}; doldurulursa varsayılanı ezer

# --- Atama yöntemi -------------------------------------------------------------
# "optimal": PuLP ile toplam mesafeyi en aza indirir (Kritik öncelikli); PuLP yoksa ya da
# çözücü başarısızsa otomatik olarak "acgozlu"ye düşer. "acgozlu": en yakın boş merkez.
ATAMA_YONTEMI = "optimal"

# --- Risk puanı ----------------------------------------------------------------
# Puan = ağırlıklı toplam (her bileşen 0–1'e normalize). Kademe eşikleri tasarım tercihidir.
RISK_AGIRLIK = {"soguk": 0.4, "yasli": 0.3, "hasar": 0.3}
SOGUK_TAVAN_C = -40               # bu rüzgâr soğuğunda soğuk bileşeni 1.0 olur
YASLI_TAVAN = 0.25                # bu yaşlı oranında yaşlı bileşeni 1.0 olur
KRITIK_ESIK = 0.65
YUKSEK_ESIK = 0.50

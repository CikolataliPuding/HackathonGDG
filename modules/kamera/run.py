"""Rol 1 kamera — geçici iskelet (Rol 4 tarafından entegrasyon için kondu).

Modül sahibi bu dosyayı kendi koduyla değiştirecek. Şimdilik sahte dosyaları
data/shared/ altına kopyalar; böylece uçtan uca akış ilk dakikadan çalışır.
Çalıştırma: python -m modules.kamera.run
"""
from modules.ortak.io import oku_json, yaz_json

URETTIGI = ["merkez_doluluk.json"]


def main() -> None:
    for ad in URETTIGI:
        veri, _ = oku_json(ad)
        veri["meta"]["sentetik"] = True  # iskelet çıktısı her zaman sentetik
        print(f"[kamera] {ad} -> {yaz_json(ad, veri)}")


if __name__ == "__main__":
    main()

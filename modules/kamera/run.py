"""Rol 1 — Isınma merkezi kapısı: KVKK uyumlu giriş/çıkış sayımı ve merkez_doluluk.json.

Akış (her kare):
    kare_al -> bulaniklastir (yüz katmanı, ilk işlem) -> Sayac.guncelle (YOLO, sayım)
    -> bas_bolgelerini_bulaniklastir (kişi kutularının baş bölgesi) -> demo_ciz -> ekran

Gizlilik (CLAUDE.md 5.1):
- Kare yalnızca bellekte işlenir; diske yazılmaz, ağa gönderilmez.
- Ekrana ve dışarıya giden her şey baş sansüründen SONRA üretilir. Dışarı çıkan tek şey sayılardır.
- Gizlilik modülü yüklenemezse program durur; ham görüntüye düşen yol yoktur.

Çıktı: data/shared/merkez_doluluk.json, YAZMA_ARALIGI_SN saniyede bir ve çıkışta (atomik, yaz_json).
Webcam tek bir merkezi temsil eder (#9). Hangisi olduğu sırayla: --merkez; yoksa merkezler.json'da (Rol 3,
data/shared/ yoksa data/mock/) "kamera": true işaretli merkez; o da yoksa config.KAMERA_MERKEZ_ID.
Böylece toplanma OSM'den kimlikleri yeniden dağıtsa bile kameranın saydığı kişiler aynı binaya yazılır.
Diğer merkezler data/mock/'tan "sahte" olarak eklenir. Her satır kendi "sentetik" alanını taşır;
meta.sentetik_merkezler / meta.gercek_merkezler hangisinin ne olduğunu söyler. Demo ekranı sadece cihazın
kendi paketini (webcam satırı) gösterir, sentetikleri notla adlandırır.

Çalıştırma:
    python -m modules.kamera.run
    python -m modules.kamera.run --merkez M03 --cizgi yatay --kamera 1 --sadece-kamera
Tuşlar: q çıkış, k kişi kutularını aç/kapat.

Sayım doğruluğu testi (modules/kamera/dogruluk.py):
    python -m modules.kamera.run --dogruluk
    Her gerçek geçişte g (giriş) ya da u (çıkış), yanlış basışı geri almak için z. Çıkışta rapor yazılır.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import config
from modules.ortak.io import MOCK_DIR, oku_json, simdi_iso, yaz_json

DOSYA_ADI = "merkez_doluluk.json"
MERKEZLER_DOSYASI = "merkezler.json"
# merkezler.json'da "kamera": true işaretli merkez yoksa. Kimlik tek yerde, ortak senaryo sabitlerinde (config.py);
# toplanma (Rol 3) da seçilen binaya bu kimliği verir. Modüller birbirini import etmez (CLAUDE.md 4).
VARSAYILAN_MERKEZ = config.KAMERA_MERKEZ_ID
YAZMA_ARALIGI_SN = 3
TUS_GIRIS, TUS_CIKIS, TUS_GERI_AL = "g", "u", "z"  # doğruluk testi (--dogruluk) tuşları
PENCERE_ADI = "AYAZ - isinma merkezi kapisi (q: cikis)"


def gizlilik_fonksiyonlari():
    """(kare_al, bulaniklastir, bas_bolgelerini_bulaniklastir, demo_ciz). Yüklenemezse program durur."""
    try:
        from modules.kamera.gizlilik import bas_bolgelerini_bulaniklastir, bulaniklastir, demo_ciz, kare_al
    except Exception as hata:  # dosya yok, sözdizimi hatası ya da bağımlılığı kurulamadı
        raise SystemExit(f"Gizlilik modülü yüklenemedi, ham görüntü gösterilmez: {hata}") from hata
    return kare_al, bulaniklastir, bas_bolgelerini_bulaniklastir, demo_ciz


def kare_isle(kare, sayac, bulaniklastir, bas_bulaniklastir) -> tuple[object, dict]:
    """Bir kareyi gizlilik sırasıyla işler; dönen kare ekrana çıkmaya hazırdır.

    Sayac'ın dönüşünde "kutular" yoksa ya da boşsa baş sansürü atlanır (yüz katmanı yine uygulanmıştır).
    """
    kare = bulaniklastir(kare)  # 1) yüz katmanı: kareye yapılan ilk işlem
    sonuc = sayac.guncelle(kare) or {}  # 2) sayım (bellekte, yüzleri bulanık kare üzerinde)
    kutular = sonuc.get("kutular")
    if kutular:
        kare = bas_bulaniklastir(kare, kutular)  # 3) baş bölgesi: ekrana gitmeden önceki son işlem
    return kare, sonuc


def kamera_merkezi(elle: str | None = None) -> tuple[str, str]:
    """(merkez_id, nereden geldiği).

    Öncelik: elle verilen (--merkez) > merkezler.json'da "kamera": true > config.KAMERA_MERKEZ_ID.

    Seçilen kimlik merkezler.json'da yoksa uyarır: sayım yazılır ama haritada hiçbir binanın üzerinde görünmez.
    """
    try:
        veri, kaynak = oku_json(MERKEZLER_DOSYASI)
        merkezler = [m for m in veri.get("merkezler", []) if isinstance(m, dict)]
    except (OSError, json.JSONDecodeError, AttributeError) as hata:
        print(f"[kamera] UYARI: {MERKEZLER_DOSYASI} okunamadı ({hata}); merkez kimliği doğrulanamıyor.")
        merkezler, kaynak = [], None

    if elle:
        merkez_id, nereden = elle, "--merkez"
    else:
        isaretli = [m for m in merkezler if m.get("kamera") is True and m.get("merkez_id")]
        if isaretli:
            merkez_id, nereden = isaretli[0]["merkez_id"], f'{MERKEZLER_DOSYASI} ({kaynak}), "kamera": true'
            if len(isaretli) > 1:
                print(f"[kamera] UYARI: {len(isaretli)} merkez kamera işaretli; ilki ({merkez_id}) kullanılıyor.")
        else:
            merkez_id, nereden = VARSAYILAN_MERKEZ, f'varsayılan ({MERKEZLER_DOSYASI}\'da "kamera": true yok)'

    eslesen = next((m for m in merkezler if m.get("merkez_id") == merkez_id), None)
    if eslesen is not None:
        nereden += f", {eslesen.get('ad', '?')}"
    elif merkezler:
        print(f"[kamera] UYARI: {merkez_id} {MERKEZLER_DOSYASI} ({kaynak}) içinde yok; sayım haritada görünmez.")
    return merkez_id, nereden


def diger_merkezler(merkez_id: str) -> list[dict]:
    """data/mock/'taki diğer merkezler (kamerası olmayanlar); dosya yoksa boş liste."""
    try:
        with open(MOCK_DIR / DOSYA_ADI, encoding="utf-8") as f:
            merkezler = json.load(f).get("merkezler", [])
    except (OSError, json.JSONDecodeError) as hata:
        print(f"[kamera] UYARI: sahte merkezler okunamadı ({hata}); sadece {merkez_id} yazılacak.")
        return []
    return [{**m, "kaynak": "sahte", "sentetik": True} for m in merkezler if m.get("merkez_id") != merkez_id]


def doluluk_verisi(merkez_id: str, sonuc: dict, digerleri: list[dict], zaman: str) -> dict:
    """merkez_doluluk.json içeriği (CLAUDE.md 4.5). Sadece sayılar; görüntüye ait hiçbir şey yok.

    Gerçek ve sentetik satırlar karışık olabildiği için (CLAUDE.md 5.2.3) hangisinin ne olduğu açıkça yazılır:
    - Her merkezde "sentetik" (true/false) ve "kaynak" ("webcam" | "sahte").
    - meta.sentetik: dosyada en az bir sentetik merkez varsa true (arayüzün genel etiketi için; gizlenmez).
    - meta.sentetik_merkezler / meta.gercek_merkezler: arayüz etiketi merkez bazında gösterebilsin.
    """
    giren, cikan = int(sonuc.get("giren_toplam", 0)), int(sonuc.get("cikan_toplam", 0))
    kamera = {
        "merkez_id": merkez_id,
        "iceride": int(sonuc.get("iceride", max(0, giren - cikan))),
        "giren_toplam": giren,
        "cikan_toplam": cikan,
        "guncelleme": zaman,
        "kaynak": "webcam",
        "sentetik": False,
    }
    sentetikler = [m["merkez_id"] for m in digerleri]
    return {
        "meta": {
            "uretici": "rol1",
            "zaman": zaman,
            "kaynak": "webcam+sahte" if sentetikler else "webcam",
            "sentetik": bool(sentetikler),
            "gercek_merkezler": [merkez_id],
            "sentetik_merkezler": sentetikler,
        },
        "merkezler": [kamera, *digerleri],
    }


def kamera_paketi(veri: dict) -> dict:
    """Bu cihazın kendi ürettiği paket: sadece webcam satırı. Demo ekranındaki "Sunucuya giden veri" budur.

    Sentetik merkezler dosyaya demo kolaylığı için eklenir; cihaz onları üretmez, ekranda da onun verisiymiş
    gibi gösterilmez (ayrı bir notla belirtilir).
    """
    meta = {k: v for k, v in veri["meta"].items() if k not in ("gercek_merkezler", "sentetik_merkezler")}
    return {
        "meta": {**meta, "kaynak": "webcam", "sentetik": False},
        "merkezler": [m for m in veri["merkezler"] if not m.get("sentetik")],
    }


def sentetik_notu(veri: dict) -> str | None:
    """Demo panelinin altındaki not; sentetik merkez yoksa None."""
    sentetikler = veri["meta"].get("sentetik_merkezler") or []
    if not sentetikler:
        return None
    gercek = ", ".join(veri["meta"].get("gercek_merkezler", []))
    return f"{gercek}: canlı webcam. Dosyaya ayrıca eklenen sentetik merkezler: {', '.join(sentetikler)}"


def _argumanlar(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AYAZ kamera: KVKK uyumlu giriş/çıkış sayımı")
    p.add_argument(
        "--merkez",
        default=None,
        help='webcam\'in temsil ettiği merkez_id '
        '(varsayılan: merkezler.json\'da "kamera": true olan, yoksa config.KAMERA_MERKEZ_ID)',
    )
    p.add_argument("--cizgi", choices=("dikey", "yatay"), default="dikey", help="sanal çizginin yönü")
    p.add_argument("--kamera", type=int, default=0, help="webcam indeksi (varsayılan 0)")
    p.add_argument("--sadece-kamera", action="store_true", help="diğer merkezleri sahte veriyle ekleme")
    p.add_argument(
        "--dogruluk",
        action="store_true",
        help="sayım doğruluğu testi: gerçek geçişleri g (giriş) / u (çıkış) ile işaretle, çıkışta karşılaştırma raporu",
    )
    return p.parse_args(argv)


def _kamera_ac(indeks: int):
    import cv2

    cap = cv2.VideoCapture(indeks, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(indeks)
    if not cap.isOpened():
        raise SystemExit(
            f"[kamera] Webcam açılamadı (indeks {indeks}). Kamera takılı mı, başka bir uygulama "
            "(Zoom, Teams, tarayıcı) kullanıyor mu? Başka kamera için: --kamera 1"
        )
    return cap


def _kutulari_ciz(kare, sayac) -> None:
    import cv2

    for k in getattr(sayac, "son_kutular", []):
        renk = (0, 255, 0) if k.sayiliyor else (160, 160, 160)
        cv2.rectangle(kare, (k.x1, k.y1), (k.x2, k.y2), renk, 2)
        # Güven de yazılır: gri kutunun neden gri olduğu (ör. "dusuk conf") sahada görülebilsin
        etiket = f"#{k.kimlik if k.kimlik is not None else '-'} {k.guven:.2f}" + (f" ({k.neden})" if k.neden else "")
        cv2.putText(kare, etiket, (k.x1 + 2, max(78, k.y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, renk, 2)


def main(argv: list[str] | None = None) -> None:
    arg = _argumanlar(argv)
    kare_al, bulaniklastir, bas_bulaniklastir, demo_ciz = gizlilik_fonksiyonlari()

    import cv2

    from modules.kamera.sayim import Sayac

    cap = _kamera_ac(arg.kamera)
    merkez_id, nereden = kamera_merkezi(arg.merkez)
    sayac = Sayac(merkez_id=merkez_id, cizgi_yonu=arg.cizgi, yazma_araligi_sn=YAZMA_ARALIGI_SN)
    digerleri = [] if arg.sadece_kamera else diger_merkezler(merkez_id)
    print(f"[kamera] {merkez_id} sayılıyor ({nereden})")
    print(f"[kamera] Çizgi {arg.cizgi}; {DOSYA_ADI} {YAZMA_ARALIGI_SN} sn'de bir yazılır.")

    test = None
    if arg.dogruluk:
        from modules.kamera.dogruluk import DogrulukTesti

        test = DogrulukTesti(time.monotonic())
        sayac.izleme = []  # tanı kaydı: her sayımın nedeni rapora girsin
        print("[kamera] DOĞRULUK TESTİ: her gerçek geçişte g (giriş) / u (çıkış), geri almak için z.")

    sonuc: dict = {}
    veri = doluluk_verisi(merkez_id, sonuc, digerleri, simdi_iso())
    yol = yaz_json(DOSYA_ADI, veri)
    son_yazma, kutulari_goster = time.monotonic(), True
    try:
        while True:
            kare = kare_al(cap)
            if kare is None:
                print("[kamera] Kare alınamadı, kamera bağlantısı kopmuş olabilir.")
                break
            kare, sonuc = kare_isle(kare, sayac, bulaniklastir, bas_bulaniklastir)
            # --- Buradan sonrası ekrana ya da dışarıya gidiyor: kare artık iki katmanda da sansürlü. ---
            if test is not None:
                test.sayac_guncelle(sonuc, time.monotonic())

            if time.monotonic() - son_yazma >= YAZMA_ARALIGI_SN:
                veri = doluluk_verisi(merkez_id, sonuc, digerleri, simdi_iso())
                yaz_json(DOSYA_ADI, veri)
                son_yazma = time.monotonic()

            if kutulari_goster:
                _kutulari_ciz(kare, sayac)
            gorunum = demo_ciz(
                kare,
                sonuc.get("cizgi_y", kare.shape[0] // 2),
                sonuc.get("iceride", 0),
                sonuc.get("giren_toplam", 0),
                sonuc.get("cikan_toplam", 0),
                # Ekranda cihazın kendi paketi (son yazılan dosyanın webcam satırı); sentetikler notta adıyla
                json.dumps(kamera_paketi(veri), ensure_ascii=False, indent=2),
                cizgi_yonu=sonuc.get("cizgi_yonu", arg.cizgi),
                cizgi_x=sonuc.get("cizgi_x"),
                not_metni=test.ekran_notu() if test is not None else sentetik_notu(veri),
            )
            cv2.imshow(PENCERE_ADI, gorunum)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("q") or cv2.getWindowProperty(PENCERE_ADI, cv2.WND_PROP_VISIBLE) < 1:
                break
            if tus == ord("k"):
                kutulari_goster = not kutulari_goster
            harf = chr(tus).lower() if 0 <= tus < 128 else ""  # Caps Lock açıkken de çalışsın
            if test is not None and harf in (TUS_GIRIS, TUS_CIKIS):
                test.gercek_ekle("giren" if harf == TUS_GIRIS else "cikan", time.monotonic())
            if test is not None and harf == TUS_GERI_AL:
                geri = test.geri_al()
                print(f"[kamera] Geri alındı: {geri.yon if geri else 'işaret yok'}")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        if sonuc:  # son sayılar kaybolmasın
            yaz_json(DOSYA_ADI, doluluk_verisi(merkez_id, sonuc, digerleri, simdi_iso()))
        print(f"[kamera] Son durum yazıldı: {yol}")
        if test is not None:
            test.raporla(
                {"merkez_id": merkez_id, "cizgi": arg.cizgi, "yontem": getattr(sayac, "yontem", None)},
                izleme=getattr(sayac, "izleme", None),
            )


if __name__ == "__main__":
    main()

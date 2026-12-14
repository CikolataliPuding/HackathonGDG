"""AYAZ 3D komuta merkezi (web) — yerel sunucu.

Çalıştırma (repo kökünden):  python -m app.web_sunucu      ->  http://127.0.0.1:8600
Streamlit arayüzünün (app/streamlit_app.py) YERİNE değil, yanında çalışır; ikisi aynı veriyi okur.

- Sadece 127.0.0.1'e bağlanır; internet gerekmez (MapLibre app/web/vendor/ altında, altlık OSM GeoJSON).
- Veri yine data/shared/ (yoksa data/mock/) dosyalarından gelir; modüllere yeni sözleşme eklenmez.
- Gizlilik (CLAUDE.md 5.1): bina verisi /api/binalar'dan yalnızca kilit açıkken döner ve her
  oturum + kilit açılışı için bir kez denetim kaydına "okuma" olarak düşer (kilit.binalari_oku).
- Yazan uçlar (afet ilanı, kilidi kapatma, bina durumu) sadece kilit modülünün fonksiyonlarını çağırır.
"""
from __future__ import annotations

import json
import re
import threading
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import config
from modules.ortak.harita import altlik_verisi
from modules.ortak.io import CACHE_DIR, oku_json
from modules.sayac import kilit
from modules.sayac import run as sayac_run

WEB_DIR = Path(__file__).resolve().parent / "web"
ADRES, PORT = "127.0.0.1", 8600
WEB_KIM = "Web komuta merkezi"
_OTURUM = re.compile(r"[A-Za-z0-9-]{8,64}")
_BINA = re.compile(r"B\d{1,4}")
_okunan: set[tuple[str, str]] = set()      # (oturum, kilit_bitis): okuma kaydı bir kez düşsün
_kilit_islem = threading.Lock()


def _metrik(ad: str):
    yol = CACHE_DIR / ad
    try:
        return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    except (OSError, json.JSONDecodeError):
        return None


def ozet() -> dict:
    """Bina düzeyi OLMAYAN her şey: mahalle, merkez, atama, doluluk, kilit, doğrulama, denetim."""
    veri, kaynak = {}, {}
    for ad in ("mahalleler.json", "merkezler.json", "merkez_doluluk.json", "atamalar.json",
               "denetim_kaydi.json", "binalar.json"):
        veri[ad], kaynak[ad] = oku_json(ad)
    d = kilit.durum()
    bina_meta = veri["binalar.json"].get("meta", {})
    return {
        "senaryo": {"deprem_zamani": config.DEPREM_ZAMANI, "sicaklik_c": config.HAVA_SICAKLIK_C,
                    "ruzgar_kmh": config.HAVA_RUZGAR_KMH, "kilit_suresi_dk": config.KILIT_SURESI_DK,
                    "guven": config.GUVEN_DUZEYI, "doluluk_esigi": config.MERKEZ_DOLULUK_ESIGI,
                    "veri_eski_esik_dk": config.VERI_ESKI_ESIK_DK},
        "kilit": {"acik": bool(d.get("acik")), "bitis": d.get("bitis"), "kim": d.get("kim"),
                  "gerekce": d.get("gerekce"), "kalan_sn": int(kilit.kalan_sure().total_seconds())},
        "kaynak": kaynak,
        "sentetik": any(v.get("meta", {}).get("sentetik") for v in veri.values()),
        "mahalleler": veri["mahalleler.json"].get("mahalleler", []),
        "merkezler": veri["merkezler.json"].get("merkezler", []),
        "doluluk": veri["merkez_doluluk.json"].get("merkezler", []),
        "atamalar": veri["atamalar.json"].get("atamalar", []),
        "uyarilar": veri["atamalar.json"].get("uyarilar", []),
        "denetim": veri["denetim_kaydi.json"].get("kayitlar", [])[-40:],
        "denetim_dogrulama": kilit.dogrulama_raporu(),
        "dogrulama": {"sentetik": bina_meta.get("dogrulama")
                      or (_metrik("sayac_metrikler.json") or {}).get("test_geceleri"),
                      "veri_kaynagi": bina_meta.get("veri_kaynagi"),
                      "eco": _metrik("sayac_eco_dogrulama.json"), "aau": _metrik("sayac_aau_dogrulama.json"),
                      "dayaniklilik": _metrik("sayac_dayaniklilik.json")},
    }


def binalar(oturum: str) -> dict:
    """Kilit açıksa bina düzeyi tahmin (öncelik sırasıyla); her oturum için okuma bir kez kaydedilir."""
    d = kilit.durum()
    if not d.get("acik"):
        return {"acik": False, "binalar": [], "verisiz_binalar": [], "neden": "Kilit kapalı · afet ilanı yok"}
    dosya, kaynak = oku_json("binalar.json")
    if kaynak != "shared" or not dosya.get("meta", {}).get("afet_ilani"):
        return {"acik": True, "binalar": [], "verisiz_binalar": [], "neden": "Tahmin henüz yayınlanmadı"}
    anahtar = (oturum, d.get("bitis"))
    if anahtar not in _okunan:
        kilit.binalari_oku(kim=WEB_KIM, gerekce="3D komuta merkezi · Kim nerede? görüntüleme")
        _okunan.add(anahtar)
    durumlar = kilit.bina_durumlari()
    return {"acik": True, "binalar": kilit.oncelik_sirala(dosya.get("binalar", []), durumlar),
            "verisiz_binalar": kilit.oncelik_sirala(dosya.get("verisiz_binalar", []), durumlar),
            "meta": dosya.get("meta", {})}


def _metin(v, ad: str, en_cok: int = 80) -> str:
    v = (v or "").strip() if isinstance(v, str) else ""
    if not v or len(v) > en_cok:
        raise ValueError(f"'{ad}' 1–{en_cok} karakter olmalı")
    return v


class Isleyici(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(WEB_DIR), **k)

    def log_message(self, *a):          # konsolu sessiz tut
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _json(self, veri, kod=HTTPStatus.OK):
        # ensure_ascii + "<" kaçışı: yanıt hiçbir koşulda HTML olarak yorumlanamaz; CSP her şeyi yasaklar
        govde = json.dumps(veri, ensure_ascii=True).replace("<", "\\u003c").encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/ozet":
            return self._json(ozet())
        if u.path == "/api/harita":
            return self._json(altlik_verisi() or {"type": "FeatureCollection", "features": []})
        if u.path == "/api/binalar":
            oturum = (parse_qs(u.query).get("oturum") or [""])[0]
            if not _OTURUM.fullmatch(oturum):
                return self._json({"hata": "geçersiz oturum"}, HTTPStatus.BAD_REQUEST)
            return self._json(binalar(oturum))
        if u.path.startswith("/api/"):
            return self._json({"hata": "bulunamadı"}, HTTPStatus.NOT_FOUND)
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        try:
            uzunluk = min(int(self.headers.get("Content-Length") or 0), 4096)
            g = json.loads(self.rfile.read(uzunluk) or b"{}")
            with _kilit_islem:
                if u.path == "/api/afet":
                    kilit.afet_ilan_et(_metin(g.get("kim"), "kim"), _metin(g.get("gerekce"), "gerekce", 160))
                    sayac_run.yayinla()
                    sayac_run.arka_planda_izle()
                    return self._json({"ok": True})
                if u.path == "/api/kapat":
                    kilit.kilidi_kapat(_metin(g.get("kim"), "kim"), _metin(g.get("gerekce"), "gerekce", 160))
                    return self._json({"ok": True})
                if u.path == "/api/bina_durumu":
                    bina_id = _metin(g.get("bina_id"), "bina_id", 8)
                    if not _BINA.fullmatch(bina_id):
                        raise ValueError("geçersiz bina kimliği")
                    b = kilit.bina_durumu_bildir(bina_id, g.get("durum"), _metin(g.get("kim"), "kim"),
                                                 _metin(g.get("gerekce"), "gerekce", 160), kaynak="web")
                    return self._json({"ok": True, "bildirim": b})
            return self._json({"hata": "bulunamadı"}, HTTPStatus.NOT_FOUND)
        except (ValueError, json.JSONDecodeError) as e:
            return self._json({"hata": str(e)}, HTTPStatus.BAD_REQUEST)


def main() -> None:
    sunucu = ThreadingHTTPServer((ADRES, PORT), Isleyici)
    print(f"[web] AYAZ 3D komuta merkezi: {ADRES}:{PORT} adresinde, yalnız bu bilgisayardan (Ctrl+C ile çık)")
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

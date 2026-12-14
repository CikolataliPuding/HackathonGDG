"""Web komuta merkezi sunucusu: gizlilik uçları (kilit kapalıyken bina verisi yok)."""
import pytest

pytest.importorskip("pandas")

from app import web_sunucu  # noqa: E402
from modules.sayac import kilit  # noqa: E402


@pytest.fixture(autouse=True)
def gecici(tmp_path, monkeypatch):
    for ad, yol in {"KILIT_DOSYASI": "k.json", "TAHMIN_DOSYASI": "t.json", "CAPA_DOSYASI": "c.json"}.items():
        monkeypatch.setattr(kilit, ad, tmp_path / yol)
    monkeypatch.setattr(kilit, "DENETIM_KLASORU", tmp_path)
    monkeypatch.setattr(kilit, "BINALAR_KLASORU", tmp_path)
    web_sunucu._okunan.clear()


def test_kilit_kapaliyken_bina_verisi_donmez():
    d = web_sunucu.binalar("oturum-12345678")
    assert d["acik"] is False and d["binalar"] == [] and d["verisiz_binalar"] == []


def test_ozet_bina_duzeyi_icermez():
    o = web_sunucu.ozet()
    assert "binalar" not in o and "verisiz_binalar" not in o
    assert {"kilit", "mahalleler", "merkezler", "doluluk", "denetim"} <= set(o)


def test_metin_dogrulama():
    with pytest.raises(ValueError):
        web_sunucu._metin("", "kim")
    with pytest.raises(ValueError):
        web_sunucu._metin("x" * 200, "kim")


def test_json_yaniti_html_olarak_yorumlanamaz():
    import io
    import json

    class Sahte(web_sunucu.Isleyici):
        def __init__(self):
            self.wfile, self.basliklar = io.BytesIO(), {}
            self.request_version = "HTTP/1.1"

        def send_response(self, kod, mesaj=None):
            self.kod = kod

        def send_header(self, ad, deger):
            self.basliklar[ad] = deger

        def end_headers(self):
            pass

    s = Sahte()
    s._json({"ad": "<script>alert(1)</script>"})
    govde = s.wfile.getvalue().decode()
    assert "<" not in govde and json.loads(govde)["ad"] == "<script>alert(1)</script>"
    assert "default-src 'none'" in s.basliklar["Content-Security-Policy"]

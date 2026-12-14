"""Arayüz duman testi (Streamlit AppTest). streamlit / folium yoksa (CI) atlanır."""
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("streamlit_folium")
pytest.importorskip("pandas")

from streamlit.testing.v1 import AppTest  # noqa: E402

from modules.sayac import kilit  # noqa: E402


@pytest.fixture(autouse=True)
def gecici_kilit(tmp_path, monkeypatch):
    # Arayüz gerçek denetim kaydına ya da kilide dokunmasın
    for ad, yol in {"KILIT_DOSYASI": "kilit.json", "TAHMIN_DOSYASI": "tahmin.json",
                    "CAPA_DOSYASI": "capa.json"}.items():
        monkeypatch.setattr(kilit, ad, tmp_path / yol)
    monkeypatch.setattr(kilit, "DENETIM_KLASORU", tmp_path)
    monkeypatch.setattr(kilit, "BINALAR_KLASORU", tmp_path)


def _calistir():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def test_kilit_kapaliyken_normal_gun_ve_bina_yok():
    at = _calistir()
    assert at.toggle(key="deprem").value is False         # kilit kapalı: Normal gün
    html = " ".join(m.value for m in at.markdown)
    assert "NORMAL GÜN" in html and "Kilit kapalı" in html
    assert "kilit kapalı: paylaşılmıyor" in html           # kişi kartı boş, tek sayı yok


def test_deprem_anahtari_onay_ister_ve_kilidi_hemen_acmaz():
    at = _calistir()
    at.toggle(key="deprem").set_value(True).run()
    assert not at.exception, at.exception
    assert at.session_state["afet_onayi"] is True          # onay penceresi istendi
    assert not kilit.acik_mi()                             # onaylanmadan kilit açılmaz

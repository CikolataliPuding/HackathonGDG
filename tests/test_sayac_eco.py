"""Rol 2 — ECO (gerçek etiketli) doğrulama yardımcıları. Sahte ECO dosyalarıyla, ağ gerekmez."""
import io
import zipfile

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")

from modules.sayac import eco  # noqa: E402


def test_gun_saatlik_watt_ortalamasini_kwh_yapar_ve_eksikleri_atar():
    w = np.full(86400, 500.0)                 # 500 W sabit -> 0,5 kWh/saat
    w[:3600] = -1                             # ilk saat tamamen eksik
    w[3600:3600 + 1000] = -1                  # ikinci saatin bir kısmı eksik (yarıdan az)
    satirlar = "\n".join(f"{v},0,0,0" for v in w).encode()
    saat = eco._gun_saatlik(satirlar)
    assert np.isnan(saat[0])
    assert saat[1] == pytest.approx(0.5) and saat[23] == pytest.approx(0.5)


def test_eksik_satirli_gun_tamamen_eksik_sayilir():
    assert np.isnan(eco._gun_saatlik(b"100,0\n200,0\n")).all()


def test_etiketler_gece_0300_degerini_alir(tmp_path, monkeypatch):
    sutunlar = [f"'{h:02d}:{m:02d}:{s:02d}'" for h in range(24) for m in range(60) for s in range(60)]
    satir = lambda gun, v03: ",".join([gun] + ["1" if i == 3 * 3600 and v03 else ("0" if i == 3 * 3600 else "1")  # noqa: E731
                                              for i in range(86400)])
    icerik = "," + ",".join(sutunlar) + "\n" + satir("01-Dec-2012", 1) + "\n" + satir("02-Dec-2012", 0) + "\n"
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("09_winter.csv", icerik)
    (tmp_path / "09_occupancy_csv.zip").write_bytes(tampon.getvalue())
    monkeypatch.setattr(eco, "ECO_DIR", tmp_path)
    e = eco._etiketler("09")
    assert list(e.index) == [pd.Timestamp("2012-12-01 03:00"), pd.Timestamp("2012-12-02 03:00")]
    assert list(e) == [1, 0]


def test_aau_saatlik_veri_yerel_saate_cevrilir_ve_elektriksiz_satir_atilir(tmp_path, monkeypatch):
    from modules.sayac import aau

    csv = ("building,date_time,water_use_l,water_use_l_high_res,electrcity_use_kwh,occupied,washing,dishwasher\n"
           "B1,2024-01-10T02:00:00Z,0,,0.20,True,,\n"
           "B1,2024-01-10T03:00:00Z,0,,,False,,\n")
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("final_data/hourly_data.csv", csv)
    (tmp_path / aau.ZIP_ADI).write_bytes(tampon.getvalue())
    monkeypatch.setattr(aau, "AAU_DIR", tmp_path)
    h = aau.saatlik_veri()
    assert len(h) == 1                                           # elektriği olmayan satır atıldı
    assert h["zaman"].iloc[0] == pd.Timestamp("2024-01-10 03:00")   # UTC 02:00 = Kopenhag 03:00 (kış)
    assert h["kwh"].iloc[0] == pytest.approx(0.20)


@pytest.mark.parametrize("kotu", ["", "abc", "1~2&dps_pid=X", "1~2/../evil", "http://evil.example/~1", "1~2 x"])
def test_oturum_anahtari_sadece_sayi_tilde_sayi(kotu):
    # SSRF koruması: komut satırından gelen değer URL'yi değiştiremez
    with pytest.raises(ValueError):
        eco._oturum_dogrula(kotu)


def test_oturum_anahtari_gecerli():
    assert eco._oturum_dogrula(" 1797254225545~332 ") == "1797254225545~332"

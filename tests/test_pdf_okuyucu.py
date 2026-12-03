"""PDF okuyucu: geçerlilik kontrolleri, sayfa bazlı metin ve tablo çıkarma."""

import pytest

from app.agents.parser.pdf_okuyucu import PdfOkumaHatasi, pdf_oku
from app.agents.parser.sozlesme import HataKodu
from pdf_uretici import Sayfa, pdf_yaz


def _hata_kodu(yol, **kwargs):
    with pytest.raises(PdfOkumaHatasi) as hata:
        pdf_oku(yol, **kwargs)
    return hata.value.hata_kodu


def test_metin_ve_tablo_satirlari_okuma_sirasiyla_doner(tmp_path):
    sayfa = Sayfa()
    sayfa.metin(50, 800, "Örnek Üniversitesi")
    sayfa.tablo(50, 760, [80, 200, 50], [["Ders Kodu", "Dersin Adı", "Kredi"], ["BLM101", "Programlamaya Giriş", "4"]])
    sayfa.metin(50, 650, "Tablonun altındaki satır")
    icerik = pdf_oku(pdf_yaz(tmp_path / "a.pdf", [sayfa]))

    ogeler = icerik.ogeler()
    assert [o.metin for o in ogeler] == [
        "Örnek Üniversitesi",
        "Ders Kodu | Dersin Adı | Kredi",
        "BLM101 | Programlamaya Giriş | 4",
        "Tablonun altındaki satır",
    ]
    assert ogeler[2].hucreler == ["BLM101", "Programlamaya Giriş", "4"]
    assert not ogeler[0].tablo_satiri and ogeler[1].tablo_satiri
    assert all(o.sayfa == 1 for o in ogeler)


def test_turkce_karakterler_dogru_okunur(tmp_path):
    sayfa = Sayfa().metin(50, 800, "Öğrenme Çıktıları ığüşöç İĞÜŞÖÇ")
    icerik = pdf_oku(pdf_yaz(tmp_path / "a.pdf", [sayfa]))
    assert icerik.ogeler()[0].metin == "Öğrenme Çıktıları ığüşöç İĞÜŞÖÇ"


def test_cok_sayfali_belgede_sayfa_numaralari_korunur(tmp_path):
    sayfalar = [Sayfa().metin(50, 800, f"Sayfa içeriği {i}") for i in range(1, 4)]
    icerik = pdf_oku(pdf_yaz(tmp_path / "a.pdf", sayfalar))
    assert [(o.sayfa, o.metin) for o in icerik.ogeler()] == [(1, "Sayfa içeriği 1"), (2, "Sayfa içeriği 2"), (3, "Sayfa içeriği 3")]


def test_olmayan_dosya(tmp_path):
    assert _hata_kodu(tmp_path / "yok.pdf") == HataKodu.dosya_bulunamadi


def test_sifir_baytlik_dosya(tmp_path):
    yol = tmp_path / "bos.pdf"
    yol.write_bytes(b"")
    assert _hata_kodu(yol) == HataKodu.bos_dosya


def test_pdf_olmayan_dosya(tmp_path):
    yol = tmp_path / "resim.pdf"
    yol.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    assert _hata_kodu(yol) == HataKodu.pdf_degil


@pytest.mark.parametrize("icerik", [b"%PDF-1.4\nbu bir pdf degil\n", b"%PDF-1.4\n%%EOF\n", b"%PDF-1.7\n1 0 obj\n<< /Type"])
def test_bozuk_pdf(tmp_path, icerik):
    yol = tmp_path / "bozuk.pdf"
    yol.write_bytes(icerik)
    assert _hata_kodu(yol) == HataKodu.bozuk_pdf


def test_sifreli_pdf(tmp_path):
    yol = pdf_yaz(tmp_path / "sifreli.pdf", [Sayfa().metin(50, 800, "Gizli içerik")], sifreli=True)
    assert _hata_kodu(yol) == HataKodu.sifreli_pdf


def test_bos_sayfali_pdf(tmp_path):
    assert _hata_kodu(pdf_yaz(tmp_path / "bos.pdf", [Sayfa(), Sayfa()])) == HataKodu.bos_pdf


def test_goruntu_tabanli_pdf(tmp_path):
    yol = pdf_yaz(tmp_path / "taranmis.pdf", [Sayfa().goruntu(), Sayfa().goruntu()])
    assert _hata_kodu(yol) == HataKodu.goruntu_tabanli_pdf


def test_kismen_goruntu_tabanli_pdf_okunur_ve_sayfa_isaretlenir(tmp_path):
    yol = pdf_yaz(tmp_path / "karma.pdf", [Sayfa().metin(50, 800, "Metin"), Sayfa().goruntu()])
    icerik = pdf_oku(yol)
    assert [s.metinsiz_goruntu for s in icerik.sayfalar] == [False, True]


def test_sayfa_siniri(tmp_path):
    yol = pdf_yaz(tmp_path / "uzun.pdf", [Sayfa().metin(50, 800, "x") for _ in range(3)])
    assert _hata_kodu(yol, sayfa_siniri=2) == HataKodu.sayfa_siniri_asildi
    assert len(pdf_oku(yol, sayfa_siniri=3).sayfalar) == 3

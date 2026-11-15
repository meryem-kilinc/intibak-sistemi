"""
app/core/etiketler.py birim testleri: backend durum kodları ↔ frontend etiketleri.
"""

from pathlib import Path

import pytest

from app.core.etiketler import (
    DURUM_ETIKETLERI,
    EK_BILGI_DURUMU,
    EK_BILGI_ETIKETI,
    durum_coz,
    durum_etiketi,
)
from app.models import DurumEnum

PROJE_KOKU = Path(__file__).resolve().parent.parent


def test_ek_bilgi_iade_edildi_ile_temsil_edilir():
    assert EK_BILGI_DURUMU is DurumEnum.iade_edildi
    assert EK_BILGI_ETIKETI == "Ek Bilgi İstendi"
    assert durum_etiketi(DurumEnum.iade_edildi) == "Ek Bilgi İstendi"


@pytest.mark.parametrize("giris", ["Ek Bilgi İstendi", "İade Edildi", "iade_edildi", DurumEnum.iade_edildi])
def test_ek_bilgi_girisleri_iade_edildiye_cozulur(giris):
    assert durum_coz(giris) is DurumEnum.iade_edildi


@pytest.mark.parametrize("durum", [d for d in DurumEnum if d is not DurumEnum.iade_edildi])
def test_diger_durumlarin_etiketi_degismez(durum):
    """iade_edildi dışındaki bütün durumlar mevcut enum değeriyle döner (API sözleşmesi korunur)."""
    assert durum_etiketi(durum) == durum.value
    assert durum_coz(durum.value) is durum
    assert durum_coz(durum.name) is durum


def test_her_durumun_bir_etiketi_var_ve_etiketler_benzersiz():
    assert set(DURUM_ETIKETLERI) == set(DurumEnum)
    assert len(set(DURUM_ETIKETLERI.values())) == len(DurumEnum)


@pytest.mark.parametrize("gecersiz", ["Eksik Bilgi", "eksik_bilgi", "", "Bilinmeyen"])
def test_gecersiz_ve_eski_degerler_reddedilir(gecersiz):
    with pytest.raises(ValueError):
        durum_coz(gecersiz)


def test_eksik_bilgi_durumu_tanimli_degil():
    assert not hasattr(DurumEnum, "eksik_bilgi")
    assert "Eksik Bilgi" not in {d.value for d in DurumEnum}


def test_backend_kodunda_eksik_bilgi_referansi_kalmadi():
    bulunanlar = []
    for dosya in (PROJE_KOKU / "app").rglob("*.py"):
        metin = dosya.read_text(encoding="utf-8")
        for aranan in ("eksik_bilgi", "Eksik Bilgi"):
            if aranan in metin:
                bulunanlar.append(f"{dosya.relative_to(PROJE_KOKU)}: {aranan}")
    assert bulunanlar == []


@pytest.mark.parametrize(
    "dosya",
    [
        "src/components/ui/DurumEtiketi.jsx",
        "src/pages/reviewer/HocaPanel.jsx",
        "src/pages/reviewer/DilekceDetay.jsx",
        "src/pages/student/DilekceDetay.jsx",
        "src/pages/admin/DilekceDetayReadOnly.jsx",
    ],
)
def test_frontend_ayni_ek_bilgi_etiketini_kullanir(dosya):
    """Backend'in döndürdüğü etiket, frontend'in karşılaştırdığı metinle birebir aynı olmalı."""
    assert EK_BILGI_ETIKETI in (PROJE_KOKU / dosya).read_text(encoding="utf-8")


# ── Ders kararları ────────────────────────────────────────────────────────────

from app.core.etiketler import karar_coz, karar_kodu  # noqa: E402
from app.models import KararEnum  # noqa: E402


@pytest.mark.parametrize("kod", ["uygun", "uygun_degil", "ek_belge"])
def test_karar_kodlari_iki_yonlu_eslenir(kod):
    assert karar_kodu(karar_coz(kod)) == kod


def test_bekliyor_karari_null_olarak_doner():
    assert karar_kodu(KararEnum.bekliyor) is None
    assert karar_kodu(None) is None
    assert karar_coz(None) is None


@pytest.mark.parametrize("gecersiz", ["Uygun", "bekliyor", "onaylandi", ""])
def test_gecersiz_karar_kodu_reddedilir(gecersiz):
    with pytest.raises(ValueError):
        karar_coz(gecersiz)


# ── Belge türleri ─────────────────────────────────────────────────────────────

from app.core.etiketler import belge_turu_coz, belge_turu_kodu  # noqa: E402
from app.models import DosyaTurEnum  # noqa: E402


@pytest.mark.parametrize("giris, beklenen", [
    ("transkript", DosyaTurEnum.transkript),
    ("ders_icerikleri", DosyaTurEnum.ders_icerigi),
    ("ders_icerigi", DosyaTurEnum.ders_icerigi),
])
def test_belge_turu_girisleri_cozulur(giris, beklenen):
    assert belge_turu_coz(giris) is beklenen


def test_belge_turu_frontend_anahtariyla_doner():
    assert belge_turu_kodu(DosyaTurEnum.transkript) == "transkript"
    assert belge_turu_kodu(DosyaTurEnum.ders_icerigi) == "ders_icerikleri"


@pytest.mark.parametrize("gecersiz", ["diploma", "", "Transkript"])
def test_gecersiz_belge_turu_reddedilir(gecersiz):
    with pytest.raises(ValueError):
        belge_turu_coz(gecersiz)

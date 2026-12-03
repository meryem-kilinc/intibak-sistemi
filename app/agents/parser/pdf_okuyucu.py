"""
PDF okuma: dosya doğrulama, sayfa bazlı metin ve tablo çıkarma (pdfplumber).

Bu modül belgenin ne olduğunu bilmez; yalnızca PDF'i okunabilir öğelere dönüştürür. Her sayfa,
yukarıdan aşağıya sıralanmış öğelerden oluşur:

    - Metin satırı  : tablo dışındaki bir satır (`Oge.hucreler` None)
    - Tablo satırı  : çizgili bir tablonun satırı (`Oge.hucreler` hücre listesi)

Tablo içindeki metin ayrıca metin satırı olarak tekrar edilmez. Böylece transkript ve ders paketi
ayrıştırıcıları sayfayı okuma sırasıyla tek bir akış olarak işler.

Okunamayan belgeler `PdfOkumaHatasi` fırlatır; hata kodları sözleşmedeki `HataKodu` değerleridir:
    dosya yok -> dosya_bulunamadi, 0 bayt -> bos_dosya, PDF imzası yok -> pdf_degil,
    parola gerekli -> sifreli_pdf, sözdizimi bozuk -> bozuk_pdf, sayfa yok / metin ve görüntü yok -> bos_pdf,
    metin yok ama görüntü var -> goruntu_tabanli_pdf (OCR yapılmaz),
    metin font kodlaması yüzünden okunamıyor -> metin_cozulemedi, çok sayfa -> sayfa_siniri_asildi.

Güvenlik: PDF güvenilmeyen kullanıcı dosyasıdır. Sayfa sınırı uygulanır; pdfplumber/pdfminer belge
içindeki betikleri çalıştırmaz. Çıkarılan ham metin loglanmaz.
"""

import logging
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException

from app.agents.parser.sozlesme import HataKodu

logger = logging.getLogger(__name__)

VARSAYILAN_SAYFA_SINIRI = 50
# Font kodlaması çözülemeyen karakterler pdfminer tarafından "(cid:123)" olarak verilir.
CID_ORANI_SINIRI = 0.3


class PdfOkumaHatasi(Exception):
    """Belge okunamadı; `hata_kodu` sözleşmedeki HataKodu değeridir."""

    def __init__(self, hata_kodu: HataKodu, mesaj: str):
        super().__init__(mesaj)
        self.hata_kodu = hata_kodu
        self.mesaj = mesaj


@dataclass
class Oge:
    """Sayfadaki bir metin satırı veya tablo satırı."""
    sayfa: int
    ust: float                                   # Sayfanın üstünden uzaklık (pt)
    metin: str                                   # Satır metni; tablo satırında hücreler " | " ile birleşik
    hucreler: Optional[List[Optional[str]]] = None

    @property
    def tablo_satiri(self) -> bool:
        return self.hucreler is not None


@dataclass
class SayfaIcerigi:
    numara: int
    ogeler: List[Oge] = field(default_factory=list)
    karakter_sayisi: int = 0
    goruntu_sayisi: int = 0

    @property
    def metinsiz_goruntu(self) -> bool:
        """Metin içermeyen ama görüntü içeren sayfa (taranmış sayfa)."""
        return self.karakter_sayisi == 0 and self.goruntu_sayisi > 0


@dataclass
class PdfIcerigi:
    sayfalar: List[SayfaIcerigi]

    def ogeler(self) -> List[Oge]:
        """Bütün sayfaların öğeleri, belge okuma sırasıyla."""
        return [oge for sayfa in self.sayfalar for oge in sayfa.ogeler]


def _temizle(metin: str) -> str:
    """Unicode NFC + tek boşluk (ayrıştırıcılardaki sadeleştirme ile aynı biçim)."""
    return " ".join(unicodedata.normalize("NFC", metin).split())


def _hucre(deger) -> Optional[str]:
    if deger is None:
        return None
    return _temizle(str(deger)) or None


def _sayfayi_oku(sayfa, numara: int) -> SayfaIcerigi:
    icerik = SayfaIcerigi(numara=numara, karakter_sayisi=len(sayfa.chars), goruntu_sayisi=len(sayfa.images))
    if icerik.karakter_sayisi == 0:
        return icerik

    tablolar = sayfa.find_tables()
    tablo_alanlari = [tablo.bbox for tablo in tablolar]
    for tablo in tablolar:
        satirlar = tablo.extract()
        for satir_nesnesi, hucreler in zip(tablo.rows, satirlar):
            temiz = [_hucre(h) for h in hucreler]
            if not any(temiz):
                continue
            metin = " | ".join(h for h in temiz if h)
            icerik.ogeler.append(Oge(sayfa=numara, ust=satir_nesnesi.bbox[1], metin=metin, hucreler=temiz))

    for satir in sayfa.extract_text_lines(strip=True):
        orta = (satir["top"] + satir["bottom"]) / 2
        if any(x0 <= satir["x0"] <= x1 and ust <= orta <= alt for x0, ust, x1, alt in tablo_alanlari):
            continue  # Tablonun içindeki metin tablo satırı olarak zaten alındı
        metin = _temizle(satir["text"])
        if metin:
            icerik.ogeler.append(Oge(sayfa=numara, ust=satir["top"], metin=metin))

    icerik.ogeler.sort(key=lambda oge: oge.ust)
    return icerik


def pdf_oku(yol: Union[str, Path], sayfa_siniri: int = VARSAYILAN_SAYFA_SINIRI) -> PdfIcerigi:
    """PDF'i doğrular ve sayfa sayfa okur. Okunamazsa PdfOkumaHatasi fırlatır."""
    yol = Path(yol)
    if not yol.is_file():
        raise PdfOkumaHatasi(HataKodu.dosya_bulunamadi, "Belge dosyası bulunamadı.")
    if yol.stat().st_size == 0:
        raise PdfOkumaHatasi(HataKodu.bos_dosya, "Belge dosyası boş.")
    with open(yol, "rb") as dosya:
        if not dosya.read(5).startswith(b"%PDF-"):
            raise PdfOkumaHatasi(HataKodu.pdf_degil, "Dosya bir PDF belgesi değil. Yalnızca PDF belgeleri işlenebilir.")

    try:
        with pdfplumber.open(yol) as pdf:
            if not pdf.pages:
                raise PdfOkumaHatasi(HataKodu.bos_pdf, "PDF belgesinde sayfa yok.")
            if len(pdf.pages) > sayfa_siniri:
                raise PdfOkumaHatasi(
                    HataKodu.sayfa_siniri_asildi,
                    f"Belge {len(pdf.pages)} sayfa; en fazla {sayfa_siniri} sayfalık belgeler işlenebilir.",
                )
            sayfalar = [_sayfayi_oku(sayfa, numara) for numara, sayfa in enumerate(pdf.pages, start=1)]
    except PdfOkumaHatasi:
        raise
    except (PDFPasswordIncorrect, PDFEncryptionError):
        raise PdfOkumaHatasi(HataKodu.sifreli_pdf, "PDF parola korumalı; parola olmadan okunamıyor.")
    except (PDFSyntaxError, PSException):
        raise PdfOkumaHatasi(HataKodu.bozuk_pdf, "PDF dosyası bozuk veya okunamıyor.")
    except Exception as hata:
        # pdfplumber bazı pdfminer hatalarını kendi türüyle sarar; kök neden şifreleme olabilir.
        kok = hata.__cause__ or hata.__context__
        if isinstance(kok, (PDFPasswordIncorrect, PDFEncryptionError)):
            raise PdfOkumaHatasi(HataKodu.sifreli_pdf, "PDF parola korumalı; parola olmadan okunamıyor.")
        logger.warning("PDF okunamadı (%s): %s", type(hata).__name__, yol.name)
        raise PdfOkumaHatasi(HataKodu.bozuk_pdf, "PDF dosyası bozuk veya okunamıyor.")

    toplam_karakter = sum(s.karakter_sayisi for s in sayfalar)
    if toplam_karakter == 0:
        if any(s.goruntu_sayisi for s in sayfalar):
            raise PdfOkumaHatasi(
                HataKodu.goruntu_tabanli_pdf,
                "Belge taranmış (görüntü tabanlı) görünüyor; metin içermeyen PDF'ler işlenemez (OCR desteklenmez).",
            )
        raise PdfOkumaHatasi(HataKodu.bos_pdf, "PDF belgesinde okunabilir metin yok.")

    tum_metin = " ".join(oge.metin for s in sayfalar for oge in s.ogeler)
    cid_karakter = tum_metin.count("(cid:") * len("(cid:0)")
    if tum_metin and cid_karakter / len(tum_metin) > CID_ORANI_SINIRI:
        raise PdfOkumaHatasi(
            HataKodu.metin_cozulemedi,
            "PDF'teki metin font kodlaması nedeniyle okunamıyor.",
        )
    return PdfIcerigi(sayfalar=sayfalar)

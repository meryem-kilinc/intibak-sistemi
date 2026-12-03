"""
Testler için sentetik PDF üreticisi.

Gerçek öğrenci belgesi kullanılmaz: bütün test PDF'leri bu modülle, test sırasında geçici klasöre
üretilir. Ek bir kütüphane gerekmez; PDF sözdizimi doğrudan yazılır.

Metin, standart Helvetica fontuyla yazılır. Türkçe harfler için WinAnsi kodlamasının üzerine
glif adlarıyla (Gbreve, dotlessi, Scedilla...) özel bir kodlama tanımlanır; pdfminer bu adları
Unicode'a çevirir. Böylece "Öğrenme Çıktıları" gibi metinler PDF'ten doğru okunur.

Kullanım:
    sayfa = Sayfa()
    sayfa.metin(50, 800, "Örnek Üniversitesi")
    sayfa.tablo(50, 700, [60, 220, 50], [["Kodu", "Dersin Adı", "Kredi"], ["BLM101", "Programlama", "4"]])
    pdf_yaz(yol, [sayfa])
"""

from pathlib import Path
from typing import List, Optional, Sequence

SAYFA_GENISLIK = 595  # A4, pt
SAYFA_YUKSEKLIK = 842
KARAKTER_GENISLIGI = 500  # Bütün karakterler için sabit genişlik (1000 birim = 1 em)

# WinAnsi'de bulunmayan Türkçe harfler 128-133 kodlarına glif adlarıyla atanır.
_OZEL_KODLAR = {"Ğ": 128, "ğ": 129, "İ": 130, "ı": 131, "Ş": 132, "ş": 133}
_FARKLAR = "[128 /Gbreve /gbreve /Idotaccent /dotlessi /Scedilla /scedilla]"


def _kodla(metin: str) -> bytes:
    """Metni PDF dizgisi baytlarına çevirir (ç, ö, ü cp1252'de; ğ, ı, İ, ş özel kodlarda)."""
    cikti = bytearray()
    for karakter in metin:
        if karakter in _OZEL_KODLAR:
            cikti.append(_OZEL_KODLAR[karakter])
            continue
        bayt = karakter.encode("cp1252")
        if bayt in (b"(", b")", b"\\"):
            cikti += b"\\" + bayt
        else:
            cikti += bayt
    return bytes(cikti)


class Sayfa:
    """Tek bir PDF sayfasının içeriği (koordinatlar PDF düzeninde: sol alt köşe 0,0)."""

    def __init__(self):
        self._komutlar: List[bytes] = []
        self.goruntu_var = False

    def metin(self, x: float, y: float, metin: str, boyut: float = 10) -> "Sayfa":
        self._komutlar.append(
            b"BT /F1 %g Tf 1 0 0 1 %g %g Tm (" % (boyut, x, y) + _kodla(metin) + b") Tj ET"
        )
        return self

    def satirlar(self, x: float, y: float, metinler: Sequence[str], aralik: float = 14, boyut: float = 10) -> float:
        """Alt alta metin satırları yazar; bir sonraki boş satırın y değerini döner."""
        for metin in metinler:
            self.metin(x, y, metin, boyut)
            y -= aralik
        return y

    def cizgi(self, x0: float, y0: float, x1: float, y1: float) -> "Sayfa":
        self._komutlar.append(b"%g %g m %g %g l S" % (x0, y0, x1, y1))
        return self

    def tablo(
        self,
        x: float,
        y: float,
        sutun_genislikleri: Sequence[float],
        satirlar: Sequence[Sequence[Optional[str]]],
        satir_yuksekligi: float = 18,
        cizgili: bool = True,
    ) -> float:
        """Çizgili (pdfplumber'ın tablo olarak tanıyacağı) bir tablo çizer; tablonun alt y değerini döner."""
        toplam_genislik = sum(sutun_genislikleri)
        alt = y - satir_yuksekligi * len(satirlar)
        for i, satir in enumerate(satirlar):
            ust = y - i * satir_yuksekligi
            hx = x
            for genislik, hucre in zip(sutun_genislikleri, satir):
                if hucre:
                    self.metin(hx + 3, ust - satir_yuksekligi + 5, hucre, 9)
                hx += genislik
        if cizgili:
            for i in range(len(satirlar) + 1):
                cy = y - i * satir_yuksekligi
                self.cizgi(x, cy, x + toplam_genislik, cy)
            hx = x
            for genislik in list(sutun_genislikleri) + [0]:
                self.cizgi(hx, y, hx, alt)
                hx += genislik
        return alt

    def goruntu(self, x: float = 100, y: float = 400, genislik: float = 300, yukseklik: float = 300) -> "Sayfa":
        """Metin içermeyen bir görüntü yerleştirir (taranmış belge benzetimi)."""
        self.goruntu_var = True
        self._komutlar.append(b"q %g 0 0 %g %g %g cm /Im1 Do Q" % (genislik, yukseklik, x, y))
        return self

    def icerik(self) -> bytes:
        # Sondaki satır sonu gerekli: pdfminer akışın son komutunu ayraç olmadan okumuyor.
        return b"\n".join(self._komutlar) + b"\n"


def pdf_baytlari(sayfalar: Sequence[Sayfa], sifreli: bool = False) -> bytes:
    """Sayfalardan geçerli bir PDF dosyasının baytlarını üretir.

    sifreli=True ise belgeye kullanıcı parolası gerektiren (ve boş parolayla açılamayan) bir
    şifreleme sözlüğü eklenir; okuyucular belgeyi parola olmadan açamaz.
    """
    nesneler: List[bytes] = []

    def ekle(govde: bytes) -> int:
        nesneler.append(govde)
        return len(nesneler)

    katalog_no = ekle(b"")  # sonradan doldurulur
    sayfalar_no = ekle(b"")
    genislikler = " ".join([str(KARAKTER_GENISLIGI)] * 224).encode()
    font_no = ekle(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences " + _FARKLAR.encode() + b" >> "
        b"/FirstChar 32 /LastChar 255 /Widths [" + genislikler + b"] >>"
    )
    goruntu_no = ekle(
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
        b"/BitsPerComponent 8 /Length 4 >>\nstream\n\x00\xff\xff\x00\nendstream"
    )

    sayfa_nolari = []
    for sayfa in sayfalar:
        icerik = sayfa.icerik()
        icerik_no = ekle(b"<< /Length %d >>\nstream\n" % len(icerik) + icerik + b"\nendstream")
        kaynaklar = b"<< /Font << /F1 %d 0 R >>" % font_no
        if sayfa.goruntu_var:
            kaynaklar += b" /XObject << /Im1 %d 0 R >>" % goruntu_no
        kaynaklar += b" >>"
        sayfa_nolari.append(
            ekle(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Resources " % (sayfalar_no, SAYFA_GENISLIK, SAYFA_YUKSEKLIK)
                + kaynaklar
                + b" /Contents %d 0 R >>" % icerik_no
            )
        )

    nesneler[katalog_no - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % sayfalar_no
    nesneler[sayfalar_no - 1] = (
        b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % n for n in sayfa_nolari) + b"] /Count %d >>" % len(sayfa_nolari)
    )

    sifre_no = None
    if sifreli:
        # Standart güvenlik işleyicisi (RC4, R2). O ve U değerleri hiçbir parolaya karşılık gelmediği için
        # belge boş parolayla doğrulanamaz: okuyucular "parola gerekli" hatası verir.
        sifre_no = ekle(
            b"<< /Filter /Standard /V 1 /R 2 /P -44 "
            b"/O <" + b"11" * 32 + b"> /U <" + b"22" * 32 + b"> >>"
        )

    cikti = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    konumlar = []
    for numara, govde in enumerate(nesneler, start=1):
        konumlar.append(len(cikti))
        cikti += b"%d 0 obj\n" % numara + govde + b"\nendobj\n"
    xref_konumu = len(cikti)
    cikti += b"xref\n0 %d\n0000000000 65535 f \n" % (len(nesneler) + 1)
    for konum in konumlar:
        cikti += b"%010d 00000 n \n" % konum
    fragman = b"<< /Size %d /Root %d 0 R" % (len(nesneler) + 1, katalog_no)
    if sifre_no:
        fragman += b" /Encrypt %d 0 R /ID [<00112233445566778899aabbccddeeff><00112233445566778899aabbccddeeff>]" % sifre_no
    cikti += b"trailer\n" + fragman + b" >>\nstartxref\n%d\n%%%%EOF\n" % xref_konumu
    return bytes(cikti)


def pdf_yaz(yol: Path, sayfalar: Sequence[Sayfa], sifreli: bool = False) -> Path:
    yol = Path(yol)
    yol.write_bytes(pdf_baytlari(sayfalar, sifreli=sifreli))
    return yol

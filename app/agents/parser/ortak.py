"""
Transkript ve ders bilgi paketi ayrıştırıcılarının ortak yardımcıları.

İçerik:
    - Türkçe uyumlu metin sadeleştirme (anahtar kelime eşleştirmesi için)
    - Ders kodu, kredi ve AKTS değerlerinin okunması
    - Kurum ve bölüm bilgisinin belge başlığından bulunması
    - Kişisel veri tespiti (etiket + değer desenleri); kişisel veri içeren metin hiçbir alana ve kanıta alınmaz
      (çıktının merkezi son kontrolü: `app.agents.parser._kisisel_veri_son_kontrolu`)
    - Güven skorunun deterministik hesabı

GÜVEN SKORU
-----------
Güven skoru bir modelin öznel tahmini değildir; iki ölçüden deterministik olarak hesaplanır:

    guven_skoru = yontem_puani × (bulunan_alan_sayisi / beklenen_alan_sayisi)   (2 basamağa yuvarlanır)

    yontem_puani (bilginin nasıl bulunduğu):
        TABLO   = 0.95  Çizgili tablo hücresinden, başlık satırıyla eşleşen sütundan okundu
        ETIKET  = 0.90  "Ders Kodu: ...", "Dersin İçeriği" gibi açık bir etiket/başlık altından okundu
        SATIR   = 0.75  Tablo olmayan bir metin satırından, sütun sırasına göre ayrıştırıldı

    beklenen alanlar:
        Transkript dersi  : ders_kodu, ders_adi, yerel_kredi, not                       (4)
        Ders paketi dersi : ders_kodu, ders_adi, yerel_kredi, ders_aciklamasi,
                            haftalik_konular, ogrenme_ciktilari                          (6)

    Bir alan, değeri sözleşmeye uygun biçimde okunduysa "bulunan" sayılır. Ondalıklı kredi veya
    tanınmayan değer null bırakıldığı için bulunan sayılmaz. AKTS ve dönem skora katılmaz
    (AKTS kullanılmaz; dönem belge düzeyindedir).

    Örnek: tablodan okunan, notu eksik bir transkript dersi -> 0.95 × 3/4 = 0.71
"""

import re
import unicodedata
from typing import Iterable, List, Optional, Tuple

from app.agents.parser.sozlesme import KANIT_METNI_AZAMI, Kanit

YONTEM_TABLO = 0.95
YONTEM_ETIKET = 0.90
YONTEM_SATIR = 0.75

# Sözleşmedeki aralıklar (`_DersOrtak.yerel_kredi` le=30, `akts` le=60). Okuyucular bu aralığın dışındaki
# değeri null döner; aksi hâlde model doğrulaması bütün belgeyi düşürür (testte sözleşmeyle eşitliği denetlenir).
YEREL_KREDI_AZAMI = 30
AKTS_AZAMI = 60

# Türkçe harfler sadeleştirilirken her karakter tek karaktere eşlenir (konumlar korunur).
_SADE = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u",
})

# Ders kodu: 2-5 harf + isteğe bağlı boşluk/tire + 3-4 rakam + isteğe bağlı tek harf (BLM101, MAT 102, CENG-101, FIZ101L)
DERS_KODU_DESENI = r"[A-ZÇĞİÖŞÜ]{2,5}[ \-]?\d{3,4}[A-Z]?"
_DERS_KODU_TAM = re.compile(rf"^{DERS_KODU_DESENI}$")

# ── Kişisel veri ──────────────────────────────────────────────────────────────
# İki katman (ayrıntı: `kisisel_veri_iceriyor`):
#   A) Etiket: kişisel bilgi etiketi + ":" (sadeleştirilmiş metinde). Bir kelimenin metinde geçmesi
#      yetmez ("Doğum ve Kadın Sağlığı" etiket değildir, "Doğum Tarihi: ..." etikettir).
#   B) Değer: e-posta, telefon, doğrulama algoritmasından geçen TC kimlik numarası; etiketli numara
#      ("Öğr. No 2020123456") ve doğum tarihi etiketinin hemen ardından gelen tarih ("Doğum Tarihi 25.12.2004").
#      Tarih ve uzun sayı TEK BAŞINA kişisel veri sayılmaz: ders içeriğinde sınav tarihi, yayın yılı,
#      standart/mevzuat/ISBN numarası olarak doğal biçimde geçer ("3. Hafta (12.03.2024): Ara sınav").
#
# Güçlü etiketler ders içeriğinde neredeyse hiç geçmez; metnin her yerinde aranır.
_GUCLU_ETIKETLER = (
    r"ad(?:i)?\s*(?:ve\s*)?soyad(?:i)?", r"soyad(?:i)?", r"baba\s*adi", r"anne\s*adi",
    r"ogr(?:enci)?\s*\.?\s*(?:no|numarasi|numara)", r"okul\s*(?:no|numarasi)",
    r"t\.?\s?c\.?\s*(?:kimlik\s*)?(?:no|numarasi)", r"kimlik(?:\s*(?:no|numarasi))?", r"tckn",
    r"e\s*-?\s*posta", r"e\s*-?\s*mail", r"telefon(?:\s*(?:no|numarasi))?", r"cep\s*tel(?:efonu)?", r"gsm",
    # Doğum bilgisi etiketleri: "Doğum Tarihi", "Doğum Yeri", "Doğum Yeri/Tarihi", "Doğum Yeri ve Tarihi", "DOB"
    r"phone(?:\s*number)?", r"dogum\s*(?:yeri\s*(?:/|ve)\s*)?(?:tarihi|yeri)", r"date\s*of\s*birth", r"birth\s*date",
    r"dob",
    r"(?:first|last|full)\s*name", r"name\s*surname", r"student\s*(?:id|no|number)",
)
# Zayıf etiketler ("Öğrenci:", "Tel:", "Name:") açıklama/öğrenme çıktısı metinlerinde de geçebilir
# ("...tamamlayan öğrenci: ..."); satır başında her zaman, metin içinde yalnızca kısa alanlarda aranır.
_ZAYIF_ETIKETLER = (r"ogrenci", r"name", r"surname", r"isim", r"tel", r"t\.?\s?c\.?", r"uyruk", r"nationality")
# "Adı:" transkriptte öğrenci adıdır, ders bilgi paketinde ise ders adı etiketidir; ayrıca ele alınır.
# "Dersin Adı:", "Kurum Adı:" gibi kullanımlar kişisel etiket sayılmaz.
_AD_ETIKETI = (
    r"(?<!ders )(?<!dersin )(?<!course )(?<!kurum )(?<!kurumun )(?<!bolum )(?<!bolumun )(?<!program )"
    r"(?<!programin )(?<!universite )(?<!fakulte )(?<!dali )(?<!birim )(?<!okul )ad(?:i)?"
)


def _etiket_deseni(ifadeler, satir_basi: bool) -> re.Pattern:
    on = r"^\s*" if satir_basi else r"(?<![a-z0-9])"
    ayrac = r"\s*[:|]" if satir_basi else r"\s*:"
    return re.compile(rf"{on}(?:{'|'.join(ifadeler)}){ayrac}")


_SATIR_BASI_ETIKET = _etiket_deseni(_GUCLU_ETIKETLER + _ZAYIF_ETIKETLER + (_AD_ETIKETI,), satir_basi=True)
_SATIR_BASI_ETIKET_ADSIZ = _etiket_deseni(_GUCLU_ETIKETLER + _ZAYIF_ETIKETLER, satir_basi=True)
_METIN_ICI_GUCLU_ETIKET = _etiket_deseni(_GUCLU_ETIKETLER, satir_basi=False)
_METIN_ICI_TUM_ETIKET = _etiket_deseni(_GUCLU_ETIKETLER + _ZAYIF_ETIKETLER + (_AD_ETIKETI,), satir_basi=False)
_METIN_ICI_TUM_ETIKET_ADSIZ = _etiket_deseni(_GUCLU_ETIKETLER + _ZAYIF_ETIKETLER, satir_basi=False)

_EPOSTA = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_TELEFON = re.compile(
    r"(?<![\d+])(?:\+\s?90|0)[\s\-]?\(?5\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)"      # cep, 0/+90 ile
    r"|(?<![\d+])\(?5\d{2}\)?[\s\-]\d{3}[\s\-]\d{2}[\s\-]\d{2}(?!\d)"                          # cep, 5xx xxx xx xx
    r"|(?<![\d+])(?:\+\s?90|0)[\s\-]?\(?[2-4]\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)"  # sabit hat
)
# TC kimlik adayı: bitişik 11 hane veya gruplu yazım; yalnızca doğrulama algoritmasından geçerse kişisel sayılır.
_TC_ADAYI = re.compile(r"(?<!\d)\d{11}(?!\d)|(?<!\d)\d{2,4}(?:[ .\-]\d{2,4}){2,5}(?!\d)")
# Etiketli numara (sadeleştirilmiş metinde, iki nokta olmadan da): "Öğr. No 2020123456", "Student ID #2020".
_ETIKETLI_NUMARA = re.compile(
    r"(?<![a-z0-9])(?:ogr(?:enci)?\s*\.?\s*(?:no|numarasi|numara)|okul\s*(?:no|numarasi)|student\s*(?:id|no|number)"
    r"|(?:t\.?\s?c\.?\s*)?kimlik\s*(?:no|numarasi)?|t\.?\s?c\.?\s*(?:no|numarasi)|tckn)\s*\.?\s*[:#\-]?\s*\d"
    r"|(?<![a-z0-9])t\.?\s?c\.?\s+\d{11}(?!\d)"
)
# Doğum tarihi yalnızca açık etiketin HEMEN ardından gelen tarihse kişisel sayılır (iki nokta olmadan da):
# "Doğum Tarihi 25.12.2004", "Date of Birth 2004-12-25". Etiket iki noktayla yazılmışsa ("Doğum Yeri/Tarihi:
# İstanbul / 25.12.2004", "DOB: ...") güçlü etiket kuralı zaten yakalar. Genel metin yakınlığına bakılmaz:
# "Doğum eylemi tarihi 12.03.2024" ve "Doğum sonrası bakım 12.03.2024" ders içeriğidir, korunur.
# "Tahmini doğum tarihi" (beklenen doğum günü) tıbbi bir terimdir, kişisel etiket sayılmaz.
_DOGUM_TARIHI = re.compile(
    r"(?<![a-z0-9])(?<!tahmini )(?<!beklenen )(?:dogum\s*(?:yeri\s*(?:/|ve)\s*)?tarihi|date\s*of\s*birth|birth\s*date|dob)\s*[:\-]?\s*"
    r"(?:\d{1,2}[./\-]\d{1,2}[./\-](?:19|20)\d{2}|(?:19|20)\d{2}-\d{1,2}-\d{1,2})(?!\d)"
)


def tc_kimlik_gecerli(rakamlar: str) -> bool:
    """TC kimlik numarası doğrulama algoritması (11 hane, ilk hane 0 değil, 10. ve 11. hane kontrolü)."""
    if len(rakamlar) != 11 or not rakamlar.isdigit() or rakamlar[0] == "0":
        return False
    d = [int(r) for r in rakamlar]
    if (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def normallestir(metin: str) -> str:
    """Unicode NFC + boşlukları teke indirir."""
    return " ".join(unicodedata.normalize("NFC", metin or "").split())


def sadelestir(metin: str) -> str:
    """Anahtar kelime eşleştirmesi için Türkçe harfleri ASCII karşılığına çevirip küçük harfe indirir.

    Karakter sayısı korunur; sadeleştirilmiş metindeki bir eşleşmenin konumu orijinal metinde de geçerlidir.
    """
    metin = normallestir(metin).translate(_SADE)
    return "".join(k.lower() if len(k.lower()) == 1 else k for k in metin)


def ders_kodu_normallestir(deger: Optional[str]) -> Optional[str]:
    """'blm 101', 'BLM-101' -> 'BLM101'. Ders kodu biçiminde değilse None."""
    if not deger:
        return None
    aday = normallestir(deger).upper()
    if not _DERS_KODU_TAM.match(aday):
        return None
    return re.sub(r"[ \-]", "", aday)


def ders_kodu_mu(deger: Optional[str]) -> bool:
    return ders_kodu_normallestir(deger) is not None


# ── Ders adayının yapısal kontrolü ────────────────────────────────────────────
# Ders kodu desenine (2–5 harf + 3–4 rakam) uyan ama ders olmayan metinler: "AKTS 240 kredilik program...",
# "YÖK 2547 sayılı Kanun...", "ŞUBAT 2024 tarihinde...", "MADDE 1234 hükümleri...", "NO 2020 123456 ...".
# Bu kontrol yalnızca satırda başka bir ders kanıtı (harf notu, sütunlarla hizalı sayılar) YOKSA uygulanır;
# kredi veya not eksikliği tek başına bir dersi elemez.
_DERS_DISI_ONEKLER = frozenset({
    "akts", "ects", "yok", "madde", "kanun", "sayi", "sayfa", "no", "tc", "tckn", "ogr", "tel", "gsm", "faks", "fax",
    "yil", "tarih", "ocak", "subat", "mart", "nisan", "mayis", "eylul", "ekim", "kasim",
})
_KOD_ONEKI = re.compile(r"^[^\d\s\-]+")


def ders_disi_metin(kod_ham: str, ad: Optional[str]) -> bool:
    """Ders koduyla başlayan bu metin bir ders kaydı değil mi (ölçü, mevzuat, tarih, kimlik bilgisi, cümle)?

    Ders dışı sayılır:
      - Kod öneki bilinen bir ders dışı kelime: AKTS, YÖK, MADDE, KANUN, ay adları, NO, TC, TEL ...
      - "Ad" kısmı sayıyla başlıyor ("NO 2020 123456 ...", "TC 100 000 001 46"): ders adı sayıyla başlamaz.
      - "Ad" kısmı küçük harfle başlıyor ("... sayılı Kanun", "... kredilik program"): cümle devamıdır.
      - "Ad" kısmı küçük harfli bir kelime ve noktayla bitiyor ("... uygulanır."): cümledir. Kısaltmalar
        ("Müh. Mat.") ve büyük harfle başlayan kelimeler bu kurala girmez.
    Ad yoksa (yalnızca kod) yalnızca önek kuralı uygulanır.
    """
    onek = _KOD_ONEKI.match(sadelestir(kod_ham))
    if onek and onek.group(0) in _DERS_DISI_ONEKLER:
        return True
    if not ad:
        return False
    kelimeler = ad.split(" ")
    if kelimeler[0].isdigit() or (ad[0].isalpha() and ad[0].islower()):
        return True
    son = kelimeler[-1]
    return son.endswith(".") and len(son.rstrip(".")) >= 4 and son.rstrip(".").islower()


# Ders adında ve transkript satırında 9 haneden uzun bağımsız sayı bulunmaz; bulunuyorsa etiketi okunamamış
# bir öğrenci/kimlik numarasıdır (iki sütunlu sayfada yan sütundan karışmış olabilir). Yalnızca bu kısa alanlarda
# uygulanır; ders içeriğinde ISBN, standart ve mevzuat numaraları doğal olarak geçer (GÖREV 3.1).
_UZUN_NUMARA = re.compile(r"(?<![\d.,/\-])\d{9,}(?![\d.,/\-])")


def uzun_numara_iceriyor(metin: Optional[str]) -> bool:
    return bool(metin and _UZUN_NUMARA.search(normallestir(metin)))


def kredi_oku(deger: Optional[str]) -> Tuple[Optional[int], Optional[str]]:
    """Yerel krediyi okur. Döner: (kredi, sorun).

    sorun: None (başarılı veya boş), "ondalikli" (3,5 gibi), "gecersiz" (sayı değil veya sözleşme
    aralığının dışında: 0–30). "4,0" / "4.00" tam sayı değerli olduğu için 4 kabul edilir.
    """
    if deger is None or not str(deger).strip():
        return None, None
    metin = str(deger).strip().replace(",", ".")
    if not re.fullmatch(r"\d{1,2}(\.\d{1,2})?", metin):
        return None, "gecersiz"
    sayi = float(metin)
    if sayi > YEREL_KREDI_AZAMI:
        return None, "gecersiz"
    if sayi != int(sayi):
        return None, "ondalikli"
    return int(sayi), None


def akts_oku(deger: Optional[str]) -> Optional[float]:
    """AKTS değerini okur (ondalıklı olabilir). Okunamazsa veya 0–60 aralığının dışındaysa None."""
    if deger is None:
        return None
    metin = str(deger).strip().replace(",", ".")
    if not re.fullmatch(r"\d{1,2}(\.\d{1,2})?", metin):
        return None
    sayi = float(metin)
    return sayi if sayi <= AKTS_AZAMI else None


def kisisel_deger_iceriyor(metin: str) -> bool:
    """Katman B: metinde güvenilir biçimde kişisel olduğu belirlenebilen bir değer var mı?

    Kişisel sayılanlar: e-posta; telefon; doğrulama algoritmasından geçen TC kimlik numarası; öğrenci/okul/
    kimlik numarası etiketinin hemen ardından gelen sayı; doğum tarihi etiketinin hemen ardından gelen tarih.
    Etiketsiz uzun sayılar ve etiketsiz tarihler kişisel sayılmaz (yayın yılı, sınav tarihi, ISBN, mevzuat no).
    """
    metin = normallestir(metin)
    if not metin:
        return False
    if _EPOSTA.search(metin) or _TELEFON.search(metin):
        return True
    sade = sadelestir(metin)
    if _ETIKETLI_NUMARA.search(sade) or _DOGUM_TARIHI.search(sade):
        return True
    return any(tc_kimlik_gecerli(re.sub(r"\D", "", aday.group(0))) for aday in _TC_ADAYI.finditer(metin))


def kisisel_veri_iceriyor(metin: Optional[str], siki: bool = False, ad_etiketi: bool = True) -> bool:
    """Metin kişisel veri içeriyor olabilir mi?

    Her zaman: satır başında kişisel bilgi etiketi + ":" (Katman A), metnin herhangi bir yerinde güçlü
    etiket + ":" ("Öğr. No:", "T.C. Kimlik No:") ve kişisel değer desenleri (Katman B).
    siki=True  : kısa alanlar ve ham satırlar (kurum, bölüm, ders adı, not, transkript satırı) için;
                 zayıf etiketler ("Öğrenci:", "Tel:") metnin her yerinde aranır.
    ad_etiketi : satır başındaki "Adı:" kişisel etiket sayılır mı? (Ders bilgi paketinde "Adı:" ders adıdır.)
    """
    if not metin:
        return False
    sade = sadelestir(metin)
    satir_basi = _SATIR_BASI_ETIKET if ad_etiketi else _SATIR_BASI_ETIKET_ADSIZ
    if not siki:
        metin_ici = _METIN_ICI_GUCLU_ETIKET
    else:
        metin_ici = _METIN_ICI_TUM_ETIKET if ad_etiketi else _METIN_ICI_TUM_ETIKET_ADSIZ
    return bool(satir_basi.search(sade) or metin_ici.search(sade)) or kisisel_deger_iceriyor(metin)


def kisisel_etiketle_baslar(metin: Optional[str]) -> bool:
    """Metin açık bir kişisel bilgi etiketiyle mi başlıyor?

    Açık etiket: iki nokta (veya "|") ile biten kişisel bilgi etiketi ("Öğr. No:", "T.C. Kimlik No:", "Adı:",
    "E-posta:", "Tel:", "DOB:"); iki nokta olmadan, etiketin hemen ardından numara ("Öğr. No 2020123456",
    "TCKN 10000000146", "TC 10000000146") veya doğum tarihi etiketinin hemen ardından tarih ("Doğum Tarihi
    25.12.2004"). İki noktasız ve ardından değer gelmeyen etiket kelimeleri ("Telefon ve Telsiz", "Kimlik Kuramı",
    "Öğrenci Toplulukları") ile etiketsiz değerler (e-posta, telefon, TC numarası) etiket sayılmaz.
    """
    if not metin:
        return False
    sade = sadelestir(metin)
    return bool(_SATIR_BASI_ETIKET.match(sade) or _ETIKETLI_NUMARA.match(sade) or _DOGUM_TARIHI.match(sade))


def kisisel_etiketten_once(metin: str) -> str:
    """Metni ilk kişisel bilgi etiketinden önceki kısma kısaltır ('ÖRNEK ÜNİVERSİTESİ Öğrenci: Ali' -> 'ÖRNEK ÜNİVERSİTESİ')."""
    metin = normallestir(metin)
    eslesme = _METIN_ICI_TUM_ETIKET.search(sadelestir(metin))
    if not eslesme:
        return metin
    return metin[:eslesme.start()].strip(" :|,;-–")


def kanit(sayfa: int, metin: str, siki: bool = True) -> Optional[Kanit]:
    """Kanıt oluşturur; metin kişisel veri içeriyorsa kanıt üretilmez (None).

    siki=True ham satırlar içindir (transkript satırı, kurum satırı). Ders bilgi paketinin "Adı:" etiketli
    satırları ve uzun bölüm metinleri için siki=False kullanılır.
    """
    metin = normallestir(metin)
    if not metin or kisisel_veri_iceriyor(metin, siki=siki, ad_etiketi=siki):
        return None
    if len(metin) > KANIT_METNI_AZAMI:
        metin = metin[: KANIT_METNI_AZAMI - 1] + "…"
    return Kanit(sayfa=sayfa, metin=metin)


def guven_skoru(yontem_puani: float, bulunan: int, beklenen: int) -> float:
    """Modül açıklamasındaki formül: yontem_puani × bulunan/beklenen, 2 basamak."""
    if beklenen <= 0:
        return 0.0
    return round(yontem_puani * bulunan / beklenen, 2)


# ── Kurum ve bölüm ────────────────────────────────────────────────────────────

_KURUM_ANAHTARLARI = ("universitesi", "university", "universite", "enstitusu", "yuksekokulu")
_BOLUM_ETIKETI = re.compile(
    r"^(?:bolum(?:u)?|program(?:i)?|anabilim dali|department|programme)\s*[:|]\s*(?P<deger>.+)$"
)
_BOLUM_SONEKI = re.compile(r"^(?P<deger>.+?)\s+(?:bolumu|programi)$")
_DEPARTMENT_OF = re.compile(r"^department of\s+(?P<deger>.+)$")
BASLIK_SATIR_SAYISI = 15


def kurum_ve_bolum_bul(satirlar: Iterable[Tuple[int, str]]):
    """Belge başlığından (ilk sayfanın ilk satırları) kurum ve bölümü bulur.

    satirlar: (sayfa, metin) çiftleri. Kişisel bilgi etiketiyle başlayan satırlar atlanır. Satırın
    ortasında kişisel bilgi etiketi varsa ("ÖRNEK ÜNİVERSİTESİ Öğrenci: Ali Veli") yalnızca etiketten
    önceki kısım kullanılır; o kısım da kişisel veri içeriyorsa satır kullanılmaz (tahmin edilmez).
    Kanıt metni de bu kısaltılmış kısımdır; kişisel veri içeren ham satır kanıt olmaz.
    Döner: (kurum, kurum_kaniti, bolum, bolum_kaniti) — bulunamayanlar None.
    """
    kurum = kurum_kaniti = bolum = bolum_kaniti = None
    for sayfa, metin in satirlar:
        metin = normallestir(metin)
        if not metin or _SATIR_BASI_ETIKET.search(sadelestir(metin)):
            continue
        metin = kisisel_etiketten_once(metin)
        if not metin or kisisel_veri_iceriyor(metin, siki=True):
            continue
        sade = sadelestir(metin)
        if kurum is None and any(anahtar in sade for anahtar in _KURUM_ANAHTARLARI):
            deger = re.sub(r"^t\.?\s?c\.?\s+", "", metin, flags=re.IGNORECASE).strip()
            if deger:
                kurum, kurum_kaniti = deger, kanit(sayfa, metin)
                continue
        if bolum is None:
            for desen in (_BOLUM_ETIKETI, _DEPARTMENT_OF, _BOLUM_SONEKI):
                eslesme = desen.match(sade)
                if eslesme:
                    deger = metin[eslesme.start("deger"):eslesme.end("deger")].strip(" :|")
                    if deger and "fakulte" not in sadelestir(deger):
                        bolum, bolum_kaniti = deger, kanit(sayfa, metin)
                    break
        if kurum and bolum:
            break
    return kurum, kurum_kaniti, bolum, bolum_kaniti


def baslik_satirlari(ogeler, sinir: int = BASLIK_SATIR_SAYISI) -> List[Tuple[int, str]]:
    """İlk sayfanın ilk `sinir` öğesini (sayfa, metin) olarak döner."""
    ilk = [oge for oge in ogeler if oge.sayfa == ogeler[0].sayfa] if ogeler else []
    return [(oge.sayfa, oge.metin) for oge in ilk[:sinir]]

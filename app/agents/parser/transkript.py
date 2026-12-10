"""
Transkript ayrıştırıcısı (kural tabanlı, LLM kullanılmaz).

Belge, `pdf_okuyucu`nun ürettiği öğe akışı (metin satırları ve tablo satırları) üzerinden yukarıdan
aşağıya tek geçişte okunur:

1. Kurum ve bölüm: ilk sayfanın başlık satırlarından (`ortak.kurum_ve_bolum_bul`).
2. Sütun başlığı: "Ders Kodu | Dersin Adı | Kredi | AKTS | Not" gibi bir tablo satırı veya metin
   satırı bulunduğunda sütun düzeni öğrenilir. Sonraki sayfalarda başlık tekrar edilmezse aynı
   sütun sayısındaki tablolar için son başlık kullanılır.
3. Dönem: "2023-2024 Güz", "Bahar Dönemi 2023-2024", "3. Yarıyıl", "Fall 2023" gibi satırlar o
   satırdan sonraki derslerin dönemi olur.
4. Ders satırları:
     - Tablo satırı: hücreler başlıktaki sütunlara göre okunur (yöntem: TABLO).
     - Metin satırı: ders koduyla başlayan satır; sondan not, ardından başlıktaki sayısal sütun
       sayısı kadar sayı alınır, kalan kısım ders adıdır (yöntem: SATIR).
5. AGNO: belgedeki bütün AGNO adayları toplanır ve bağlamına göre değerlendirilir (ayrıntı: `_agno_adaylari`,
   `_agno_sec`). Son eşleşen sayı doğrudan alınmaz. Dönemlik/önceki dönem ortalaması, açıklama cümlesindeki
   sayı ve aralık dışı değer aday olmaz; 100'lük ortalama 4'lük alana yazılmaz. Ölçeği yazılmamış ve 4'ten
   büyük değer ne 4'lük ne 100'lük sayılır. Çelişkili adaylarda değer seçilmez (`agno_belirsiz`); hiçbir etiket
   çelişen bir adayı sessizce geçersiz kılamaz.

Tahmin yapılmaz:
    - Başlıkta "Kredi" sütunu yoksa yerel kredi null olur (yalnızca AKTS varsa `yalnizca_akts` uyarısı).
    - Sütun düzeni bilinmeyen metin satırlarında sayıların hangisinin kredi olduğu varsayılmaz.
    - Ondalıklı kredi kabul edilmez (null + `ondalikli_kredi`).
Öğrenci adı, numarası ve TC kimlik numarası hiçbir alana ve kanıta alınmaz.

Belge türü: Hiçbir derste not yoksa ve belgede AGNO'ya benzeyen hiçbir satır yoksa (ör. transkript diye yüklenen
ders kataloğu) çıktı `basarisiz` + `belge_turu_uyumsuz` olur. AGNO satırı olan belge, notlar okunamasa da kısmidir.
"""

import logging
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from pydantic import ValidationError

from app.agents.parser import ortak
from app.agents.parser.pdf_okuyucu import Oge, PdfIcerigi
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    HataKodu,
    TranskriptCiktisi,
    TranskriptDersi,
    Uyari,
    UyariKodu,
)

logger = logging.getLogger(__name__)

PARSER_SURUMU = "transkript-0.2.9"
BEKLENEN_ALANLAR = 4  # ders_kodu, ders_adi, yerel_kredi, not
# Ders oluşturulurken doğrulamadan geçmeyen alan için mevcut uyarı kodları (AKTS, dönem ve kanıt için kod yoktur).
_ALAN_UYARILARI = {
    "ders_kodu": (UyariKodu.ders_kodu_bulunamadi, "kodu okunamadı."),
    "ders_adi": (UyariKodu.ders_adi_bulunamadi, "adı okunamadı."),
    "yerel_kredi": (UyariKodu.yerel_kredi_bulunamadi, "yerel kredisi okunamadı."),
    "not": (UyariKodu.not_bulunamadi, "notu okunamadı."),
}

# Sütun başlıkları (sadeleştirilmiş). Uzun ifadeler önce denenir.
_SUTUNLAR = {
    "kod": ("ders kodu", "dersin kodu", "course code", "ders no", "course no", "course number", "kodu", "kod", "code"),
    "ad": ("dersin adi", "ders adi", "ders ismi", "course name", "course title", "adi", "ad", "ders", "course"),
    "kredi": ("yerel kredi", "ulusal kredi", "local credits", "local credit", "credit hours", "kredisi", "kredi",
              "credits", "credit", "yk", "kr", "cr"),
    # "ECTS Credits" / "AKTS Kredi" tek sütundur (AKTS); yerel kredi ile karıştırılmaz.
    "akts": ("akts kredisi", "akts kredi", "ects credits", "ects credit", "akts", "ects"),
    "not": ("harf notu", "basari notu", "letter grade", "notu", "not", "harf", "grade"),
    "donem": ("yariyil", "donem", "semester", "term"),
    "t": ("teori", "t"),
    "u": ("uygulama", "uyg", "u"),
    "k": ("k",),
}
_ANA_SUTUNLAR = {"kod", "ad", "kredi", "akts", "not"}
_SAYISAL_SUTUNLAR = ("t", "u", "kredi", "akts")
_SUTUN_DESENI = re.compile(
    r"(?<![a-z0-9])("
    + "|".join(sorted({re.escape(i) for ifadeler in _SUTUNLAR.values() for i in ifadeler}, key=len, reverse=True))
    + r")(?![a-z0-9])"
)
_IFADE_SUTUNU = {ifade: sutun for sutun, ifadeler in _SUTUNLAR.items() for ifade in ifadeler}

_DONEM_DESENI = re.compile(
    r"\d{4}\s*[-/–]\s*\d{4}\s*(?:egitim[- ]ogretim yili\s*)?(?:guz|bahar|yaz)(?:\s*(?:donemi|yariyili|okulu))?"
    r"|(?:guz|bahar|yaz)\s*(?:donemi|yariyili)?\s*\d{4}\s*[-/–]\s*\d{4}"
    r"|(?<!\d)\d{1,2}\s*\.\s*(?:yariyil|donem)(?![a-z])"
    r"|(?:fall|spring|summer)\s+(?:term\s+|semester\s+)?\d{4}(?:\s*[-/]\s*\d{4})?"
    r"|\d{4}\s*[-/]\s*\d{4}\s+(?:fall|spring|summer)"
    # GÖREV 5.6: yılsız dönem başlıkları ("Güz Dönemi", "Spring Semester", "Semester 1", "2nd Semester")
    r"|(?<![a-z])(?:guz|bahar|yaz)\s+(?:donemi|yariyili|okulu)(?![a-z])"
    r"|(?<![a-z])(?:fall|spring|summer)\s+(?:term|semester)(?![a-z])"
    r"|(?<![a-z])(?:semester|term)\s+\d{1,2}(?!\d)"
    r"|(?<!\d)\d{1,2}\s*(?:st|nd|rd|th)\s+(?:semester|term)(?![a-z])"
)
_HARF_NOTU = re.compile(r"^(?:AA|BA|BB|CB|CC|DC|DD|FD|FF|DZ|YT|YZ|NA|EX|MU|G|K|M|E|P|S|U|[A-F][+-]?)$")
_SAYI = re.compile(r"^\d{1,2}(?:[.,]\d{1,2})?$")
_ATLANACAK_SATIRLAR = ("toplam", "genel toplam", "total", "yano", "agno", "gano", "gno", "ano ", "dno", "donem ortalamasi")
_DERS_SATIRI = re.compile(rf"^(?P<kod>{ortak.DERS_KODU_DESENI})\s+(?P<geri>.+)$")


def _sutun_sirasi(sade: str) -> List[str]:
    """Bir başlık metnindeki sütunları soldan sağa sırayla döner ('k' -> kredi, T ve U varsa)."""
    ifadeler = [e.group(1) for e in _SUTUN_DESENI.finditer(sade)]
    sira = []
    for ifade in ifadeler:
        # Metin başlığında hücre sınırı yoktur: "Kod Ad AKTS Kredi Not" iki ayrı sütundur (AKTS, yerel kredi).
        # Başlıkta başka bir kredi sütunu yoksa "akts kredi" ikiye ayrılır; varsa ("Kredi AKTS Kredi") tek
        # sütundur. Tablo hücresinde ("AKTS Kredi" tek hücre) bu ayrım yapılmaz (bkz. `_hucre_sutunu`).
        if ifade == "akts kredi" and not any(_IFADE_SUTUNU[i] == "kredi" for i in ifadeler):
            sira += ["akts", "kredi"]
        else:
            sira.append(_IFADE_SUTUNU[ifade])
    if "t" in sira and "u" in sira:
        sira = ["kredi" if s == "k" else s for s in sira]
    return [s for s in sira if s != "k"]


# Başlık hücresinde sütun ifadesinin yanında bulunabilecek dolgu kelimeleri ("Ders Kodu / Course Code",
# "Yerel Kredi (YK)", "Kredi Değeri"). Bunların dışında bir kelime kalırsa hücre bir sütun başlığı sayılmaz.
_BASLIK_DOLGU = frozenset({"ve", "and", "of", "the", "degeri", "value", "no", "numarasi"})


def _hucre_sutunu(hucre: str) -> Optional[str]:
    """Bir tablo başlık hücresinin sütunu; tanınmıyor veya belirsizse None.

    Önce tam eşleşme ("Kredi", "Harf Notu"). Değilse hücredeki sütun ifadeleri aranır: hepsi aynı sütunu gösteriyorsa
    ve hücrede ifadeler ile dolgu kelimeleri dışında bir şey kalmıyorsa o sütundur ("Ders Kodu / Course Code",
    "Yerel Kredi (YK)", "AKTS Kredisi"). Farklı sütunları gösteren hücre ("Kredi (AKTS)", "Credit / ECTS") ile
    tanınmayan kelime içeren hücre ("Ders Saati") belirsizdir: hiçbir sütuna atanmaz. Tek harfli T/U/K yalnızca tam
    eşleşmede kabul edilir.
    """
    sade = ortak.sadelestir(hucre).strip(" .:")
    if sade in _IFADE_SUTUNU:
        return _IFADE_SUTUNU[sade]
    if len(sade) > 40:
        return None
    sutunlar = set()
    for e in _SUTUN_DESENI.finditer(sade):
        sutun = _IFADE_SUTUNU[e.group(1)]
        if sutun in ("t", "u", "k"):
            return None
        sutunlar.add(sutun)
    kalan = [k for k in re.split(r"[^a-z0-9]+", _SUTUN_DESENI.sub(" ", sade)) if k and k not in _BASLIK_DOLGU]
    return sutunlar.pop() if len(sutunlar) == 1 and not kalan else None


def _tablo_basligi(hucreler: List[Optional[str]]) -> Optional[Dict[str, int]]:
    """Tablo satırı bir sütun başlığıysa {sütun: hücre indeksi} döner.

    Ders kodu içeren satır başlık değildir. Kredi, AKTS, not (ve T/U) sütununu gösteren birden fazla hücre varsa
    ("Kredi | Kredi") o sütun belirsizdir ve eşlemeye alınmaz: değer yanlış hücreden okunmaz. Kod, ad ve dönemde
    ilk hücre kullanılır (iki dilli başlık: "Dersin Adı | Course Name").
    """
    if any(h and ortak.ders_kodu_mu(h) for h in hucreler):
        return None
    eslesme: Dict[str, int] = {}
    belirsiz = set()
    for i, hucre in enumerate(hucreler):
        if not hucre:
            continue
        sutun = _hucre_sutunu(hucre)
        if not sutun:
            continue
        if sutun in eslesme:
            if sutun not in ("kod", "ad", "donem"):
                belirsiz.add(sutun)
        else:
            eslesme[sutun] = i
    for sutun in belirsiz:
        eslesme.pop(sutun)
    if "k" in eslesme:
        k = eslesme.pop("k")
        if "t" in eslesme and "u" in eslesme and "kredi" not in eslesme:
            eslesme["kredi"] = k
    ana = _ANA_SUTUNLAR & set(eslesme)
    if len(ana) >= 2 and ({"kod", "ad"} & ana):
        return eslesme
    return None


def _belirsiz_sayisal_baslik(hucreler: List[Optional[str]], bloklar) -> bool:
    """Başlıkta kredi/AKTS/not bilgisi taşıyan ama hiçbir sütuna güvenle atanamayan hücre var mı?

    "Kredi (AKTS)", "Credit / ECTS" gibi belirsiz hücreler ve bir blokta tekrarlanan kredi/AKTS/not sütunları
    eşlemeye alınmaz; bu durumda belge "kredi sütunu belirsiz" olarak işaretlenir.
    """
    atanmis = {i for _, _, b in bloklar for i in b.values()}
    for i, hucre in enumerate(hucreler):
        if not hucre or i in atanmis:
            continue
        sade = ortak.sadelestir(hucre).strip(" .:")
        if any(_IFADE_SUTUNU[e.group(1)] in ("kredi", "akts", "not") for e in _SUTUN_DESENI.finditer(sade)):
            return True
    return False


def _tablo_bloklari(hucreler: List[Optional[str]]) -> Optional[List[Tuple[int, int, Dict[str, int]]]]:
    """Tablo satırı bir sütun başlığıysa başlık bloklarını döner: [(ilk hücre, son hücre + 1, {sütun: indeks})].

    İki sütunlu sayfada başlık yan yana tekrarlanır ("Kod | Ad | Kredi | Not | Kod | Ad | Kredi | Not"); her tekrar
    ayrı bir bloktur ve satırdaki her blok ayrı bir derstir. Grupların sütun yapısı farklı olabilir (sol grupta AKTS
    var, sağda yok); her blok kendi başlığıyla eşlenir. Bloklardan biri başlık olarak okunamıyorsa (birleştirilmiş
    hücre vb.) yalnızca okunabilen ilk blok kullanılır; o da okunamıyorsa bütün satır tek blok sayılır (tekrarlanan
    kredi/AKTS/not sütunları belirsiz kalır, bkz. `_tablo_basligi`). Değer hiçbir zaman başka grubun hücresinden
    okunmaz.
    """
    ilk = _tablo_basligi(hucreler)
    if not ilk:
        return None
    tek = [(0, len(hucreler), ilk)]
    anahtar = "kod" if "kod" in ilk else "ad"
    baslangiclar = [i for i, h in enumerate(hucreler) if h and _hucre_sutunu(h) == anahtar]
    if len(baslangiclar) < 2:
        return tek
    sinirlar = [0] + baslangiclar[1:] + [len(hucreler)]
    bloklar = []
    for bas, son in zip(sinirlar, sinirlar[1:]):
        blok = _tablo_basligi(hucreler[bas:son])
        if not blok:
            return bloklar[:1] or tek
        bloklar.append((bas, son, {sutun: bas + i for sutun, i in blok.items()}))
    return bloklar


def _metin_tablo_bloklari(sira: List[str]) -> List[Tuple[int, int, Dict[str, int]]]:
    """Metin olarak okunan başlığın (sütun sırası) tablo gövdesine uygulanacak blokları.

    Başlığın her sütun ifadesi tablonun bir hücresine karşılık gelir; yan yana tekrarlanan başlık ayrı bloklardır.
    Tekrarlanan kredi/AKTS/not sütunu belirsizdir, eşlemeye alınmaz (`_tablo_basligi` ile aynı kural).
    """
    blok = _tek_blok(sira)
    bloklar = []
    for k in range(len(sira) // len(blok)):
        bas = k * len(blok)
        eslesme: Dict[str, int] = {}
        belirsiz = set()
        for i, sutun in enumerate(blok):
            if sutun in eslesme:
                if sutun not in ("kod", "ad", "donem"):
                    belirsiz.add(sutun)
            else:
                eslesme[sutun] = bas + i
        for sutun in belirsiz:
            eslesme.pop(sutun)
        bloklar.append((bas, bas + len(blok), eslesme))
    return bloklar


def _tek_blok(sira: List[str]) -> List[str]:
    """Yan yana tekrarlanan metin başlığını ("Kod Ad Kredi Not Kod Ad Kredi Not") tek bloğa indirir."""
    for n in (2, 3, 4):
        if len(sira) % n == 0 and len(sira) // n >= 2 and sira[:len(sira) // n] * n == sira:
            return sira[:len(sira) // n]
    return sira


def _metin_basligi(metin: str) -> Optional[List[str]]:
    """Metin satırı bir sütun başlığıysa sütun sırasını döner (yan yana tekrarlanan başlıkta tek blok)."""
    if ortak.ders_kodu_mu(metin.split(" ")[0]):
        return None
    sira = _tek_blok(_sutun_sirasi(ortak.sadelestir(metin)))
    ana = _ANA_SUTUNLAR & set(sira)
    if len(ana) >= 2 and ({"kod", "ad"} & ana) and len(sira) <= 10:
        return sira
    return None


# Dönem başlığında dönem ifadesinin yanında bulunabilecek kelimeler ("Dönem: 2023-2024 Güz", "1. Yarıyıl (Güz)",
# "2023-2024 Güz Yarıyılı Dersleri"). Başka kelime veya sayı varsa satır başlık değil açıklama/özet metnidir
# ("2023-2024 Bahar dönemi kayıt yenileme ...", "Güz Dönemi Ortalaması: 3,10") ve sonraki derslere uygulanmaz.
_DONEM_BASLIGI_DOLGU = frozenset({
    "donem", "donemi", "yariyil", "yariyili", "egitim", "ogretim", "yili", "yil", "akademik", "okulu", "ders",
    "dersler", "dersleri", "listesi", "guz", "bahar", "yaz", "semester", "term", "academic", "year", "of", "the",
    "courses", "fall", "spring", "summer",
})
# Dönem sütunundaki metin değeri ("Güz", "Bahar", "2023-2024 Güz", "Fall 2023"); sadeleştirilmiş metinde.
_DONEM_DEGERI = re.compile(
    r"^(?:(?:\d{4}\s*[-/]\s*\d{4}\s+)?(?:guz|bahar|yaz|fall|spring|summer)"
    r"(?:\s+(?:donemi|yariyili|okulu|term|semester))?(?:\s+\d{4}(?:\s*[-/]\s*\d{4})?)?"
    r"|\d{1,2}\s*\.\s*(?:yariyil|donem)"            # "1. Yarıyıl", "2. Dönem"
    r"|(?:semester|term)\s*\d{1,2}"                  # "Semester 1"
    r"|\d{1,2}\s*(?:st|nd|rd|th)\s+(?:semester|term)"  # "2nd Semester"
    r")$"
)


def _donem_bul(metin: str) -> Optional[str]:
    """Satır bir dönem başlığıysa dönem metnini (belgedeki yazımıyla) döner.

    Satırda dönem ifadesi dışında yalnızca başlık kelimeleri bulunabilir (`_DONEM_BASLIGI_DOLGU`); dönem geçen
    açıklama veya özet satırı dönem başlığı sayılmaz ve sonraki (başka sayfadaki dahil) derslere uygulanmaz.
    """
    if len(metin) > 80:
        return None
    sade = ortak.sadelestir(metin)
    eslesme = _DONEM_DESENI.search(sade)
    if not eslesme:
        return None
    kalan = sade[:eslesme.start()] + " " + sade[eslesme.end():]
    if any(k not in _DONEM_BASLIGI_DOLGU for k in re.split(r"[^a-z0-9]+", kalan) if k):
        return None
    return ortak.normallestir(metin[eslesme.start():eslesme.end()])


def _donem_ayir(parcalar: List[str], sondan: bool) -> Tuple[List[str], Optional[str]]:
    """Metin satırı parçalarının başından/sonundan dönem sütunu değerini ayırır ("Programlama Güz" -> Güz).

    Yalnızca metin biçimli dönem değeri ayrılır (`_DONEM_DEGERI`); sayısal dönem ("1") ders adındaki sayıdan
    ("Matematik 1") ayırt edilemediği için ayrılmaz. Döner: (kalan parçalar, dönem veya None).
    """
    for uzunluk in (4, 3, 2, 1):
        if len(parcalar) <= uzunluk:
            continue
        aday = parcalar[-uzunluk:] if sondan else parcalar[:uzunluk]
        if _DONEM_DEGERI.match(ortak.sadelestir(" ".join(aday))):
            kalan = parcalar[:-uzunluk] if sondan else parcalar[uzunluk:]
            return kalan, ortak.normallestir(" ".join(aday))
    return parcalar, None


def _degerler_aralikta(degerler: Dict[str, str]) -> bool:
    """Metin satırından sütunlara dağıtılan sayılar kendi sütunlarının sözleşme aralığında mı?"""
    if "kredi" in degerler and ortak.kredi_oku(degerler["kredi"])[1] == "gecersiz":
        return False
    if "akts" in degerler and ortak.akts_oku(degerler["akts"]) is None:
        return False
    return True


# ── Başlık sırasıyla alan eşleme (GÖREV 5.6) ───────────────────────────────────
# Bilinen listede olmayan not ("XY", "BA+", "BB-"). Yalnızca başlıktaki not sütununun yerinde, sayısal sütunlarla
# hizalı sayıların hemen ardında kabul edilir; Roma rakamı ("II") ders adının parçasıdır.
_BILINMEYEN_NOT = re.compile(r"^[A-Z]{1,2}[+\-*]?$")
_ROMA_RAKAMI = re.compile(r"^[IVX]+$")
_SAYISAL_DONEM = re.compile(r"^\d{1,2}$")
_KUYRUK_SUTUNLARI = frozenset(_SAYISAL_SUTUNLAR) | {"not", "donem"}


def _kuyruk(sutunlar: Optional[List[str]]) -> Optional[List[str]]:
    """Metin başlığında ad sütunundan sonraki sütunlar (soldan sağa); satırın sonundaki değerler bunlara aittir.

    Yalnızca her sütun bir kez geçiyor ve hepsi sayısal/not/dönem sütunuysa döner; değilse None (eski kural).
    """
    if not sutunlar or "ad" not in sutunlar:
        return None
    kuyruk = sutunlar[sutunlar.index("ad") + 1:]
    if not kuyruk or len(set(kuyruk)) != len(kuyruk) or not set(kuyruk) <= _KUYRUK_SUTUNLARI:
        return None
    return kuyruk


def _not_degeri_mi(parca: str, bilinmeyen: bool) -> bool:
    return bool(_HARF_NOTU.match(parca)) or (
        bilinmeyen and bool(_BILINMEYEN_NOT.match(parca)) and not _ROMA_RAKAMI.match(parca))


def _sagdan_ata(parcalar: List[str], kuyruk: List[str]):
    """Satırın sonundaki değerleri başlık sırasıyla, sağdan sola sütunlara atar.

    Kurallar:
      - Sayısal sütunların (T, U, kredi, AKTS) her biri tam bir sayı alır; biri eksikse hangisinin eksik olduğu
        bilinemez: atama yapılmaz (None; eski kural ve `kredi_sutunu_belirsiz`). Sayılar sözleşme aralığında olmalıdır.
      - Not sütunu harf notu alır; bilinmeyen biçim ("XY", "BA+") yalnızca sayısal sütun varsa kabul edilir. Sayısal
        not ("85") not sütununa alınmaz; bu durumda not eksik sayılır ve 85 AKTS olamayacağı için atama yapılmaz.
      - Dönem sütunu metin dönemi alır ("Güz", "2023-2024 Güz", "Güz Dönemi", "1. Yarıyıl", "Semester 1", "Fall").
        Sayısal dönem ("1") yalnızca dönem sütunu not sütununun hemen sağındaysa ve önünde not varsa kabul edilir;
        adın hemen ardındaki "1" ders adının parçası sayılır ("Matematik 1").
      - Not ve dönem eksik olabilir: türleri farklı olduğu için diğer alanları kaydırmaz.
    Döner: (ad parçaları, {sayısal sütun: değer}, not, dönem) veya None.
    """
    p = list(parcalar)
    degerler: Dict[str, str] = {}
    not_ham = donem = None
    sayisal_var = any(s in _SAYISAL_SUTUNLAR for s in kuyruk)
    for i in range(len(kuyruk) - 1, -1, -1):
        sutun = kuyruk[i]
        if sutun in _SAYISAL_SUTUNLAR:
            if len(p) < 2 or not _SAYI.match(p[-1]):
                return None
            degerler[sutun] = p.pop()
        elif sutun == "not":
            if len(p) > 1 and _not_degeri_mi(p[-1], sayisal_var):
                not_ham = p.pop()
        else:
            for n in (4, 3, 2, 1):
                if len(p) > n and _DONEM_DEGERI.match(ortak.sadelestir(" ".join(p[-n:]))):
                    donem = ortak.normallestir(" ".join(p[-n:]))
                    del p[-n:]
                    break
            else:
                if (i > 0 and kuyruk[i - 1] == "not" and len(p) > 2 and _SAYISAL_DONEM.match(p[-1])
                        and _not_degeri_mi(p[-2], sayisal_var)):
                    donem = p.pop()
    if not p or not _degerler_aralikta(degerler):
        return None
    if not_ham is not None and not _HARF_NOTU.match(not_ham) and not degerler:
        return None
    if not degerler and not_ham is None:
        return None
    return p, degerler, not_ham, donem


# Ek metinde bağımsız ders kodu. Sınırlar, numaranın parçasını ders kodu sanmamak içindir: "TC 10000000146" ve
# "TESTOĞLU 2020123456" içindeki "TC 1000" / "OĞLU 2020" ders kodu değildir.
_EKTEKI_DERS_KODU = re.compile(rf"(?<!\w){ortak.DERS_KODU_DESENI}(?!\w)")


def _sutun_disi_eki_ayir(parcalar: List[str], sayisal: List[str], sutunlar: Optional[List[str]]):
    """Satırın sonunda, tam bir ders kaydından ("<ad> <sayılar> <harf notu>") sonra gelen ek metni ayırır.

    Yalnızca başlık biliniyor, son sütunu "Not" ve en az bir sayısal sütun içeriyorsa uygulanır. Ayrılan ek metin
    ne ada ne kanıta girer. Ayrılan ekler:
      - Etiketsiz ve tespit edilebilir kişisel veri içermeyen metin (ör. yan sütundaki öğrenci adı; GÖREV 5.2).
      - Açık bir kişisel bilgi etiketiyle başlayan metin ("Öğr. No: ...", "T.C. Kimlik No: ...", "Doğum Tarihi
        ..."; GÖREV 5.2.1). Etiketten sonraki her şey (birden fazla etiketli değer dahil) atılır; dersin adı,
        sayıları ve notu korunur.
    Ayırma yapılmaz:
      - Ek metin bir ders kodu içeriyorsa (aynı satırda ikinci ders; GÖREV 5.3).
      - Ek metin açık etiketle başlamıyor ama tespit edilebilir kişisel veri içeriyorsa (etiketsiz e-posta, telefon,
        TC numarası; iki noktasız "Tel 0532 ..."): ekin nerede başladığı güvenilir değildir; satır olduğu gibi kalır
        ve merkezi kontrol (GÖREV 3) adı ve kanıtı null yapıp `kisisel_veri_ayiklandi` uyarısı üretir.
    Döner: (ad ve sayılar, not) veya None.
    """
    if not sutunlar or sutunlar[-1] != "not" or not sayisal:
        return None
    for i in range(len(parcalar) - 2, len(sayisal) - 1, -1):
        if not _HARF_NOTU.match(parcalar[i]):
            continue
        onceki, ek = parcalar[:i], parcalar[i + 1:]
        sayilar = onceki[-len(sayisal):]
        if not all(_SAYI.match(s) for s in sayilar) or not _degerler_aralikta(dict(zip(sayisal, sayilar))):
            continue
        ek_metin = " ".join(ek)
        # Ders dışı önekli eşleşmeler ("NO 2020", "AKTS 240") ders kodu sayılmaz (ortak.ders_disi_metin).
        if any(not ortak.ders_disi_metin(e.group(0), None) for e in _EKTEKI_DERS_KODU.finditer(ek_metin)):
            return None
        if ortak.kisisel_veri_iceriyor(ek_metin, siki=True) and not ortak.kisisel_etiketle_baslar(ek_metin):
            return None
        return onceki, parcalar[i]
    return None


# ── Aynı satırda birden fazla ders (GÖREV 5.3) ──────────────────────────────────
# Sayısal ders kodu (ör. "1801102"): yalnızca satırdaki ikinci/sonraki ders için, 5–8 hane. 9+ haneli sayı
# öğrenci/kimlik numarasıdır (ortak.uzun_numara_iceriyor), ders kodu sayılmaz.
_SAYISAL_DERS_KODU = re.compile(r"^\d{5,8}$")
_IKI_HARFLI_NOT = re.compile(r"^(?:AA|BA|BB|CB|CC|DC|DD|FD|FF|DZ|YT|YZ|NA|EX|MU)$")


def _kayit_tamam(parcalar: List[str], sayisal: List[str], not_zorunlu: bool,
                 kuyruk: Optional[List[str]] = None) -> bool:
    """Ders bölümü (koddan sonraki parçalar) tam bir ders kaydıyla mı bitiyor?

    Tam kayıt: harf notu ve önünde başlık sütunlarıyla hizalı, geçerli aralıkta sayılar ("... 4 6 AA", tek harfli
    not dahil: "... 4 6 G"). Sayılar hizalı değilse iki harfli not tek başına yeter ("... AA": kredisi eksik ders).
    not_zorunlu=False ise notu eksik ama sayıları hizalı kayıt da tamdır ("... 4 6").
    kuyruk verilirse (GÖREV 5.6) başlık sırasıyla yapılan atama da tam kayıt sayılır: dönem son sütunda veya
    ortada ("... 4 6 AA Güz", "... 4 Güz 6 AA") ve bilinmeyen biçimli not ("... 4 6 BA+").
    """
    if not parcalar:
        return False
    if kuyruk:
        atama = _sagdan_ata(parcalar, kuyruk)
        if atama and (atama[2] is not None or not not_zorunlu):
            return True

    def hizali(sayilar):
        return (len(sayilar) == len(sayisal) and all(_SAYI.match(s) for s in sayilar)
                and _degerler_aralikta(dict(zip(sayisal, sayilar))))

    son = parcalar[-1]
    if _HARF_NOTU.match(son):
        onceki = parcalar[:-1]
        if sayisal:
            if len(onceki) >= len(sayisal) and hizali(onceki[-len(sayisal):]):
                return True
        elif onceki and _SAYI.match(onceki[-1]):
            return True
        return bool(_IKI_HARFLI_NOT.match(son))
    if not_zorunlu or not sayisal or len(parcalar) <= len(sayisal):
        return False
    return hizali(parcalar[-len(sayisal):])


def _sonraki_ders_kodu(parcalar: List[str], i: int) -> Optional[Tuple[str, int, bool]]:
    """parcalar[i] bir ders koduyla başlıyor mu? Döner: (kod, parça sayısı, sayısal mı) veya None.

    Harfli kod tek parça ("BLM102", "CENG-101", "FIZ101L") veya iki parça ("MAT 102") olabilir; ders dışı önekler
    ("AKTS 240", "NO 2020", "TC 100...") kod sayılmaz. Sayısal kod 5–8 hanedir.
    """
    parca = parcalar[i]
    if ortak.ders_kodu_mu(parca) and _EKTEKI_DERS_KODU.fullmatch(parca):
        aday = (parca, 1, False)
    elif i + 1 < len(parcalar) and _EKTEKI_DERS_KODU.fullmatch(f"{parca} {parcalar[i + 1]}"):
        aday = (f"{parca} {parcalar[i + 1]}", 2, False)
    elif _SAYISAL_DERS_KODU.match(parca):
        return parca, 1, True
    else:
        return None
    return None if ortak.ders_disi_metin(aday[0], None) else aday


def _notla_biter(parcalar: List[str]) -> bool:
    """Bir sonraki ders kodundan (veya satır sonundan) önce "<sayı> <harf notu>" var mı?"""
    for j in range(1, len(parcalar)):
        if _sonraki_ders_kodu(parcalar, j):
            return False
        if _HARF_NOTU.match(parcalar[j]) and _SAYI.match(parcalar[j - 1]):
            return True
    return False


def _ders_bolumleri(kod: str, parcalar: List[str], sayisal: List[str],
                    kuyruk: Optional[List[str]] = None) -> List[Tuple[str, List[str]]]:
    """Ders satırını derslere böler: [(kod, koddan sonraki parçalar)]. Tek dersli satırda tek bölüm döner.

    Bir parça yeni ders başlangıcı sayılır, ancak:
      - Ders kodu biçimindedir (bkz. `_sonraki_ders_kodu`) ve ardından en az bir parça gelir.
      - O ana kadarki bölüm tam bir ders kaydıyla biter (bkz. `_kayit_tamam`). Ders adındaki kod benzeri ifadeler
        ("END302 ISO 9001 Kalite Yönetimi ...") bu yüzden bölünmez: önlerinde not/sayı yoktur.
      - Harfli kodun ardından küçük harfle başlayan bir kelime gelmez (cümle devamı).
      - Sayısal kodda: önceki bölüm notla biter, kodun ardından büyük harfle başlayan bir ad gelir ve yeni bölüm de
        bir notla biter. Böylece "... AA 20201234 Zeynep Testoğlu" gibi numara+ad eki ders sayılmaz.
    """
    bolumler: List[Tuple[str, List[str]]] = [(kod, [])]
    i = 0
    while i < len(parcalar):
        aday = _sonraki_ders_kodu(parcalar, i) if bolumler[-1][1] else None
        if aday:
            aday_kod, uzunluk, sayisal_kod = aday
            sonraki = parcalar[i + uzunluk:]
            gecerli = bool(sonraki) and _kayit_tamam(bolumler[-1][1], sayisal, not_zorunlu=sayisal_kod, kuyruk=kuyruk)
            if gecerli and sayisal_kod:
                gecerli = sonraki[0][:1].isalpha() and sonraki[0][:1].isupper() and _notla_biter(sonraki)
            elif gecerli:
                gecerli = not (sonraki[0][:1].isalpha() and sonraki[0][:1].islower())
            if gecerli:
                bolumler.append((aday_kod, []))
                i += uzunluk
                continue
        bolumler[-1][1].append(parcalar[i])
        i += 1
    return bolumler


def _not_bicimi(deger: str) -> bool:
    """Tablo hücresi bir not değeri gibi mi (harf notu veya 0–100 arası sayı)?"""
    return bool(_HARF_NOTU.match(deger) or re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", deger))


def _kodsuz_ders_satiri(kod_ham: Optional[str], ad: Optional[str], kredi: Optional[str], not_: Optional[str]) -> bool:
    """Ders kodu okunamayan tablo satırı bir ders kaydı mı?

    Kodu olmayan gerçek dersler (ör. "Seçmeli Ders | 3 | BB") korunur; bunun için ad ve en az bir kredi/not değeri
    gerekir ve dolu olan kredi/not hücreleri kendi biçiminde olmalıdır. Öğrenci bilgi tablosu satırları
    ("Öğrenci | Ali Veli | Sınıf | 4") bu biçime uymaz. Kod sütununda kimlik/öğrenci numarası gibi bir değer
    varsa (9+ haneli sayı veya kişisel değer) satır ders kaydı sayılmaz.
    """
    if not ad or not (kredi or not_):
        return False
    if kredi and ortak.kredi_oku(kredi)[1] == "gecersiz":
        return False
    if not_ and not _not_bicimi(not_):
        return False
    if kod_ham and (ortak.uzun_numara_iceriyor(kod_ham) or ortak.kisisel_deger_iceriyor(kod_ham)):
        return False
    return True


def _atlanacak(metin: str) -> bool:
    sade = ortak.sadelestir(metin)
    return any(sade.startswith(onek) for onek in _ATLANACAK_SATIRLAR)


# ── AGNO ──────────────────────────────────────────────────────────────────────
# Aday deseni (sadeleştirilmiş metinde). Sırasıyla:
#   [ölçek öneki] [dönemlik niteleyici] ETİKET [(parantez)] [:|=-] DEĞER [/ ölçek üst sınırı]
# Etiket türleri:
#   acik         : açıkça genel/kümülatif ("Genel AGNO", "Genel (Ağırlıklı) Not Ortalaması", "Kümülatif Ortalama")
#   mezuniyet    : "Mezuniyet (Not) Ortalaması"
#   genel        : "AGNO", "GANO", "GNO", "CGPA", "Cumulative GPA" (dönem sonlarında seri halinde de yazılabilir)
#   genel_ort    : "Genel Ortalama" — satırda dönem işareti yoksa (ölçek kuralı diğer etiketlerle aynıdır)
# Dönemlik niteleyici ("Dönem AGNO", "Önceki Dönem AGNO", "Yarıyıl GNO") taşıyan aday reddedilir.
_AGNO_DESENI = re.compile(
    r"(?<![a-z0-9.,])"
    r"(?:(?P<on_olcek>4|100)\s*'?\s*l[iu]k\s+(?:sistem\w*\s+(?:gore\s+)?)?)?"
    r"(?P<nitelik>(?:onceki|previous|gecen)\s+(?:(?:donem|yariyil)\w*\s+|semester\s+|term\s+)?"
    r"|(?:donem|yariyil)\w*\s+|(?:semester|term)\s+)?"
    r"(?:(?P<acik>genel\s+agirlikli\s+not\s+ortalamasi|agirlikli\s+genel\s+not\s+ortalamasi|genel\s+not\s+ortalamasi"
    r"|(?:genel|kumulatif)\s+(?:agno|gano|gno)|kumulatif\s+(?:not\s+)?ortalama(?:si)?)"
    r"|(?P<mezuniyet>mezuniyet\s+(?:not\s+)?ortalamasi)"
    r"|(?P<genel>agno|gano|gno|cgpa|cumulative\s+gpa|cumulative\s+grade\s+point\s+average)"
    r"|(?P<genel_ort>genel\s+ortalama(?:si)?))"
    r"(?![a-z])"
    r"\s*(?:\((?P<parantez>[^)]{0,30})\))?"
    r"\s*[:|=\-]?\s*"
    r"(?P<deger>\d{1,3}(?:[.,]\d{1,3})?)(?!\d)(?![.,]\d)"
    r"(?:\s*/\s*(?P<ust>\d{1,3})(?:[.,]\d{1,2})?(?!\d))?"
)
_PARANTEZ_OLCEGI = re.compile(r"(?<![\d.,])(4|100)(?:[.,]0{1,2})?(?![\d.,]*\d)")
# Değerden sonra bunlar gelirse sayı bir açıklama cümlesinin parçasıdır ("AGNO 2,00'ın altında olan ...").
_ACIKLAMA_DEVAMI = re.compile(
    r"^(?:['’`]"
    r"|(?:altinda|alti|altindaki|uzerinde|uzeri|uzerindeki|ustu|olan|olanlar|olmasi|olmak|olmali\w*|ise|ile"
    r"|den|dan|ten|tan|veya|ya\s+da|gerek\w*|sart\w*|kosul\w*|uzerinden|below|above|or|must|required|and)(?![a-z])"
    r"|ve\s+(?:uzeri|ustu|alti|altinda)(?![a-z]))"
)
_DONEM_ISARETI = re.compile(r"(?<![a-z])(?:donem\w*|yariyil\w*|semester|term|guz|bahar|yaz\s+okulu|fall|spring)(?![a-z])")
_AGNO_TUR_ONCELIGI = {"acik": 0, "mezuniyet": 1, "genel": 2, "genel_ort": 3}


@dataclass
class _AgnoAdayi:
    deger: float
    olcek: int        # 4 veya 100
    tur: str          # acik / mezuniyet / genel / genel_ort
    sayfa: int
    blok: int         # Adaydan önce görülen dönem başlığı sayısı (0: henüz dönem başlığı yok)
    sira: int         # Belgedeki sırası
    metin: str        # Kaynak satır (yalnızca kanıt üretmek için; uyarılara yazılmaz)


def _agno_olcegi(eslesme: re.Match, deger: float) -> Optional[int]:
    """Adayın ölçeği (4 veya 100). Ölçek bilgileri çelişiyorsa veya değer aralık dışındaysa None.

    100'lük ölçek yalnızca açıkça yazılmışsa kabul edilir ("100'lük", "(100)", "/ 100"). Ölçeği yazılmamış
    değer 0–4 aralığındaysa 4'lüktür; 4'ten büyükse ölçeği belirsizdir (yazım hatası veya başka bir ölçek
    olabilir) ve aday olmaz — ne 4'lük alana yazılır ne de `agno_100luk` uyarısını tetikler.
    """
    olcekler = set()
    if eslesme.group("on_olcek"):
        olcekler.add(int(eslesme.group("on_olcek")))
    if eslesme.group("parantez"):
        parantez = _PARANTEZ_OLCEGI.search(eslesme.group("parantez"))
        if parantez:
            olcekler.add(int(parantez.group(1)))
    if eslesme.group("ust"):
        ust = int(eslesme.group("ust"))
        if ust not in (4, 100):
            return None  # "3,12 / 3,40" gibi: ikinci sayı ölçek değil, ne olduğu belirsiz
        olcekler.add(ust)
    if len(olcekler) > 1:
        return None
    if olcekler:
        olcek = olcekler.pop()
    elif deger <= 4:
        olcek = 4
    else:
        return None   # Ölçek yazılmamış, değer 4'lük olamaz; 100'lük olduğu da varsayılmaz
    return olcek if 0 <= deger <= olcek else None


def _agno_adaylari(oge: Oge, blok: int, sira: int) -> List[_AgnoAdayi]:
    """Bir satırdaki geçerli AGNO adaylarını döner (reddedilenler listeye girmez)."""
    sade = ortak.sadelestir(oge.metin)
    adaylar = []
    for eslesme in _AGNO_DESENI.finditer(sade):
        if eslesme.group("nitelik"):
            continue  # Dönem / önceki dönem ortalaması genel AGNO değildir
        if _ACIKLAMA_DEVAMI.match(sade[eslesme.end():].lstrip()):
            continue  # Açıklama cümlesindeki sayı
        deger = float(eslesme.group("deger").replace(",", "."))
        olcek = _agno_olcegi(eslesme, deger)
        if olcek is None:
            continue
        tur = next(t for t in _AGNO_TUR_ONCELIGI if eslesme.group(t))
        if tur == "genel_ort" and _DONEM_ISARETI.search(sade):
            continue  # "Genel Ortalama" yalnızca dönemlik olmadığı açıksa
        adaylar.append(_AgnoAdayi(deger, olcek, tur, oge.sayfa, blok, sira, oge.metin))
    return adaylar


def _temsilci(adaylar: List[_AgnoAdayi]) -> _AgnoAdayi:
    """Aynı değeri taşıyan adaylar arasından kanıt olarak gösterilecek olan: en açık etiket, sonra en son geçen."""
    return min(adaylar, key=lambda a: (_AGNO_TUR_ONCELIGI[a.tur], -a.sira))


def _dortluk_agno_sec(adaylar: List[_AgnoAdayi]) -> Optional[_AgnoAdayi]:
    """4'lük adaylardan güncel genel AGNO'yu seçer; güvenilir seçim yoksa None (belirsiz).

    Hiçbir aday, farklı değer taşıyan başka bir adayı sessizce geçersiz kılamaz. Değer yalnızca şu
    durumlarda seçilir:
      1. Bütün adaylar aynı değeri taşıyor.
      2. Düz adaylar ("AGNO/GNO/CGPA") geçerli bir dönem sonu kümülatif serisi oluşturuyor; açık/mezuniyet
         etiketli aday varsa hepsi aynı değerde ve serinin son değeriyle aynı.
    """
    if len({a.deger for a in adaylar}) == 1:
        return _temsilci(adaylar)
    acik = [a for a in adaylar if a.tur in ("acik", "mezuniyet")]
    seri = _donem_sonu_serisi([a for a in adaylar if a.tur not in ("acik", "mezuniyet")])
    if seri is None:
        return None
    if acik:
        # Açık etiket, seriyi yalnızca serinin güncel değerini doğruluyorsa kanıt olarak öne geçer.
        return _temsilci(acik) if {a.deger for a in acik} == {seri[0].deger} else None
    return _temsilci(seri)


def _donem_sonu_serisi(adaylar: List[_AgnoAdayi]) -> Optional[List[_AgnoAdayi]]:
    """Dönem sonlarında yazılan kümülatif AGNO serisinin son dönem bloğundaki adaylar; geçerli seri yoksa None.

    Yalnızca "AGNO/GNO/CGPA" etiketleri, her dönem bloğunda tek değer, en az iki farklı dönem. Güncel değer
    son dönem bloğundakidir; dönem başlığından önce (belge başında) yazılan değer varsa onunla aynı olmalıdır.
    """
    if not adaylar or any(a.tur != "genel" for a in adaylar):
        return None
    bloklar: Dict[int, set] = {}
    for a in adaylar:
        bloklar.setdefault(a.blok, set()).add(a.deger)
    donem_bloklari = [b for b in bloklar if b >= 1]
    if len(donem_bloklari) < 2 or any(len(degerler) > 1 for degerler in bloklar.values()):
        return None
    son_blok = max(donem_bloklari)
    guncel = next(iter(bloklar[son_blok]))
    if 0 in bloklar and bloklar[0] != {guncel}:
        return None
    return [a for a in adaylar if a.blok == son_blok]


def _agno_sec(adaylar: List[_AgnoAdayi]):
    """Döner: (seçilen aday veya None, uyarı kodu veya None, uyarı sayfası)."""
    dortluk = [a for a in adaylar if a.olcek == 4]
    yuzluk = [a for a in adaylar if a.olcek == 100]
    if dortluk:
        secilen = _dortluk_agno_sec(dortluk)
        return (secilen, None, None) if secilen else (None, UyariKodu.agno_belirsiz, None)
    if yuzluk:
        sayfalar = {a.sayfa for a in yuzluk}
        return None, UyariKodu.agno_100luk, (sayfalar.pop() if len(sayfalar) == 1 else None)
    return None, UyariKodu.agno_bulunamadi, None


_AGNO_UYARI_MESAJLARI = {
    UyariKodu.agno_bulunamadi: "Mevcut AGNO bulunamadı.",
    UyariKodu.agno_belirsiz: "Belgede birbiriyle çelişen birden fazla genel AGNO değeri var; değer seçilmedi.",
    UyariKodu.agno_100luk: "Yalnızca 100'lük ortalama bulundu; 4'lük AGNO alanı boş bırakıldı (dönüşüm yapılmaz).",
}


# ── Satırlara bölünmüş ders adları (GÖREV 5.5) ────────────────────────────────────
_DEVAM_EN_COK_ARA_SATIR = 2      # Kaydı tamamlayan satırdan önce en fazla iki salt ad satırı (üç satırlık ad)
_DEVAM_SATIR_ARALIGI = 25        # Devam satırı, önceki satırın en fazla bu kadar pt altında olmalı (aynı sayfa)
_DEVAM_METNI_AZAMI = 80
# Tabloda yalnızca ad hücresi dolu satır ders grubu başlığı da olabilir ("Seçmeli Dersler", "Zorunlu Dersler",
# "Elective Courses"); bunlar önceki dersin adına eklenmez.
_GRUP_BASLIGI = re.compile(r"(?<![a-z])(?:dersler|dersleri|zorunlu|secmeli|elective|compulsory|courses)(?![a-z])")


@dataclass
class _BekleyenDers:
    oge: Oge                         # Dersin başladığı satır (kanıt sayfası)
    kod: str
    parcalar: List[str]              # Koddan sonraki parçalar
    sayisal: List[str]
    kanit_metni: Optional[str]       # Satır tek başına yazılırsa kullanılacak kanıt (G5.3 bölümü veya None)
    ara_satirlar: List[Oge]          # Henüz kaydı tamamlamamış salt ad satırları


def _eksik_ad_kaydi(kod: str, parcalar: List[str], sayisal: List[str], kuyruk: Optional[List[str]] = None) -> bool:
    """Ders bölümü, adı bir sonraki satırda devam edebilecek eksik bir kayıt mı ("BLM101 Bilgisayar")?

    Yalnızca not ve sayı içermeyen, kişisel veri içermeyen, ders kaydı biçimindeki ad parçaları beklemeye alınır.
    Not, sayı veya ek metin içeren satırlar (G5.2/G5.2.1/G5.3 kuralları) eskisi gibi hemen işlenir.
    """
    if not parcalar or _kayit_tamam(parcalar, sayisal, not_zorunlu=False, kuyruk=kuyruk):
        return False
    if kuyruk and "donem" in kuyruk and _donem_ayir(parcalar, sondan=True)[1]:
        return False  # "BLM101 Programlama Güz": dönem sütunu değeri var, ad devam etmez
    if any(_HARF_NOTU.match(p) or _SAYI.match(p) for p in parcalar):
        return False
    ad = " ".join(parcalar)
    if ortak.kisisel_veri_iceriyor(ad, siki=True) or ortak.uzun_numara_iceriyor(ad):
        return False
    return not ortak.ders_disi_metin(kod, ad)


_SAYFA_BILGISI = re.compile(r"(?<![a-z])(?:sayfa|page)\s*\d|^\s*\d{1,3}\s*/\s*\d{1,3}\s*$|^\s*-\s*\d{1,3}\s*-\s*$")


def _cumle_mi(metin: str) -> bool:
    """Metin küçük harfli bir kelime ve noktayla bitiyor mu ("... üretilmiştir.")? Kısaltmalar ("Müh.") sayılmaz."""
    son = metin.rstrip().split(" ")[-1]
    return son.endswith(".") and len(son.rstrip(".")) >= 4 and son.rstrip(".").islower()


def _devam_metni_uygun(metin: str) -> bool:
    """Metin satırı bir ders adının devamı olabilir mi? Ders satırı, başlık, dönem ifadesi, toplam/ortalama,
    etiketli (":") veya dipnot ("*", "(") satırı ile kişisel veri içeren satır devam satırı değildir."""
    if not metin or len(metin) > _DEVAM_METNI_AZAMI or ":" in metin or metin[0] in "*(-•[":
        return False
    sade = ortak.sadelestir(metin)
    if _DERS_SATIRI.match(metin) or _metin_basligi(metin) or _DONEM_DESENI.search(sade) or _atlanacak(metin):
        return False
    if _SAYFA_BILGISI.search(sade) or _cumle_mi(metin):
        return False  # Sayfa altbilgisi ("Sayfa 1/2", "Page 2") veya açıklama cümlesi (GÖREV 5.7)
    return not (ortak.kisisel_veri_iceriyor(metin, siki=True) or ortak.uzun_numara_iceriyor(metin))


# ── Atlanan ders satırları (GÖREV 5.7) ─────────────────────────────────────────
# Atlanma nedenleri (uyarı mesajında; satırın ham metni mesaja yazılmaz).
_NEDEN_KOD_YOK = "ders kodu belirlenemedi"
_NEDEN_BASLIK_YOK = "sütun yapısı belirsiz; tablo satırı bilinen bir sütun başlığıyla eşleşmedi"
_NEDEN_GRUP_BELIRSIZ = "tablo grubunun sütun yapısı belirsiz; bu gruptaki ders okunamadı"
_NEDEN_KAYIT_EKSIK = "ders kaydı tamamlanamadı (kodun ardında ad, kredi veya not yok)"
_NEDEN_AYRILAMADI = "aynı satırdaki bu ders önceki dersten güvenli biçimde ayrılamadı"
_NEDEN_DEVAM = "dersin adının devamı olabilecek satır güvenli biçimde birleştirilemedi"
_KODSUZ_DERS_METNI_AZAMI = 120


def _kodsuz_ders_kaydi(metin: str, kuyruk: Optional[List[str]]) -> bool:
    """Ders kodu olmayan metin satırı yine de bir ders kaydı gibi mi ("Programlama 4 6 AA")?

    Yalnızca başlık biliniyor ve başlıkta not ile en az bir sayısal sütun varsa değerlendirilir. Satır başlık
    sırasıyla tam olarak eşlenmeli (`_sagdan_ata`): bütün sayısal sütunlar dolu ve not bilinen bir harf notu
    olmalıdır. Toplam/ortalama satırları, etiketli (":") satırlar, kişisel veri veya uzun numara içeren satırlar ve
    adı büyük harfle başlamayan satırlar (cümle, sayfa numarası, açıklama) ders kaydı sayılmaz.
    """
    if not kuyruk or "not" not in kuyruk or not any(s in _SAYISAL_SUTUNLAR for s in kuyruk):
        return False
    if len(metin) > _KODSUZ_DERS_METNI_AZAMI or ":" in metin or _atlanacak(metin):
        return False
    if ortak.kisisel_veri_iceriyor(metin, siki=True) or ortak.uzun_numara_iceriyor(metin):
        return False
    atama = _sagdan_ata(metin.split(" "), kuyruk)
    if not atama or not atama[2] or not _HARF_NOTU.match(atama[2]):
        return False
    ad = atama[0]
    return (ad[0][:1].isalpha() and ad[0][:1].isupper() and any(len(k) >= 3 and k.isalpha() for k in ad)
            and not any(_SAYI.match(k) for k in ad))


def _ad_icindeki_ders_kodu(ad: Optional[str]) -> Optional[str]:
    """Ders adının içinde bağımsız, tek parça bir ders kodu var mı ("Programlama BLM102 Matematik")?

    Aynı satırdaki ikinci ders ayrılamadığında (G5.3 koşulları sağlanmadığında) ilk dersin adına karışır. Yalnızca
    tek parça kodlar ("BLM102", "CENG-101") dikkate alınır; ad içindeki standart/mevzuat numaraları ("ISO 9001")
    ve ders dışı önekler sayılmaz.
    """
    for kelime in (ad or "").split(" "):
        if (_EKTEKI_DERS_KODU.fullmatch(kelime) and ortak.ders_kodu_mu(kelime) and any(c.isdigit() for c in kelime)
                and not ortak.ders_disi_metin(kelime, None)):
            return kelime
    return None


class _Ayristirici:
    def __init__(self, icerik: PdfIcerigi):
        self.icerik = icerik
        self.dersler: List[TranskriptDersi] = []
        self.uyarilar: List[Uyari] = []
        self.donem: Optional[str] = None
        # Tablo başlığı blokları: (ilk hücre, son hücre + 1, {sütun: hücre indeksi}); yan yana tekrarlanan başlıkta >1
        self.tablo_basligi: Optional[List[Tuple[int, int, Dict[str, int]]]] = None
        self.tablo_sutun_sayisi: Optional[int] = None
        self.metin_sutunlari: Optional[List[str]] = None
        self.gorulen_basliklar: List[set] = []
        self.belirsiz_kredi = False
        # Adı sonraki satırlarda devam edebilecek, henüz yazılmamış metin dersi (GÖREV 5.5; bkz. `_devam_satiri`)
        self.bekleyen: Optional[_BekleyenDers] = None
        # Bir önceki ve bu öğedeki tablo satırının dersleri: {blok sırası: self.dersler indeksi}
        self.onceki_tablo_dersleri: Optional[Dict[int, int]] = None
        self.son_tablo_dersleri: Optional[Dict[int, int]] = None
        # Atlanan satır raporu (GÖREV 5.7): öğenin sayfadaki sırası ve raporlanmış öğeler (tekrar önlemi)
        self.satir_sirasi: Dict[int, int] = {}
        self.atlanan_ogeler: set = set()
        self.son_kodsuz_aday: Optional[Oge] = None  # Yalnızca koddan oluşan son satır (sonraki satırla tek uyarı)
        self.son_devam_uyarisi: Optional[Oge] = None  # Birleştirilemeyen ad devamının son satırı (aynı ders, tek uyarı)
        self.basliksiz_atlananlar: List[Tuple[Oge, str]] = []  # Bilinen başlıkla eşleşmeyen tablo satırları

    # ── Yardımcılar ─────────────────────────────────────────────────────────
    def _uyar(self, kod: UyariKodu, mesaj: str, ders_kodu=None, alan=None, sayfa=None):
        self.uyarilar.append(Uyari(kod=kod, mesaj=mesaj, ders_kodu=ders_kodu, alan=alan, sayfa=sayfa))

    def _atlandi(self, oge: Oge, neden: str, kod_ham: Optional[str] = None,
                 sonuc: str = "Satır ders listesine eklenmedi."):
        """Ders olma ihtimali yüksek ama işlenemeyen satırı `ders_satiri_atlandi` uyarısıyla raporlar.

        Aynı öğe (satır) yalnızca bir kez raporlanır. Mesaj satırın ham metnini içermez: yalnızca sayfa, satırın
        sayfadaki sırası ve atlanma nedeni. Ders kodu yalnızca biçimi doğrulanmışsa (ders kodu deseni) yazılır.
        """
        if id(oge) in self.atlanan_ogeler:
            return
        self.atlanan_ogeler.add(id(oge))
        ders_kodu = ortak.ders_kodu_normallestir(kod_ham) if kod_ham and ortak.ders_kodu_mu(kod_ham) else None
        sira = self.satir_sirasi.get(id(oge))
        yer = f"{oge.sayfa}. sayfanın {sira}. satırı" if sira else f"{oge.sayfa}. sayfadaki bir satır"
        self._uyar(UyariKodu.ders_satiri_atlandi,
                   f"{yer} bir ders kaydı olabilir ancak işlenemedi: {neden}. {sonuc}",
                   ders_kodu=ders_kodu, alan="ders", sayfa=oge.sayfa)

    def _ders_ekle(self, oge: Oge, yontem: float, kod_ham, ad, kredi_ham, akts_ham, not_ham, kredi_sutunu_var: bool,
                   kanit_metni: Optional[str] = None, donem: Optional[str] = None):
        """donem: dersin kendi satırındaki dönem sütunu değeri; yoksa son dönem başlığı kullanılır."""
        ders_kodu = ortak.ders_kodu_normallestir(kod_ham)
        ad = ortak.normallestir(ad) if ad else None
        if not ders_kodu and not ad:
            return
        # Uyarı mesajları yalnızca ders kodunu (biçimi doğrulanmış) ve sayfa numarasını içerir;
        # ders adı veya ham hücre değeri mesaja yazılmaz.
        etiket = f"{ders_kodu} dersinin" if ders_kodu else f"{oge.sayfa}. sayfadaki bir dersin"

        if not ders_kodu:
            self._uyar(UyariKodu.ders_kodu_bulunamadi, f"{etiket} kodu okunamadı.", alan="ders_kodu", sayfa=oge.sayfa)
        if not ad:
            self._uyar(UyariKodu.ders_adi_bulunamadi, f"{etiket} adı okunamadı.",
                       ders_kodu=ders_kodu, alan="ders_adi", sayfa=oge.sayfa)

        yerel_kredi = None
        if kredi_sutunu_var:
            yerel_kredi, sorun = ortak.kredi_oku(kredi_ham)
            if sorun == "ondalikli":
                # Ham hücre değeri mesaja yazılmaz; değer, dersin kanıtında (kaynak satır) görülebilir.
                self._uyar(UyariKodu.ondalikli_kredi,
                           f"{etiket} kredisi ondalıklı; ondalıklı yerel kredi kabul edilmez.",
                           ders_kodu=ders_kodu, alan="yerel_kredi", sayfa=oge.sayfa)
            elif yerel_kredi is None:
                self._uyar(UyariKodu.yerel_kredi_bulunamadi, f"{etiket} yerel kredisi okunamadı.",
                           ders_kodu=ders_kodu, alan="yerel_kredi", sayfa=oge.sayfa)

        not_degeri = ortak.normallestir(not_ham) if not_ham else None
        if not_degeri and len(not_degeri) > 10:
            not_degeri = None
        if not not_degeri:
            self._uyar(UyariKodu.not_bulunamadi, f"{etiket} notu okunamadı.",
                       ders_kodu=ders_kodu, alan="not", sayfa=oge.sayfa)

        # Satır kişisel veri içeriyorsa kanıt null olur. "kod + ad" yedeği kullanılmaz: ad da aynı satırdan
        # geldiği için kişisel veriyi yeniden çıktıya taşıyabilir.
        kanit = ortak.kanit(oge.sayfa, kanit_metni or oge.metin)
        if kanit is None:
            self._uyar(UyariKodu.kisisel_veri_ayiklandi,
                       f"{etiket} kaynak satırı kişisel veri içerdiği için kanıt olarak saklanmadı.",
                       ders_kodu=ders_kodu, alan="kanit", sayfa=oge.sayfa)
        alanlar = {"ders_kodu": ders_kodu, "ders_adi": ad, "yerel_kredi": yerel_kredi, "akts": ortak.akts_oku(akts_ham),
                   "not": not_degeri, "donem": donem or self.donem, "kanit": kanit}
        ders = self._ders_olustur(alanlar, yontem, oge, etiket)
        if ders is None:
            return
        ders._kaynak_sayfa = oge.sayfa
        self.dersler.append(ders)

    def _ders_olustur(self, alanlar: dict, yontem: float, oge: Oge, etiket: str) -> Optional[TranskriptDersi]:
        """Dersi oluşturur. Bir alan sözleşme doğrulamasından geçmezse yalnızca o alan null yapılır ve uyarılır;
        hata bu dersin dışına (belgenin diğer derslerine) yayılmaz.

        Yalnızca alan düzeyindeki pydantic `ValidationError` ele alınır. Model düzeyindeki doğrulama hatası veya
        başka bir istisna (programlama hatası) yakalanmaz; `ayristir` bunu `beklenmeyen_hata` olarak loglar.
        """
        def olustur():
            bulunan = sum(alanlar[a] is not None for a in ("ders_kodu", "ders_adi", "yerel_kredi", "not"))
            return TranskriptDersi(**alanlar, guven_skoru=ortak.guven_skoru(yontem, bulunan, BEKLENEN_ALANLAR))

        try:
            return olustur()
        except ValidationError as hata:
            gecersiz = {hata_ayrinti["loc"][0] for hata_ayrinti in hata.errors() if hata_ayrinti["loc"]}
            if not gecersiz or not gecersiz <= set(alanlar):
                raise
        ders_kodu = alanlar["ders_kodu"] if "ders_kodu" not in gecersiz else None
        for alan in sorted(gecersiz):
            alanlar[alan] = None
            # Değer mesaja ve loga yazılmaz; yalnızca alan adı.
            logger.warning("Transkript dersinin '%s' alanı sözleşme doğrulamasından geçmedi; alan boş bırakıldı.", alan)
            if alan in _ALAN_UYARILARI:
                kod, mesaj = _ALAN_UYARILARI[alan]
                self._uyar(kod, f"{etiket} {mesaj}", ders_kodu=ders_kodu, alan=alan, sayfa=oge.sayfa)
        if not alanlar["ders_kodu"] and not alanlar["ders_adi"]:
            return None  # Kod ve ad olmadan ders sözleşmede yer alamaz; sorun yukarıdaki uyarılarla bildirildi
        return olustur()

    # ── Satır türleri ───────────────────────────────────────────────────────
    def _tablo_satiri(self, oge: Oge):
        hucreler = oge.hucreler
        bloklar = _tablo_bloklari(hucreler)
        if bloklar:
            self.tablo_basligi, self.tablo_sutun_sayisi = bloklar, len(hucreler)
            self.gorulen_basliklar.extend(set(b) for _, _, b in bloklar)
            if _belirsiz_sayisal_baslik(hucreler, bloklar):
                self.belirsiz_kredi = True
            return
        dolu = [h for h in hucreler if h]
        if not any(ortak.ders_kodu_mu(h) for h in dolu):
            donem = _donem_bul(oge.metin)
            if donem:
                self.donem = donem
                return
        if _atlanacak(dolu[0]):
            return
        if self.tablo_basligi is None or len(hucreler) != self.tablo_sutun_sayisi:
            # Tablo bilinen hiçbir başlıkla güvenilir biçimde eşleşmiyor (başlıksız tablo veya sütun sayısı değişmiş).
            # Sütunlar tahmin edilmez; satır ders kodu içeriyorsa belge "kredi sütunu belirsiz" olarak işaretlenir
            # (mevcut genel uyarı; ayrıştırma durumu kısmi). Atlanan satırların ayrıntılı raporu GÖREV 5.7 kapsamında.
            kodlar = [h for h in dolu if ortak.ders_kodu_mu(h)]
            if kodlar:
                self.belirsiz_kredi = True
                # Ayrı uyarı üretilmez: belge genelindeki `kredi_sutunu_belirsiz` uyarısı bu satırları sayfa ve
                # satır sırasıyla birlikte bildirir (aynı neden için tek uyarı; bkz. `calistir`).
                if id(oge) not in self.atlanan_ogeler:
                    self.atlanan_ogeler.add(id(oge))
                    self.basliksiz_atlananlar.append((oge, kodlar[0]))
            return
        if self.onceki_tablo_dersleri and self._tablo_devam_satiri(oge, hucreler):
            return
        # Başlığı okunamayan grup (yan yana tablolarda ikinci grup): o gruptaki ders kodu raporlanır (GÖREV 5.7).
        kapsam = {i for bas, son, _ in self.tablo_basligi for i in range(bas, son)}
        disarida = [h for i, h in enumerate(hucreler) if i not in kapsam and h and ortak.ders_kodu_mu(h)]
        if disarida:
            self._atlandi(oge, _NEDEN_GRUP_BELIRSIZ, disarida[0], sonuc="Bu gruptaki ders ders listesine eklenmedi.")
        dersler: Dict[int, int] = {}
        for blok_no, (bas, son, b) in enumerate(self.tablo_basligi):
            # Yan yana tekrarlanan başlık bloklarında her blok ayrı bir derstir; kanıtı yalnızca kendi hücreleridir
            # (blok satırın tamamı değilse, ör. okunamayan ikinci grup, diğer grubun hücreleri kanıta girmez).
            tum_satir = (bas, son) == (0, len(hucreler))
            kanit_metni = None if tum_satir else " ".join(h for h in hucreler[bas:son] if h)
            onceki_sayi = len(self.dersler)
            self._tablo_dersi(oge, hucreler, b, kanit_metni)
            if len(self.dersler) > onceki_sayi:
                dersler[blok_no] = len(self.dersler) - 1
        self.son_tablo_dersleri = dersler or None

    def _tablo_devam_satiri(self, oge: Oge, hucreler: List[Optional[str]]) -> bool:
        """Tablo satırı, bir önceki tablo satırındaki ders adlarının devamıysa adları birleştirir ve True döner.

        Devam satırında her blokta yalnızca ad hücresi dolu olabilir (kod, kredi, AKTS, not boş); ad hücresi dolu
        bloğun bir önceki satırda adı okunmuş bir dersi bulunmalı ve metin `_devam_metni_uygun` olmalıdır. Adı
        okunamamış (null) derse devam eklenmez: ad ilk satırdan okunamadıysa ilişki güvenilir değildir. Dersin diğer
        alanları değişmez; kanıta yalnızca bu satırın o bloğa ait hücreleri eklenir.
        """
        eklenecek: Dict[int, str] = {}
        for blok_no, (bas, son, b) in enumerate(self.tablo_basligi):
            dolu = [i for i in range(bas, son) if hucreler[i]]
            if not dolu:
                continue
            if dolu != [b.get("ad")]:
                return False
            ders_no = self.onceki_tablo_dersleri.get(blok_no)
            metin = hucreler[dolu[0]]
            if (ders_no is None or not self.dersler[ders_no].ders_adi or not _devam_metni_uygun(metin)
                    or _GRUP_BASLIGI.search(ortak.sadelestir(metin))):
                return False
            eklenecek[ders_no] = metin
        if not eklenecek:
            return False
        tum_satir = len(self.tablo_basligi) == 1
        guncel = {}
        for ders_no, metin in eklenecek.items():
            ders = self.dersler[ders_no]
            yeni_ad = ortak.normallestir(f"{ders.ders_adi} {metin}")
            if len(yeni_ad) > 300:
                return False
            kanit = ders.kanit
            if kanit is not None:
                kanit = ortak.kanit(kanit.sayfa, f"{kanit.metin} {oge.metin if tum_satir else metin}")
            guncel[ders_no] = ders.model_copy(update={"ders_adi": yeni_ad, "kanit": kanit})
        for ders_no, ders in guncel.items():
            self.dersler[ders_no] = ders
        self.son_tablo_dersleri = self.onceki_tablo_dersleri  # Ad üçüncü satırda da devam edebilir
        return True

    def _tablo_dersi(self, oge: Oge, hucreler: List[Optional[str]], b: Dict[str, int], kanit_metni: Optional[str]):
        def hucre(sutun):
            i = b.get(sutun)
            return hucreler[i] if i is not None and i < len(hucreler) else None

        kod_ham, ad = hucre("kod"), hucre("ad")
        if "kod" not in b and ad:  # Kod ayrı sütunda değilse ders adının başında olabilir
            eslesme = _DERS_SATIRI.match(ad)
            if eslesme:
                kod_ham, ad = eslesme.group("kod"), eslesme.group("geri")
        if not ortak.ders_kodu_mu(kod_ham) and not _kodsuz_ders_satiri(kod_ham, ad, hucre("kredi"), hucre("not")):
            return
        # Dönem sütunu varsa dersin dönemi kendi hücresidir (ada veya krediye karışmaz); yoksa dönem başlığı kullanılır.
        donem = ortak.normallestir(hucre("donem") or "") or None
        if donem and len(donem) > 60:
            donem = None
        self._ders_ekle(oge, ortak.YONTEM_TABLO, kod_ham, ad, hucre("kredi"), hucre("akts"), hucre("not"),
                        kredi_sutunu_var="kredi" in b, kanit_metni=kanit_metni, donem=donem)

    def _bekleyeni_yaz(self):
        """Bekleyen dersi, devam satırı bulunmadığı için tek satırlık kaydıyla yazar (G5.5 öncesi davranış)."""
        if self.bekleyen:
            b, self.bekleyen = self.bekleyen, None
            self._metin_dersi(b.oge, b.kod, b.parcalar, b.sayisal, b.kanit_metni)
            if b.ara_satirlar:
                # Adın devamı gibi görünen satırlar kaydı tamamlamadı: ders ilk satırıyla yazıldı, bu satırlar kullanılmadı.
                self._atlandi(b.ara_satirlar[0], _NEDEN_DEVAM, b.kod, sonuc="Ders, ilk satırındaki adıyla eklendi.")
                self.son_devam_uyarisi = b.ara_satirlar[-1]

    def _metin_bolumlerini_isle(self, oge: Oge, bolumler, sayisal: List[str], kanit_her_zaman: bool,
                                ilk_oge: Optional[Oge] = None):
        """Ders bölümlerini işler; son bölüm adı devam edebilecek eksik bir kayıtsa beklemeye alınır."""
        for n, (kod, parcalar) in enumerate(bolumler):
            kanit_metni = " ".join([kod] + parcalar) if (kanit_her_zaman or len(bolumler) > 1) else None
            kaynak = ilk_oge if (n == 0 and ilk_oge is not None) else oge
            if n == len(bolumler) - 1 and _eksik_ad_kaydi(kod, parcalar, sayisal, _kuyruk(self.metin_sutunlari)):
                self.bekleyen = _BekleyenDers(kaynak, kod, list(parcalar), sayisal, kanit_metni, [])
                continue
            self._metin_dersi(kaynak, kod, parcalar, sayisal, kanit_metni)

    def _devam_satiri(self, oge: Oge) -> bool:
        """Satır bekleyen dersin adının devamıysa işler ve True döner.

        Devam satırı aynı sayfada, bir önceki satırın hemen altında olmalı ve `_devam_metni_uygun` olmalıdır.
        Bekleyen dersin parçalarıyla birleştirilen metin tam bir ders kaydı oluşturuyorsa (not veya başlıkla hizalı
        sayılar; G5.3 `_kayit_tamam`) satırlar birleşir: ad devam satırındaki kelimelerle tamamlanır, kredi/AKTS/not
        devam satırından okunur, kanıt ilgili satırların birleşimidir. Birleşik metinde yeni bir ders başlıyorsa
        (G5.3) o ders ayrı işlenir. Kaydı tamamlamayan salt ad satırı (sayı/not içermeyen) en fazla iki kez
        ara satır olarak tutulur. Diğer her durumda False döner ve bekleyen ders tek satırlık haliyle yazılır.
        """
        b = self.bekleyen
        onceki = b.ara_satirlar[-1] if b.ara_satirlar else b.oge
        if oge.sayfa != onceki.sayfa or not (0 < oge.ust - onceki.ust <= _DEVAM_SATIR_ARALIGI):
            return False
        if not _devam_metni_uygun(oge.metin):
            return False
        parcalar = oge.metin.split(" ")
        birlesik = b.parcalar + [p for ara in b.ara_satirlar for p in ara.metin.split(" ")] + parcalar
        kuyruk = _kuyruk(self.metin_sutunlari)
        bolumler = _ders_bolumleri(b.kod, birlesik, b.sayisal, kuyruk)
        if len(bolumler) > 1 or _kayit_tamam(bolumler[0][1], b.sayisal, not_zorunlu=False, kuyruk=kuyruk):
            self.bekleyen = None
            self._metin_bolumlerini_isle(oge, bolumler, b.sayisal, kanit_her_zaman=True, ilk_oge=b.oge)
            return True
        if len(b.ara_satirlar) < _DEVAM_EN_COK_ARA_SATIR and not any(
                _HARF_NOTU.match(p) or _SAYI.match(p) for p in parcalar):
            b.ara_satirlar.append(oge)
            return True
        return False

    def _metin_satiri(self, oge: Oge):
        onceki_kod_satiri, self.son_kodsuz_aday = self.son_kodsuz_aday, None
        if self.bekleyen:
            if self._devam_satiri(oge):
                return
            self._bekleyeni_yaz()
        sutunlar = _metin_basligi(oge.metin)
        if sutunlar:
            self.metin_sutunlari = sutunlar
            self.gorulen_basliklar.append(set(sutunlar))
            # Başlık metin olarak, ders kayıtları tablo olarak okunabilir: bu başlık, sonraki (başlıksız) tablonun
            # sütunlarıdır. Yalnızca hücre sayısı başlıktaki sütun sayısına eşit tablolara uygulanır.
            tam = _sutun_sirasi(ortak.sadelestir(oge.metin))
            self.tablo_basligi, self.tablo_sutun_sayisi = _metin_tablo_bloklari(tam), len(tam)
            return
        eslesme = _DERS_SATIRI.match(oge.metin)
        if not eslesme:
            donem = _donem_bul(oge.metin)
            if donem:
                self.donem = donem
                return
            # GÖREV 5.7: ders olma ihtimali yüksek ama işlenemeyen satırlar raporlanır (ham metin yazılmaz).
            metin = oge.metin.strip()
            if _EKTEKI_DERS_KODU.fullmatch(metin) and ortak.ders_kodu_mu(metin) and not ortak.ders_disi_metin(metin, None):
                self._atlandi(oge, _NEDEN_KAYIT_EKSIK, metin)  # Yalnızca ders kodu
                self.son_kodsuz_aday = oge
            elif _kodsuz_ders_kaydi(metin, _kuyruk(self.metin_sutunlari)):
                devam = self.son_devam_uyarisi
                if (onceki_kod_satiri is not None and onceki_kod_satiri.sayfa == oge.sayfa
                        and 0 < oge.ust - onceki_kod_satiri.ust <= _DEVAM_SATIR_ARALIGI):
                    self.atlanan_ogeler.add(id(oge))  # Bir önceki satırdaki kodun kaydı: aynı ders, tek uyarı
                elif (devam is not None and devam.sayfa == oge.sayfa
                      and 0 < self.satir_sirasi.get(id(oge), 0) - self.satir_sirasi.get(id(devam), 0) <= 3):
                    self.atlanan_ogeler.add(id(oge))  # Birleştirilemeyen ad devamının kaydı: zaten raporlandı
                else:
                    self._atlandi(oge, _NEDEN_KOD_YOK)
            return

        sayisal = [s for s in (self.metin_sutunlari or []) if s in _SAYISAL_SUTUNLAR]
        # Aynı satırda birden fazla ders olabilir (iki sütunlu sayfa: "BLM101 ... 4 6 AA BLM102 ... 3 5 BA").
        # Satır, tam bir ders kaydından sonra başlayan her ders kodunda bölünür; her bölüm ayrı ders olarak
        # işlenir ve kanıtı yalnızca kendi bölümüdür. Tek dersli satırda davranış değişmez.
        bolumler = _ders_bolumleri(eslesme.group("kod"), eslesme.group("geri").split(" "), sayisal,
                                   _kuyruk(self.metin_sutunlari))
        self._metin_bolumlerini_isle(oge, bolumler, sayisal, kanit_her_zaman=False)

    def _gomulu_kodu_raporla(self, oge: Oge, ad: Optional[str]):
        """Ders adına başka bir dersin kodu karışmışsa (G5.3 bölünmesi güvenli değil) o dersi raporlar."""
        gomulu = _ad_icindeki_ders_kodu(ad)
        if gomulu:
            self._atlandi(oge, _NEDEN_AYRILAMADI, gomulu,
                          sonuc="Ders, önceki dersin adına karışmış olabilir; ayrı ders olarak eklenmedi.")

    def _metin_dersi(self, oge: Oge, kod: str, parcalar: List[str], sayisal: List[str], kanit_metni: Optional[str]):
        if not parcalar:
            return  # Yalnızca kod (ad, sayı, not yok): ders kaydı değildir
        parcalar = list(parcalar)
        sutunlar = self.metin_sutunlari or []
        donem = None
        degerler: Dict[str, str] = {}
        kredi_sutunu_var = "kredi" in sayisal
        sutun_uyumsuz = sondaki_sayi_var = False
        kuyruk = _kuyruk(sutunlar)
        atama = _sagdan_ata(parcalar, kuyruk) if kuyruk else None
        if atama:
            # GÖREV 5.6: değerler başlık sırasıyla atanır (dönem ortada/sonda, AKTS krediden önce, bilinmeyen not).
            parcalar, degerler, not_ham, donem = atama
            if "donem" in sutunlar and "donem" not in kuyruk:
                parcalar, donem = _donem_ayir(parcalar, sondan=False)  # Dönem adın önünde
            ad = " ".join(parcalar) or None
            self._gomulu_kodu_raporla(oge, ad)
            self._ders_ekle(oge, ortak.YONTEM_SATIR, kod, ad, degerler.get("kredi"), degerler.get("akts"),
                            not_ham, kredi_sutunu_var=kredi_sutunu_var, kanit_metni=kanit_metni, donem=donem)
            return
        if "donem" in sutunlar and sutunlar[-1] == "donem":
            parcalar, donem = _donem_ayir(parcalar, sondan=True)  # "... 4 AA Güz": dönem son sütun
        not_ham = parcalar.pop() if parcalar and _HARF_NOTU.match(parcalar[-1]) else None
        if not_ham is None:
            # İki sütunlu sayfada yan sütunun metni ders satırının sonuna karışmış olabilir ("... 4 6 AA Ali Veli",
            # "... 4 6 AA Öğr. No: ..."). Başlıkta "Not" son sütunsa, tam bir ders kaydından sonra gelen etiketsiz
            # veya açık etiketli metin bu satırın parçası değildir: ne ada ne kanıta alınır.
            bolunme = _sutun_disi_eki_ayir(parcalar, sayisal, self.metin_sutunlari)
            if bolunme:
                parcalar, not_ham = bolunme
                kanit_metni = " ".join([kod] + parcalar + [not_ham])
        if sayisal:
            sondaki = []
            while parcalar and len(sondaki) < len(sayisal) and _SAYI.match(parcalar[-1]):
                sondaki.insert(0, parcalar.pop())
            if len(sondaki) == len(sayisal):
                degerler = dict(zip(sayisal, sondaki))
            if degerler and not _degerler_aralikta(degerler):
                # Sayılardan biri kendi sütununun geçerli aralığında değil ("4 6 85": 85 AKTS olamaz). Sayılar
                # büyük olasılıkla sütunlarla hizalı değildir; hiçbiri krediye/AKTS'ye yazılmaz, ada da eklenmez.
                degerler = {}
                while parcalar and _SAYI.match(parcalar[-1]):
                    parcalar.pop()
            sutun_uyumsuz = not degerler
        else:
            while parcalar and _SAYI.match(parcalar[-1]):
                parcalar.pop()
                sondaki_sayi_var = True
        if "donem" in sutunlar and donem is None and "ad" in sutunlar:
            # Dönem sütunu adın önünde veya ardında: değeri ada karışmaz ("Programlama Güz 4 AA").
            parcalar, donem = _donem_ayir(parcalar, sondan=sutunlar.index("donem") > sutunlar.index("ad"))
        ad = " ".join(parcalar) or None
        # Ders kodu desenine uymak tek başına yetmez. Satırda ders kaydı yapısı (harf notu veya başlık sütunlarıyla
        # hizalı sayılar) yoksa metin ders kaydı biçiminde olmalıdır; "AKTS 240 kredilik ...", "YÖK 2547 sayılı ...",
        # "NO 2020 123456 ..." ders değildir. Bu durumda satır yok sayılır (uyarı üretilmez, ders oluşmaz).
        if not_ham is None and not degerler and ortak.ders_disi_metin(kod, ad):
            return
        if sutun_uyumsuz:
            kredi_sutunu_var = False
            self._uyar(UyariKodu.kredi_sutunu_belirsiz,
                       "Satırdaki sayılar başlıktaki sütunlarla eşleşmedi; yerel kredi belirlenemedi.",
                       ders_kodu=ortak.ders_kodu_normallestir(kod), alan="yerel_kredi", sayfa=oge.sayfa)
        if sondaki_sayi_var:
            self.belirsiz_kredi = True
        self._gomulu_kodu_raporla(oge, ad)
        self._ders_ekle(oge, ortak.YONTEM_SATIR, kod, ad, degerler.get("kredi"), degerler.get("akts"),
                        not_ham, kredi_sutunu_var=kredi_sutunu_var, kanit_metni=kanit_metni, donem=donem)

    # ── Ana akış ────────────────────────────────────────────────────────────
    def calistir(self) -> TranskriptCiktisi:
        ogeler = self.icerik.ogeler()
        for sayfa in self.icerik.sayfalar:
            for sira, oge in enumerate(sayfa.ogeler, start=1):
                self.satir_sirasi[id(oge)] = sira
        kurum, kurum_kaniti, bolum, bolum_kaniti = ortak.kurum_ve_bolum_bul(ortak.baslik_satirlari(ogeler))

        agno_adaylari: List[_AgnoAdayi] = []
        donem_blogu = 0
        for sira, oge in enumerate(ogeler):
            onceki_donem = self.donem
            self.onceki_tablo_dersleri, self.son_tablo_dersleri = self.son_tablo_dersleri, None
            if oge.tablo_satiri:
                self.son_kodsuz_aday = None
                self._bekleyeni_yaz()
                self._tablo_satiri(oge)
            else:
                self._metin_satiri(oge)
            if self.donem != onceki_donem:
                donem_blogu += 1
            agno_adaylari.extend(_agno_adaylari(oge, donem_blogu, sira))
        self._bekleyeni_yaz()

        if not self.dersler:
            return basarisiz_cikti(HataKodu.ders_bulunamadi)
        # Hiçbir derste not yok ve belgede AGNO'ya benzeyen tek satır bile yoksa belge transkript değildir
        # (ör. transkript diye yüklenen ders kataloğu): notsuz "kısmi" sonuç yerine başarısız. Notları okunamayan
        # ama AGNO satırı olan gerçek transkript kısmi kalır; hoca düzeltebilir.
        if not agno_adaylari and all(d.not_ is None for d in self.dersler):
            return basarisiz_cikti(HataKodu.belge_turu_uyumsuz)

        secilen, agno_uyarisi, agno_uyari_sayfasi = _agno_sec(agno_adaylari)
        agno = secilen.deger if secilen else None
        agno_kaniti = ortak.kanit(secilen.sayfa, secilen.metin) if secilen else None

        genel: List[Uyari] = []

        def genel_uyari(kod, mesaj, sayfa=None):
            genel.append(Uyari(kod=kod, mesaj=mesaj, alan="mevcut_agno" if kod in _AGNO_UYARI_MESAJLARI else None,
                               sayfa=sayfa))

        if kurum is None:
            genel_uyari(UyariKodu.kurum_bulunamadi, "Kurum (üniversite) adı bulunamadı.")
        if bolum is None:
            genel_uyari(UyariKodu.bolum_bulunamadi, "Bölüm adı bulunamadı.")
        if agno_uyarisi:
            genel_uyari(agno_uyarisi, _AGNO_UYARI_MESAJLARI[agno_uyarisi], agno_uyari_sayfasi)
        if all(d.donem is None for d in self.dersler):
            genel_uyari(UyariKodu.donem_bulunamadi, "Derslerin dönem bilgisi bulunamadı.")
        sutunlar = set().union(*self.gorulen_basliklar) if self.gorulen_basliklar else set()
        if "kredi" not in sutunlar and "akts" in sutunlar:
            genel_uyari(UyariKodu.yalnizca_akts,
                        "Belgede yerel kredi sütunu yok, yalnızca AKTS var; yerel kredi boş bırakıldı (AKTS kullanılmaz).")
            for oge, kod in self.basliksiz_atlananlar:  # Genel uyarı bu satırları bildirmiyor: ayrı ayrı raporlanır
                self.atlanan_ogeler.discard(id(oge))
                self._atlandi(oge, _NEDEN_BASLIK_YOK, kod)
        elif self.belirsiz_kredi or (not sutunlar):
            mesaj = "Sütun başlığı bulunamadı; satırlardaki sayıların hangisinin yerel kredi olduğu belirlenemedi."
            sayfa = None
            if self.basliksiz_atlananlar:
                # GÖREV 5.7: bilinen başlıkla eşleşmeyen tablo satırları (olası dersler) aynı uyarıda, ham metin
                # olmadan bildirilir: sayfa ve satır sırası.
                yerler = "; ".join(f"{o.sayfa}. sayfa {self.satir_sirasi.get(id(o), '?')}. satır"
                                   for o, _ in self.basliksiz_atlananlar[:10])
                if len(self.basliksiz_atlananlar) > 10:
                    yerler += "; ..."
                mesaj += (f" Bilinen bir sütun başlığıyla eşleşmeyen {len(self.basliksiz_atlananlar)} tablo satırı"
                          f" ders listesine eklenmedi ({yerler}).")
                sayfalar = {o.sayfa for o, _ in self.basliksiz_atlananlar}
                sayfa = sayfalar.pop() if len(sayfalar) == 1 else None
            genel_uyari(UyariKodu.kredi_sutunu_belirsiz, mesaj, sayfa)
        for sayfa in self.icerik.sayfalar:
            if sayfa.metinsiz_goruntu:
                self.uyarilar.append(Uyari(kod=UyariKodu.goruntu_tabanli_sayfa, sayfa=sayfa.numara,
                                           mesaj=f"{sayfa.numara}. sayfa görüntü tabanlı; bu sayfa okunamadı."))

        uyarilar = genel + self.uyarilar
        return TranskriptCiktisi(
            parser_surumu=PARSER_SURUMU,
            ayrisma_durumu=AyrismaDurumu.kismi if uyarilar else AyrismaDurumu.tamamlandi,
            uyarilar=uyarilar,
            kurum=kurum,
            kurum_kaniti=kurum_kaniti,
            bolum=bolum,
            bolum_kaniti=bolum_kaniti,
            mevcut_agno=agno,
            agno_kaniti=agno_kaniti,
            dersler=self.dersler,
        )


def basarisiz_cikti(hata_kodu: HataKodu) -> TranskriptCiktisi:
    return TranskriptCiktisi(parser_surumu=PARSER_SURUMU, ayrisma_durumu=AyrismaDurumu.basarisiz, hata_kodu=hata_kodu)


def transkript_ayristir(icerik: PdfIcerigi) -> TranskriptCiktisi:
    """Okunmuş PDF içeriğinden transkript çıktısı üretir."""
    return _Ayristirici(icerik).calistir()

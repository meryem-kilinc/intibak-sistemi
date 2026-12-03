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
"""

import logging
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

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

PARSER_SURUMU = "transkript-0.2.2"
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
    "kod": ("ders kodu", "dersin kodu", "course code", "kodu", "kod", "code"),
    "ad": ("dersin adi", "ders adi", "ders ismi", "course name", "course title", "adi", "ders", "course"),
    "kredi": ("yerel kredi", "ulusal kredi", "kredisi", "kredi", "credits", "credit", "kr", "cr"),
    "akts": ("akts kredisi", "ects credit", "akts", "ects"),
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
)
_HARF_NOTU = re.compile(r"^(?:AA|BA|BB|CB|CC|DC|DD|FD|FF|DZ|YT|YZ|NA|EX|MU|G|K|M|E|P|S|U|[A-F][+-]?)$")
_SAYI = re.compile(r"^\d{1,2}(?:[.,]\d{1,2})?$")
_ATLANACAK_SATIRLAR = ("toplam", "genel toplam", "total", "yano", "agno", "gano", "gno", "ano ", "dno", "donem ortalamasi")
_DERS_SATIRI = re.compile(rf"^(?P<kod>{ortak.DERS_KODU_DESENI})\s+(?P<geri>.+)$")


def _sutun_sirasi(sade: str) -> List[str]:
    """Bir başlık metnindeki sütunları soldan sağa sırayla döner ('k' -> kredi, T ve U varsa)."""
    sira = [_IFADE_SUTUNU[e.group(1)] for e in _SUTUN_DESENI.finditer(sade)]
    if "t" in sira and "u" in sira:
        sira = ["kredi" if s == "k" else s for s in sira]
    return [s for s in sira if s != "k"]


def _tablo_basligi(hucreler: List[Optional[str]]) -> Optional[Dict[str, int]]:
    """Tablo satırı bir sütun başlığıysa {sütun: hücre indeksi} döner."""
    eslesme: Dict[str, int] = {}
    for i, hucre in enumerate(hucreler):
        if not hucre:
            continue
        sade = ortak.sadelestir(hucre).strip(" .:")
        sutun = _IFADE_SUTUNU.get(sade)
        if sutun and sutun not in eslesme:
            eslesme[sutun] = i
    if "k" in eslesme:
        k = eslesme.pop("k")
        if "t" in eslesme and "u" in eslesme and "kredi" not in eslesme:
            eslesme["kredi"] = k
    ana = _ANA_SUTUNLAR & set(eslesme)
    if len(ana) >= 2 and ({"kod", "ad"} & ana):
        return eslesme
    return None


def _metin_basligi(metin: str) -> Optional[List[str]]:
    """Metin satırı bir sütun başlığıysa sütun sırasını döner."""
    if ortak.ders_kodu_mu(metin.split(" ")[0]):
        return None
    sira = _sutun_sirasi(ortak.sadelestir(metin))
    ana = _ANA_SUTUNLAR & set(sira)
    if len(ana) >= 2 and ({"kod", "ad"} & ana) and len(sira) <= 10:
        return sira
    return None


def _donem_bul(metin: str) -> Optional[str]:
    """Satır bir dönem başlığıysa dönem metnini (belgedeki yazımıyla) döner."""
    if len(metin) > 80:
        return None
    sade = ortak.sadelestir(metin)
    eslesme = _DONEM_DESENI.search(sade)
    if not eslesme:
        return None
    return ortak.normallestir(metin[eslesme.start():eslesme.end()])


def _degerler_aralikta(degerler: Dict[str, str]) -> bool:
    """Metin satırından sütunlara dağıtılan sayılar kendi sütunlarının sözleşme aralığında mı?"""
    if "kredi" in degerler and ortak.kredi_oku(degerler["kredi"])[1] == "gecersiz":
        return False
    if "akts" in degerler and ortak.akts_oku(degerler["akts"]) is None:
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


class _Ayristirici:
    def __init__(self, icerik: PdfIcerigi):
        self.icerik = icerik
        self.dersler: List[TranskriptDersi] = []
        self.uyarilar: List[Uyari] = []
        self.donem: Optional[str] = None
        self.tablo_basligi: Optional[Dict[str, int]] = None
        self.tablo_sutun_sayisi: Optional[int] = None
        self.metin_sutunlari: Optional[List[str]] = None
        self.gorulen_basliklar: List[set] = []
        self.belirsiz_kredi = False

    # ── Yardımcılar ─────────────────────────────────────────────────────────
    def _uyar(self, kod: UyariKodu, mesaj: str, ders_kodu=None, alan=None, sayfa=None):
        self.uyarilar.append(Uyari(kod=kod, mesaj=mesaj, ders_kodu=ders_kodu, alan=alan, sayfa=sayfa))

    def _ders_ekle(self, oge: Oge, yontem: float, kod_ham, ad, kredi_ham, akts_ham, not_ham, kredi_sutunu_var: bool):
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
        kanit = ortak.kanit(oge.sayfa, oge.metin)
        if kanit is None:
            self._uyar(UyariKodu.kisisel_veri_ayiklandi,
                       f"{etiket} kaynak satırı kişisel veri içerdiği için kanıt olarak saklanmadı.",
                       ders_kodu=ders_kodu, alan="kanit", sayfa=oge.sayfa)
        alanlar = {"ders_kodu": ders_kodu, "ders_adi": ad, "yerel_kredi": yerel_kredi, "akts": ortak.akts_oku(akts_ham),
                   "not": not_degeri, "donem": self.donem, "kanit": kanit}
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
        baslik = _tablo_basligi(hucreler)
        if baslik:
            self.tablo_basligi, self.tablo_sutun_sayisi = baslik, len(hucreler)
            self.gorulen_basliklar.append(set(baslik))
            return
        dolu = [h for h in hucreler if h]
        if not any(ortak.ders_kodu_mu(h) for h in dolu):
            donem = _donem_bul(oge.metin)
            if donem:
                self.donem = donem
                return
        if self.tablo_basligi is None or len(hucreler) != self.tablo_sutun_sayisi or _atlanacak(dolu[0]):
            return
        b = self.tablo_basligi

        def hucre(sutun):
            i = b.get(sutun)
            return hucreler[i] if i is not None and i < len(hucreler) else None

        kod_ham, ad = hucre("kod"), hucre("ad")
        if "kod" not in b and ad:  # Kod ayrı sütunda değilse ders adının başında olabilir
            eslesme = _DERS_SATIRI.match(ad)
            if eslesme:
                kod_ham, ad = eslesme.group("kod"), eslesme.group("geri")
        if not (ortak.ders_kodu_mu(kod_ham) or (ad and (hucre("kredi") or hucre("not")))):
            return
        self._ders_ekle(oge, ortak.YONTEM_TABLO, kod_ham, ad, hucre("kredi"), hucre("akts"), hucre("not"),
                        kredi_sutunu_var="kredi" in b)

    def _metin_satiri(self, oge: Oge):
        sutunlar = _metin_basligi(oge.metin)
        if sutunlar:
            self.metin_sutunlari = sutunlar
            self.gorulen_basliklar.append(set(sutunlar))
            return
        eslesme = _DERS_SATIRI.match(oge.metin)
        if not eslesme:
            donem = _donem_bul(oge.metin)
            if donem:
                self.donem = donem
            return

        parcalar = eslesme.group("geri").split(" ")
        not_ham = parcalar.pop() if parcalar and _HARF_NOTU.match(parcalar[-1]) else None
        sayisal = [s for s in (self.metin_sutunlari or []) if s in _SAYISAL_SUTUNLAR]
        degerler: Dict[str, str] = {}
        kredi_sutunu_var = "kredi" in sayisal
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
            if not degerler:
                kredi_sutunu_var = False
                self._uyar(UyariKodu.kredi_sutunu_belirsiz,
                           "Satırdaki sayılar başlıktaki sütunlarla eşleşmedi; yerel kredi belirlenemedi.",
                           ders_kodu=ortak.ders_kodu_normallestir(eslesme.group("kod")), alan="yerel_kredi", sayfa=oge.sayfa)
        else:
            while parcalar and _SAYI.match(parcalar[-1]):
                parcalar.pop()
                self.belirsiz_kredi = True
        ad = " ".join(parcalar) or None
        self._ders_ekle(oge, ortak.YONTEM_SATIR, eslesme.group("kod"), ad, degerler.get("kredi"), degerler.get("akts"),
                        not_ham, kredi_sutunu_var=kredi_sutunu_var)

    # ── Ana akış ────────────────────────────────────────────────────────────
    def calistir(self) -> TranskriptCiktisi:
        ogeler = self.icerik.ogeler()
        kurum, kurum_kaniti, bolum, bolum_kaniti = ortak.kurum_ve_bolum_bul(ortak.baslik_satirlari(ogeler))

        agno_adaylari: List[_AgnoAdayi] = []
        donem_blogu = 0
        for sira, oge in enumerate(ogeler):
            onceki_donem = self.donem
            if oge.tablo_satiri:
                self._tablo_satiri(oge)
            else:
                self._metin_satiri(oge)
            if self.donem != onceki_donem:
                donem_blogu += 1
            agno_adaylari.extend(_agno_adaylari(oge, donem_blogu, sira))

        if not self.dersler:
            return basarisiz_cikti(HataKodu.ders_bulunamadi)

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
        elif self.belirsiz_kredi or (not sutunlar):
            genel_uyari(UyariKodu.kredi_sutunu_belirsiz,
                        "Sütun başlığı bulunamadı; satırlardaki sayıların hangisinin yerel kredi olduğu belirlenemedi.")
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

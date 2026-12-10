"""
Ders bilgi paketi ayrıştırıcısı (kural tabanlı, LLM kullanılmaz).

Belge, `pdf_okuyucu`nun öğe akışı üzerinden yukarıdan aşağıya ve sayfalar arasında kesintisiz okunur.
Bir PDF'te birden fazla ders bulunabilir.

1. Etiketli alanlar: "Ders Kodu: BLM101", "Dersin Adı | Programlamaya Giriş", "Kredi: 4",
   "T+U+K: 3+2+4", "AKTS: 6". Aynı satırda birden fazla etiket olabilir. Tablo satırlarında hücre
   sınırı (" | ") iki nokta yerine geçer.
2. Ders sınırı: Zaten kodu (veya adı) olan derste yeni bir "Ders Kodu" (veya "Ders Adı") etiketi
   görülünce yeni ders başlar. Belgede hiç ders kodu etiketi yoksa "BLM101 - Programlamaya Giriş"
   biçimindeki başlık satırları ders başlangıcı sayılır.
3. Bölümler: bilinen bir başlık ("Dersin İçeriği", "Haftalık Konular", "Öğrenme Çıktıları" ve
   İngilizce karşılıkları) ile başlar; bir sonraki başlıkta, durdurucu başlıkta ("Kaynaklar",
   "Değerlendirme", "Ön Koşul" ...), etiketli alanda veya yeni derste biter. Sayfa geçişi bölümü bitirmez;
   sayfa numarası satırları ("Sayfa 2/3") atlanır.
4. Haftalık konular: "1. Hafta: ...", "Hafta 1 - ...", "1 | ...", "1) ..." gibi numaralı satırlar ayrı
   konudur; numarasız satır bir önceki konunun devamıdır. Hiç numaralı satır yoksa her satır bir konudur.
   Öğrenme çıktıları için madde işaretleri ("-", "•", "1.", "ÖÇ1") aynı biçimde kullanılır.
5. Ders açıklaması: "Ders Açıklaması / Dersin İçeriği / Course Description" bölümü. Yalnızca
   "Dersin Amacı" bulunursa açıklama ondan alınır ve `aciklama_amactan_alindi` uyarısı eklenir.
6. Katalog biçimi (0.2.0): "BİL101 - Programlamaya Giriş (3–2–4–3)" başlığının sonundaki
   "(T–U–K–AKTS)" parantezi addan ayrılır; K yalnızca K = T + U/2 ile tutarlıysa yerel kredi, son değer
   AKTS sayılır (tutarsızsa sıra farklı olabilir; kredi ve AKTS tahmin edilmez). Parantez başlığın
   altındaki satıra kaymışsa o satırdan okunur; o satırda adın devamı da varsa ("UYGULAMALARI (3–0–3–6)")
   ad birleştirilir. Başlıktan sonraki başlıksız paragraf, durdurucu başlığa ("Kaynaklar" ...) kadar örtük
   açıklamadır; yalnızca açık bir açıklama veya amaç bölümü yoksa kullanılır.
7. Sayfa üst/alt bilgisi: En az 3 sayfalı belgede sayfaların en az %80'inde aynen tekrar eden düz metin
   satırı (bölüm başlığı, etiketli alan veya ders başlığı değilse) hiçbir alana alınmaz. E-imza satırları
   ("Bu belge, güvenli elektronik imza ile imzalanmıştır", "Evrak sorgulaması ...", "Mevcut Elektronik
   İmzalar", "... ) 28.07.2026 12:19" imzacı satırı) sayfa sayısından bağımsız atlanır. Atlanan satır açık
   bölümü bitirmez; sayfa sonuna taşan açıklama sonraki sayfada devam eder.

Bulunamayan alanlar null kalır (listeler boş liste değil null). Her alanın kanıtı sayfa bazında
`alan_kanitlari` içinde tutulur; bir bölüm birden fazla sayfaya yayılırsa her sayfa için ayrı kanıt bulunur.
"""

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from pydantic import ValidationError

from app.agents.parser import ortak
from app.agents.parser.pdf_okuyucu import Oge, PdfIcerigi
from app.agents.parser.sozlesme import (
    AlanKanitlari,
    AyrismaDurumu,
    DersPaketiCiktisi,
    DersPaketiDersi,
    HataKodu,
    Kanit,
    Uyari,
    UyariKodu,
)

logger = logging.getLogger(__name__)

PARSER_SURUMU = "ders-paketi-0.2.0"
BEKLENEN_ALANLAR = 6  # ders_kodu, ders_adi, yerel_kredi, ders_aciklamasi, haftalik_konular, ogrenme_ciktilari
# Ders oluşturulurken doğrulamadan geçmeyen alan için mevcut uyarı kodları (AKTS için kod yoktur).
_ALAN_UYARILARI = {
    "ders_kodu": (UyariKodu.ders_kodu_bulunamadi, "ders kodu"),
    "ders_adi": (UyariKodu.ders_adi_bulunamadi, "ders adı"),
    "yerel_kredi": (UyariKodu.yerel_kredi_bulunamadi, "yerel kredi"),
    "ders_aciklamasi": (UyariKodu.ders_aciklamasi_bulunamadi, "ders açıklaması"),
    "haftalik_konular": (UyariKodu.haftalik_konular_bulunamadi, "haftalık konular"),
    "ogrenme_ciktilari": (UyariKodu.ogrenme_ciktilari_bulunamadi, "öğrenme çıktıları"),
}

_ETIKETLER = {
    "kod": ("dersin kodu", "ders kodu", "course code", "kodu", "code"),
    "ad": ("dersin adi", "ders adi", "course name", "course title", "adi"),
    "tuk": ("teori+uygulama+kredi", "t+u+k", "t + u + k", "t-u-k"),
    "kredi": ("yerel kredi", "ulusal kredi", "kredisi", "kredi", "local credit", "national credit", "credits", "credit"),
    "akts": ("akts kredisi", "ects credit", "akts", "ects"),
}
_ETIKET_DESENI = re.compile(
    r"(?<![a-z0-9+])("
    + "|".join(sorted({re.escape(e) for es in _ETIKETLER.values() for e in es}, key=len, reverse=True))
    + r")\s*[:|]\s*"
)
_ETIKET_ALANI = {e: alan for alan, es in _ETIKETLER.items() for e in es}

_BOLUMLER = {
    "aciklama": ("ders aciklamasi", "dersin aciklamasi", "dersin icerigi", "ders icerigi", "icerik",
                 "course description", "course content", "description", "content"),
    "amac": ("dersin amaci", "ders amaci", "amac", "course objectives", "course objective", "objectives", "aim"),
    "haftalik": ("haftalik konular", "haftalik ders konulari", "haftalik ders plani", "haftalik icerik",
                 "haftalik program", "ders plani", "weekly topics", "weekly schedule", "weekly course plan",
                 "course outline", "konular"),
    "ciktilar": ("dersin ogrenme ciktilari", "ders ogrenme ciktilari", "ogrenme ciktilari", "ogrenme kazanimlari",
                 "course learning outcomes", "learning outcomes", "kazanimlar"),
    "dur": ("kaynaklar", "ders kitabi", "yardimci kaynaklar", "onerilen kaynaklar", "kaynak kitap",
            "degerlendirme sistemi", "degerlendirme", "olcme ve degerlendirme", "on kosul dersleri", "on kosul",
            "onkosul", "on sartlar", "akts is yuku", "is yuku", "program ciktilari", "program ciktilariyla iliskisi",
            "ogretim yontemleri", "ogretim yontem ve teknikleri", "ders koordinatoru", "ogretim elemani",
            "ogretim elemanlari", "dersin dili", "dersin turu", "dersin seviyesi", "dersin verilis sekli",
            "references", "textbook", "assessment", "evaluation", "prerequisites", "workload",
            "teaching methods", "language", "instructor", "course coordinator",
            # Katalog biçiminde dersler arasındaki yarıyıl/grup başlıkları örtük açıklamaya karışmaz.
            "yariyil", "yariyil dersleri", "guz yariyili", "bahar yariyili", "guz donemi", "bahar donemi",
            "secmeli dersler", "zorunlu dersler"),
}
_BOLUM_BASLIGI = {b: bolum for bolum, bs in _BOLUMLER.items() for b in bs}
_BASLIK_NUMARASI = re.compile(r"^\d{1,2}(?:\.\d{1,2})*[.)]?\s+")
_SAYFA_NUMARASI = re.compile(r"^(?:(?:sayfa|page)\s*\d+(?:\s*/\s*\d+)?|\d+\s*/\s*\d+|\d{1,3})$")
_HAFTA_TABLO_BASLIGI = re.compile(r"^(?:hafta|week)(?:\s*\|?\s*(?:konular?|topics?|icerik|konusu|content))*$")
_HAFTA_ISARETI = re.compile(
    r"^(?:(?:hafta|week)\s*(?P<n1>\d{1,2})|(?P<n2>\d{1,2})\s*\.?\s*(?:hafta|week))\s*[.):\-–|]?\s*"
    r"|^(?P<n3>\d{1,2})\s*(?:[.):\-–|]\s*|\s+(?=\S))"
)
_MADDE_ISARETI = re.compile(r"^(?:[-•*▪●◦–]\s*|\d{1,2}\s*[.):\-|]\s*|(?:oc|oc-|lo|lo-|c)\s*\d{1,2}\s*[.):\-|]?\s*)")
_BASLIKLI_DERS = re.compile(rf"^(?P<kod>{ortak.DERS_KODU_DESENI})\s*[-–:|]\s*(?P<ad>.+)$")
# Katalog başlığındaki "(T–U–K–AKTS)" parantezi: "(3–2–4–3)", "(3-0-3-5)", "(3+0+3+5)".
_AYRAC = r"\s*[-–—+]\s*"
_TUKA = (rf"\(\s*(?P<t>\d{{1,2}}){_AYRAC}(?P<u>\d{{1,2}}){_AYRAC}(?P<k>\d{{1,2}}){_AYRAC}"
         r"(?P<akts>\d{1,2}(?:[.,]\d{1,2})?)\s*\)")
_BASLIK_TUKA = re.compile(rf"^(?P<ad>.*?)\s*{_TUKA}$")
_ORTULU_ACIKLAMA = "ortulu_aciklama"
# Sayfa üst/alt bilgisi: tekrar eşikleri ve e-imza satırları (sadeleştirilmiş metin üzerinde).
_TEKRAR_EN_AZ_SAYFA = 3
_TEKRAR_ORANI = 0.8
_EIMZA_SATIRI = re.compile(
    r"^(?:bu belge,? guvenli elektronik imza ile imzalanmistir|evrak sorgulamasi\b|mevcut elektronik imzalar$)"
    r"|turkiye\.gov\.tr/ebd"
    r"|\)\s*\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}$"  # İmzacı satırı: "Unvan Ad (Birim - Görev) 28.07.2026 12:19"
)


@dataclass
class _Bolum:
    alan: str
    satirlar: List[Tuple[int, str]] = field(default_factory=list)  # (sayfa, metin)


@dataclass
class _Ders:
    degerler: Dict[str, object] = field(default_factory=dict)
    kanitlar: Dict[str, List[Kanit]] = field(default_factory=dict)
    bolumler: Dict[str, List[Tuple[int, str]]] = field(default_factory=dict)
    sorunlar: List[Tuple[UyariKodu, str, str, int]] = field(default_factory=list)  # (kod, alan, mesaj, sayfa)
    tuka_bekleniyor: bool = False  # Parantezsiz katalog başlığının hemen altındaki satır "(T–U–K–AKTS)" olabilir

    def bos(self) -> bool:
        return not (self.degerler.get("ders_kodu") or self.degerler.get("ders_adi"))

    def kanit_ekle(self, alan: str, oge: Oge, metin: Optional[str] = None):
        # siki=False: bu belgede "Adı:" ders adı etiketidir, kişisel etiket değildir.
        k = ortak.kanit(oge.sayfa, metin or oge.metin, siki=False)
        if k:
            self.kanitlar.setdefault(alan, []).append(k)


def _baslik_coz(metin: str) -> Optional[Tuple[str, str]]:
    """Satır bir bölüm başlığıysa (bölüm, aynı satırdaki içerik) döner."""
    if len(metin) > 120:
        return None
    sade = _BASLIK_NUMARASI.sub("", ortak.sadelestir(metin))
    fark = len(ortak.sadelestir(metin)) - len(sade)
    temiz = sade.strip(" :|")
    if temiz in _BOLUM_BASLIGI:
        return _BOLUM_BASLIGI[temiz], ""
    for baslik in sorted(_BOLUM_BASLIGI, key=len, reverse=True):
        eslesme = re.match(rf"^{re.escape(baslik)}\s*[:|]\s*(?=\S)", sade)
        if eslesme:
            return _BOLUM_BASLIGI[baslik], ortak.normallestir(metin[fark + eslesme.end():])
    return None


def _etiketleri_coz(metin: str) -> List[Tuple[str, str]]:
    """Satırdaki 'Etiket: değer' çiftlerini (alan, değer) olarak döner."""
    sade = ortak.sadelestir(metin)
    eslesmeler = list(_ETIKET_DESENI.finditer(sade))
    if not eslesmeler or eslesmeler[0].start() != 0:
        return []
    sonuc = []
    for i, e in enumerate(eslesmeler):
        bitis = eslesmeler[i + 1].start() if i + 1 < len(eslesmeler) else len(metin)
        deger = metin[e.end():bitis].strip(" |:")
        sonuc.append((_ETIKET_ALANI[e.group(1)], ortak.normallestir(deger)))
    return sonuc


def _maddelere_bol(satirlar: List[Tuple[int, str]], isaret: re.Pattern) -> List[Tuple[int, str]]:
    """Satırları maddelere böler. Döner: (sayfa, madde) listesi."""
    isaretli_var = any(isaret.match(ortak.sadelestir(m)) for _, m in satirlar)
    maddeler: List[List] = []
    for sayfa, metin in satirlar:
        eslesme = isaret.match(ortak.sadelestir(metin))
        if not isaretli_var:
            maddeler.append([sayfa, metin])
        elif eslesme:
            icerik = metin[eslesme.end():].strip(" |:-–")
            maddeler.append([sayfa, icerik])
        elif maddeler:
            maddeler[-1][1] = f"{maddeler[-1][1]} {metin}".strip()
    return [(s, ortak.normallestir(m.replace(" | ", " "))) for s, m in maddeler if m and m.strip()]


def _sayfa_kanitlari(satirlar: List[Tuple[int, str]]) -> Optional[List[Kanit]]:
    """Bölüm satırlarından sayfa başına bir kanıt üretir."""
    sayfalar: Dict[int, List[str]] = {}
    for sayfa, metin in satirlar:
        sayfalar.setdefault(sayfa, []).append(metin)
    kanitlar = [ortak.kanit(s, " ".join(m), siki=False) for s, m in sorted(sayfalar.items())]
    kanitlar = [k for k in kanitlar if k]
    return kanitlar or None


def _korunan_satir(metin: str) -> bool:
    """Tekrar etse de üst/alt bilgi sayılmayan satır: bölüm başlığı, etiketli alan veya ders başlığı."""
    return bool(_baslik_coz(metin) or _etiketleri_coz(metin) or _BASLIKLI_DERS.match(metin)
                or _BASLIK_TUKA.match(metin))


def _tekrarlayan_satirlar(icerik: PdfIcerigi) -> Set[str]:
    """Sayfaların çoğunda aynen tekrar eden düz metin satırları (sadeleştirilmiş): sayfa üst/alt bilgisi."""
    sayfa_sayisi = len(icerik.sayfalar)
    if sayfa_sayisi < _TEKRAR_EN_AZ_SAYFA:
        return set()
    sayac: Counter = Counter()
    ornek: Dict[str, str] = {}
    for sayfa in icerik.sayfalar:
        sayfadakiler = {}
        for oge in sayfa.ogeler:
            if not oge.tablo_satiri:
                sayfadakiler.setdefault(ortak.sadelestir(oge.metin), oge.metin)
        sayac.update(sayfadakiler.keys())  # Sayfa başına bir kez sayılır
        for sade, metin in sayfadakiler.items():
            ornek.setdefault(sade, metin)
    esik = max(_TEKRAR_EN_AZ_SAYFA, math.ceil(sayfa_sayisi * _TEKRAR_ORANI))
    return {sade for sade, adet in sayac.items() if adet >= esik and not _korunan_satir(ornek[sade])}


class _Ayristirici:
    def __init__(self, icerik: PdfIcerigi):
        self.icerik = icerik
        self.dersler: List[_Ders] = []
        self.ders = _Ders()
        self.bolum: Optional[_Bolum] = None
        self.ust_alt_bilgi: Set[str] = set()

    def _bolumu_kapat(self):
        if self.bolum and self.bolum.satirlar:
            self.ders.bolumler.setdefault(self.bolum.alan, []).extend(self.bolum.satirlar)
        self.bolum = None

    def _yeni_ders(self):
        self._bolumu_kapat()
        if not self.ders.bos():
            self.dersler.append(self.ders)
        self.ders = _Ders()

    def _etiket_isle(self, oge: Oge, alan: str, deger: str):
        d = self.ders
        if alan == "kod":
            kod = ortak.ders_kodu_normallestir(deger)
            if not kod:
                bulunan = re.search(ortak.DERS_KODU_DESENI, deger.upper())
                kod = ortak.ders_kodu_normallestir(bulunan.group(0)) if bulunan else None
            if kod:
                if d.degerler.get("ders_kodu"):
                    self._yeni_ders()
                    d = self.ders
                d.degerler["ders_kodu"] = kod
                d.kanit_ekle("ders_kodu", oge)
        elif alan == "ad" and deger:
            if d.degerler.get("ders_adi") and not self.kod_etiketi_var:
                self._yeni_ders()
                d = self.ders
            d.degerler.setdefault("ders_adi", deger)
            d.kanit_ekle("ders_adi", oge)
        elif alan in ("kredi", "tuk") and "yerel_kredi" not in d.degerler:
            sayilar = re.findall(r"\d{1,2}(?:[.,]\d{1,2})?", deger)
            if not sayilar:
                return
            ham = sayilar[-1] if alan == "tuk" else sayilar[0]
            kredi, sorun = ortak.kredi_oku(ham)
            d.degerler["yerel_kredi"] = kredi
            d.kanit_ekle("yerel_kredi", oge)
            if sorun == "ondalikli":
                d.sorunlar.append((UyariKodu.ondalikli_kredi, "yerel_kredi",
                                   "Yerel kredi ondalıklı; ondalıklı yerel kredi kabul edilmez.", oge.sayfa))
        elif alan == "akts" and "akts" not in d.degerler:
            sayilar = re.findall(r"\d{1,2}(?:[.,]\d{1,2})?", deger)
            if sayilar:
                d.degerler["akts"] = ortak.akts_oku(sayilar[0])
                d.kanit_ekle("akts", oge)

    def _tuka_isle(self, oge: Oge, eslesme: re.Match):
        """Katalog başlığındaki (T–U–K–AKTS) değerlerini işler.

        K yalnızca K = T + U/2 ile tutarlıysa (tek U'da yarım değer yuvarlanmış olabilir) yerel kredi sayılır.
        Tutarsızsa değerlerin sırası farklı olabilir: kredi ve AKTS tahmin edilmez, eksik kredi uyarısı kalır.
        """
        d = self.ders
        t, u, k = (int(eslesme.group(g)) for g in ("t", "u", "k"))
        if abs(k - (t + u / 2)) > 0.5:
            return
        kredi, _ = ortak.kredi_oku(str(k))
        if kredi is not None and "yerel_kredi" not in d.degerler:
            d.degerler["yerel_kredi"] = kredi
            d.kanit_ekle("yerel_kredi", oge)
        akts = ortak.akts_oku(eslesme.group("akts"))
        if akts is not None and "akts" not in d.degerler:
            d.degerler["akts"] = akts
            d.kanit_ekle("akts", oge)

    def _oge_isle(self, oge: Oge):
        metin = oge.metin
        sade = ortak.sadelestir(metin)
        # Sayfa numarası, sayfa üst/alt bilgisi ve e-imza satırı atlanır; açık bölüm kapanmaz.
        # Kişisel veri içeren satır (etiketle başlayan, güçlü etiket veya kişisel değer içeren) hiçbir alana alınmaz.
        if (_SAYFA_NUMARASI.match(sade) or sade in self.ust_alt_bilgi or _EIMZA_SATIRI.search(sade)
                or ortak.kisisel_veri_iceriyor(metin, ad_etiketi=False)):
            return

        # Alt satıra kaymış parantez yalnızca parantezsiz katalog başlığının hemen ardından kabul edilir;
        # parantezden önce adın devamı varsa ("UYGULAMALARI (3–0–3–6)") ada eklenir.
        tuka_bekleniyor, self.ders.tuka_bekleniyor = self.ders.tuka_bekleniyor, False
        if tuka_bekleniyor:
            devam = _BASLIK_TUKA.match(metin)
            # "BLM102 - VERİ YAPILARI (3–0–3–4)" adın devamı değil, yeni dersin başlığıdır.
            if devam and len(metin) <= 120 and not _BASLIKLI_DERS.match(metin):
                ek = devam.group("ad").strip(" -–")
                if ek:
                    self.ders.degerler["ders_adi"] = ortak.normallestir(f"{self.ders.degerler['ders_adi']} {ek}")
                    self.ders.kanit_ekle("ders_adi", oge)
                self._tuka_isle(oge, devam)
                return

        etiketler = _etiketleri_coz(metin)
        if etiketler:
            self._bolumu_kapat()
            for alan, deger in etiketler:
                self._etiket_isle(oge, alan, deger)
            return

        if not self.kod_etiketi_var:
            baslikli = _BASLIKLI_DERS.match(metin)
            # "MADDE 1234: Bu yönetmelik ...", "ŞUBAT 2024 - tarihinde ..." ders başlığı değildir (ortak.ders_disi_metin).
            if baslikli and len(metin) <= 120 and not ortak.ders_disi_metin(baslikli.group("kod"), baslikli.group("ad")):
                self._yeni_ders()
                ad = baslikli.group("ad")
                tuka = _BASLIK_TUKA.match(ad)
                if tuka and tuka.group("ad").strip(" -–"):
                    ad = tuka.group("ad")  # "(3–2–4–3)" ders adının parçası değildir
                self.ders.degerler["ders_kodu"] = ortak.ders_kodu_normallestir(baslikli.group("kod"))
                self.ders.degerler["ders_adi"] = ortak.normallestir(ad)
                self.ders.kanit_ekle("ders_kodu", oge)
                self.ders.kanit_ekle("ders_adi", oge)
                if tuka:
                    self._tuka_isle(oge, tuka)
                else:
                    self.ders.tuka_bekleniyor = True
                # Katalog biçimi: başlığın altındaki başlıksız paragraf örtük açıklamadır (yalnızca yedek).
                self.bolum = _Bolum(alan=_ORTULU_ACIKLAMA)
                return

        baslik = _baslik_coz(metin)
        if baslik:
            self._bolumu_kapat()
            alan, satir_ici = baslik
            if alan != "dur":
                self.bolum = _Bolum(alan=alan)
                if satir_ici:
                    self.bolum.satirlar.append((oge.sayfa, satir_ici))
            return

        if self.bolum is not None and not _HAFTA_TABLO_BASLIGI.match(sade):
            self.bolum.satirlar.append((oge.sayfa, metin))

    def _ders_ciktisi(self, d: _Ders) -> Tuple[Optional[DersPaketiDersi], List[Uyari]]:
        uyarilar: List[Uyari] = []
        kod = d.degerler.get("ders_kodu")
        # Uyarı mesajlarına ders adı veya ham metin yazılmaz; yalnızca doğrulanmış ders kodu.
        etiket = kod or "Kodu okunamayan ders"

        def uyar(kod_, alan, mesaj, sayfa=None):
            uyarilar.append(Uyari(kod=kod_, mesaj=mesaj, ders_kodu=kod, alan=alan, sayfa=sayfa))

        kanitlar = dict(d.kanitlar)
        aciklama = None
        if d.bolumler.get("aciklama"):
            aciklama = ortak.normallestir(" ".join(m.replace(" | ", " ") for _, m in d.bolumler["aciklama"]))
            kanitlar["ders_aciklamasi"] = _sayfa_kanitlari(d.bolumler["aciklama"])
        elif d.bolumler.get("amac"):
            aciklama = ortak.normallestir(" ".join(m.replace(" | ", " ") for _, m in d.bolumler["amac"]))
            kanitlar["ders_aciklamasi"] = _sayfa_kanitlari(d.bolumler["amac"])
            uyar(UyariKodu.aciklama_amactan_alindi, "ders_aciklamasi",
                 f"{etiket}: 'Ders açıklaması/içeriği' bölümü yok; açıklama 'Dersin Amacı' bölümünden alındı.")
        elif d.bolumler.get(_ORTULU_ACIKLAMA):
            satirlar = d.bolumler[_ORTULU_ACIKLAMA]
            aciklama = ortak.normallestir(" ".join(m.replace(" | ", " ") for _, m in satirlar))
            kanitlar["ders_aciklamasi"] = _sayfa_kanitlari(satirlar)

        haftalik = _maddelere_bol(d.bolumler.get("haftalik", []), _HAFTA_ISARETI) or None
        if haftalik:
            kanitlar["haftalik_konular"] = _sayfa_kanitlari(d.bolumler["haftalik"])
        ciktilar = _maddelere_bol(d.bolumler.get("ciktilar", []), _MADDE_ISARETI) or None
        if ciktilar:
            kanitlar["ogrenme_ciktilari"] = _sayfa_kanitlari(d.bolumler["ciktilar"])

        for sorun_kodu, alan, mesaj, sayfa in d.sorunlar:
            uyar(sorun_kodu, alan, f"{etiket}: {mesaj}", sayfa)
        eksikler = [
            ("ders_kodu", kod, UyariKodu.ders_kodu_bulunamadi, "ders kodu"),
            ("ders_adi", d.degerler.get("ders_adi"), UyariKodu.ders_adi_bulunamadi, "ders adı"),
            ("ders_aciklamasi", aciklama, UyariKodu.ders_aciklamasi_bulunamadi, "ders açıklaması"),
            ("haftalik_konular", haftalik, UyariKodu.haftalik_konular_bulunamadi, "haftalık konular"),
            ("ogrenme_ciktilari", ciktilar, UyariKodu.ogrenme_ciktilari_bulunamadi, "öğrenme çıktıları"),
        ]
        if not any(s[0] == UyariKodu.ondalikli_kredi for s in d.sorunlar):
            eksikler.insert(2, ("yerel_kredi", d.degerler.get("yerel_kredi"), UyariKodu.yerel_kredi_bulunamadi, "yerel kredi"))
        for alan, deger, kod_, ad in eksikler:
            if deger is None:
                uyar(kod_, alan, f"{etiket}: {ad} bulunamadı.")

        degerler = {
            "ders_kodu": kod,
            "ders_adi": d.degerler.get("ders_adi"),
            "yerel_kredi": d.degerler.get("yerel_kredi"),
            "ders_aciklamasi": aciklama,
            "haftalik_konular": [m for _, m in haftalik] if haftalik else None,
            "ogrenme_ciktilari": [m for _, m in ciktilar] if ciktilar else None,
        }
        alan_kanitlari = AlanKanitlari(**{k: v for k, v in kanitlar.items() if v})

        def olustur():
            bulunan = sum(v is not None for v in degerler.values())
            return DersPaketiDersi(
                **degerler,
                akts=akts,
                alan_kanitlari=alan_kanitlari,
                guven_skoru=ortak.guven_skoru(ortak.YONTEM_ETIKET, bulunan, BEKLENEN_ALANLAR),
            )

        # Bir alan sözleşme doğrulamasından geçmezse (ör. 300 karakteri aşan ders adı) yalnızca o alan null yapılır
        # ve uyarılır; hata diğer derslere yayılmaz. Yalnızca alan düzeyindeki pydantic `ValidationError` ele alınır;
        # model düzeyindeki hata veya başka bir istisna yakalanmaz (`ayristir` onu `beklenmeyen_hata` olarak loglar).
        akts = d.degerler.get("akts")
        try:
            return olustur(), uyarilar
        except ValidationError as hata:
            gecersiz = {ayrinti["loc"][0] for ayrinti in hata.errors() if ayrinti["loc"]}
            if not gecersiz or not gecersiz <= (set(degerler) | {"akts"}):
                raise
        for alan in sorted(gecersiz):
            if alan == "akts":
                akts = None  # AKTS için uyarı kodu yok (v1.2)
            else:
                degerler[alan] = None
                kod_, ad = _ALAN_UYARILARI[alan]
                uyar(kod_, alan, f"{etiket}: {ad} bulunamadı.")
            # Değer mesaja ve loga yazılmaz; yalnızca alan adı.
            logger.warning("Ders paketi dersinin '%s' alanı sözleşme doğrulamasından geçmedi; alan boş bırakıldı.", alan)
        if not degerler["ders_kodu"] and not degerler["ders_adi"]:
            return None, uyarilar  # Kod ve ad olmadan ders sözleşmede yer alamaz; sorun uyarılarla bildirildi
        return olustur(), uyarilar

    def calistir(self) -> DersPaketiCiktisi:
        ogeler = self.icerik.ogeler()
        self.kod_etiketi_var = any(
            alan == "kod" for oge in ogeler for alan, _ in _etiketleri_coz(oge.metin)
        )
        kurum, kurum_kaniti, bolum, bolum_kaniti = ortak.kurum_ve_bolum_bul(ortak.baslik_satirlari(ogeler))
        self.ust_alt_bilgi = _tekrarlayan_satirlar(self.icerik)
        for oge in ogeler:
            self._oge_isle(oge)
        self._yeni_ders()

        if not self.dersler:
            return basarisiz_cikti(HataKodu.ders_bulunamadi)

        dersler, uyarilar = [], []
        if kurum is None:
            uyarilar.append(Uyari(kod=UyariKodu.kurum_bulunamadi, mesaj="Kurum (üniversite) adı bulunamadı."))
        if bolum is None:
            uyarilar.append(Uyari(kod=UyariKodu.bolum_bulunamadi, mesaj="Bölüm adı bulunamadı."))
        for sayfa in self.icerik.sayfalar:
            if sayfa.metinsiz_goruntu:
                uyarilar.append(Uyari(kod=UyariKodu.goruntu_tabanli_sayfa, sayfa=sayfa.numara,
                                      mesaj=f"{sayfa.numara}. sayfa görüntü tabanlı; bu sayfa okunamadı."))
        for d in self.dersler:
            ders, ders_uyarilari = self._ders_ciktisi(d)
            if ders is not None:
                dersler.append(ders)
            uyarilar.extend(ders_uyarilari)
        if not dersler:
            return basarisiz_cikti(HataKodu.ders_bulunamadi)

        return DersPaketiCiktisi(
            parser_surumu=PARSER_SURUMU,
            ayrisma_durumu=AyrismaDurumu.kismi if uyarilar else AyrismaDurumu.tamamlandi,
            uyarilar=uyarilar,
            kurum=kurum,
            kurum_kaniti=kurum_kaniti,
            bolum=bolum,
            bolum_kaniti=bolum_kaniti,
            dersler=dersler,
        )


def basarisiz_cikti(hata_kodu: HataKodu) -> DersPaketiCiktisi:
    return DersPaketiCiktisi(parser_surumu=PARSER_SURUMU, ayrisma_durumu=AyrismaDurumu.basarisiz, hata_kodu=hata_kodu)


def ders_paketi_ayristir(icerik: PdfIcerigi) -> DersPaketiCiktisi:
    """Okunmuş PDF içeriğinden ders bilgi paketi çıktısı üretir."""
    return _Ayristirici(icerik).calistir()

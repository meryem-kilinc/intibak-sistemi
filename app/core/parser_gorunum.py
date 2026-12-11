"""
Parser analizinin düzeltilmiş görünümü: ham çıktı + öğretim elemanı düzeltmeleri (sözleşme §2.2, §3.1).

Ham çıktı (`parser_raw_outputs.cikti`) hiç değişmez. Görünüm, ham çıktıya düzeltme kayıtlarını
(`parser_corrections`) `(surum_no, id)` sırasıyla uygulayarak HER SEFERİNDE yeniden hesaplanır; veritabanına
yazılmaz. "Bir alanın güncel değeri" bu modülde tek yerde tanımlıdır. API, düzeltme servisi (`eski_deger`, sınır
denetimi) ve Matching girdisi aynı fonksiyonu kullanır; böylece aynı soruya farklı cevap veren iki kod oluşmaz.

Numaralandırma (değişmez kurallar):
    - Ham ders: `ders_kaynagi="ham"`, `ders_sirasi` = ham çıktının `dersler` listesindeki 0'dan başlayan sıra.
    - Eklenen ders: `ders_kaynagi="eklenen"`, `ders_sirasi` = o analizdeki `ders_ekleme` kayıtlarının
      `(surum_no, id)` sırasına göre 0'dan başlayan sıra. Bütün kaydetmeleri kapsar.
    - "Ders değil" işareti dersi silmez; hiçbir sıra yeniden numaralanmaz.
    - `uyari_sirasi` yalnızca ham çıktının `uyarilar` listesini gösterir (eklenen dersin uyarısı yoktur).

Kurallar:
    - Görünümdeki alanlar belge türüne göredir (`BELGE_ALANLARI`); türe ait olmayan alan düzeltilemez veya
      eklenemez. `akts` ve `guven_skoru` düzeltilemez; ham dersten olduğu gibi gösterilir.
    - Geçersiz başvuru (olmayan ders/uyarı, türe ait olmayan alan, zaten kapalı uyarıyı kapatma, zaten "ders değil"
      olan dersi yeniden işaretleme, işaretli olmayan dersin işaretini geri alma) `GorunumHatasi` fırlatır. Düzeltme servisi bunu kayıttan önce yakalar.
    - Değerin biçim denetimi (kredi 0–30 tam sayı, uzunluklar) bu modülün işi değildir; servistedir.

Bu modül veritabanına yazmaz ve `commit` yapmaz.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.models import DersKaynagiEnum, DuzeltmeTuruEnum, ParserAnaliz, ParserDuzeltme

PARSER = "parser"
OGRETIM_ELEMANI = "ogretim_elemani"

TRANSKRIPT = "transkript"
DERS_BILGI_PAKETI = "ders_bilgi_paketi"

# Belge türüne göre görünümde yer alan (ve düzeltilebilen) ders alanları. JSON adları kullanılır (`not`).
BELGE_ALANLARI: Dict[str, Sequence[str]] = {
    TRANSKRIPT: ("ders_kodu", "ders_adi", "yerel_kredi", "not", "donem"),
    DERS_BILGI_PAKETI: ("ders_kodu", "ders_adi", "yerel_kredi", "ders_aciklamasi", "haftalik_konular",
                        "ogrenme_ciktilari"),
}


class GorunumHatasi(Exception):
    """Düzeltme kaydı ham çıktıyla veya önceki düzeltmelerle uyuşmuyor."""

    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj


def _deger(x: Any) -> Any:
    return x.value if isinstance(x, Enum) else x


@dataclass
class GorunumDersi:
    ders_kaynagi: str                      # "ham" | "eklenen"
    ders_sirasi: int
    degerler: Dict[str, Any]               # alan -> güncel değer (belge türünün alanları)
    alan_kaynaklari: Dict[str, str]        # alan -> "parser" | "ogretim_elemani"
    duzeltme_idleri: Dict[str, int] = field(default_factory=dict)  # alan -> değeri belirleyen düzeltmenin id'si
    ders_degil: bool = False
    ders_degil_duzeltme_id: Optional[int] = None
    ham: Optional[dict] = None             # ham ders sözlüğü (kanıt, akts, guven_skoru); eklenen derste None
    ekleme_duzeltme_id: Optional[int] = None

    @property
    def kod_veya_ad_var(self) -> bool:
        """Sözleşme K3: Matching'e girebilmek için ders kodu veya adından biri dolu olmalı."""
        return bool(self.degerler.get("ders_kodu") or self.degerler.get("ders_adi"))

    def sozluk(self) -> dict:
        return {
            "ders_kaynagi": self.ders_kaynagi, "ders_sirasi": self.ders_sirasi, "degerler": dict(self.degerler),
            "alan_kaynaklari": dict(self.alan_kaynaklari), "duzeltme_idleri": dict(self.duzeltme_idleri),
            "ders_degil": self.ders_degil, "ders_degil_duzeltme_id": self.ders_degil_duzeltme_id,
            "ekleme_duzeltme_id": self.ekleme_duzeltme_id,
            "akts": (self.ham or {}).get("akts"), "guven_skoru": (self.ham or {}).get("guven_skoru"),
        }


@dataclass
class GorunumUyarisi:
    uyari_sirasi: int
    uyari: dict                            # ham uyarı sözlüğü (kod, mesaj, ders_kodu, alan, sayfa)
    acik: bool = True
    son_duzeltme_id: Optional[int] = None

    def sozluk(self) -> dict:
        return {"uyari_sirasi": self.uyari_sirasi, **self.uyari, "acik": self.acik,
                "son_duzeltme_id": self.son_duzeltme_id}


@dataclass
class ParserGorunumu:
    belge_turu: str
    duzeltme_surumu: int                   # uygulanan en büyük düzeltme sürümü (hiç düzeltme yoksa 0)
    ham_dersler: List[GorunumDersi]
    eklenen_dersler: List[GorunumDersi]
    uyarilar: List[GorunumUyarisi]

    @property
    def alanlar(self) -> Sequence[str]:
        return BELGE_ALANLARI[self.belge_turu]

    @property
    def dersler(self) -> List[GorunumDersi]:
        """Önce ham dersler (sırasıyla), sonra eklenen dersler; "ders değil" olanlar dahil."""
        return self.ham_dersler + self.eklenen_dersler

    @property
    def etkin_dersler(self) -> List[GorunumDersi]:
        """"Ders değil" olarak işaretlenmemiş dersler."""
        return [d for d in self.dersler if not d.ders_degil]

    @property
    def acik_uyarilar(self) -> List[GorunumUyarisi]:
        return [u for u in self.uyarilar if u.acik]

    def ders(self, ders_kaynagi: Any, ders_sirasi: Any) -> GorunumDersi:
        kaynak = _deger(ders_kaynagi)
        if kaynak == DersKaynagiEnum.ham.value:
            liste = self.ham_dersler
        elif kaynak == DersKaynagiEnum.eklenen.value:
            liste = self.eklenen_dersler
        else:
            raise GorunumHatasi("ders_kaynagi_gecersiz", f"Geçersiz ders kaynağı: {kaynak!r}.")
        if isinstance(ders_sirasi, bool) or not isinstance(ders_sirasi, int) or not 0 <= ders_sirasi < len(liste):
            raise GorunumHatasi(
                "ders_bulunamadi",
                f"{kaynak} derslerinde {ders_sirasi!r} sırasında ders yok ({len(liste)} ders var).",
            )
        return liste[ders_sirasi]

    def uyari(self, uyari_sirasi: Any) -> GorunumUyarisi:
        if (isinstance(uyari_sirasi, bool) or not isinstance(uyari_sirasi, int)
                or not 0 <= uyari_sirasi < len(self.uyarilar)):
            raise GorunumHatasi(
                "uyari_bulunamadi",
                f"{uyari_sirasi!r} sırasında uyarı yok ({len(self.uyarilar)} uyarı var).",
            )
        return self.uyarilar[uyari_sirasi]

    def guncel_deger(self, ders_kaynagi: Any, ders_sirasi: int, alan: str) -> Any:
        """Ham değer veya o alan için en son düzeltmenin yeni değeri (düzeltme servisinin `eski_deger`'i)."""
        self._alan_denetle(alan)
        return self.ders(ders_kaynagi, ders_sirasi).degerler.get(alan)

    def _alan_denetle(self, alan: Any) -> None:
        if alan not in self.alanlar:
            raise GorunumHatasi(
                "alan_gecersiz",
                f"'{alan}' alanı {self.belge_turu} derslerinde düzeltilemez. Geçerli alanlar: {', '.join(self.alanlar)}.",
            )

    # ── Düzeltme uygulama ──────────────────────────────────────────────────────

    def uygula(self, kayit: Any) -> None:
        """Tek bir düzeltme kaydını görünüme uygular. `kayit`: `ParserDuzeltme` veya aynı alanlara sahip nesne
        (`tur`, `ders_kaynagi`, `ders_sirasi`, `uyari_sirasi`, `alan`, `yeni_deger`, isteğe bağlı `id`, `surum_no`).

        Servis, aynı kaydetmedeki düzeltmeleri kayıttan önce sırayla buraya vererek denetleyebilir; böylece
        aynı kaydetmede eklenen derse sonraki bir düzeltme başvurabilir."""
        tur = _deger(kayit.tur)
        kayit_id = getattr(kayit, "id", None)
        if tur == DuzeltmeTuruEnum.alan_duzeltme.value:
            self._alan_denetle(kayit.alan)
            ders = self.ders(kayit.ders_kaynagi, kayit.ders_sirasi)
            ders.degerler[kayit.alan] = kayit.yeni_deger
            ders.alan_kaynaklari[kayit.alan] = OGRETIM_ELEMANI
            if kayit_id is not None:
                ders.duzeltme_idleri[kayit.alan] = kayit_id
        elif tur == DuzeltmeTuruEnum.ders_ekleme.value:
            if _deger(kayit.ders_kaynagi) != DersKaynagiEnum.eklenen.value:
                raise GorunumHatasi("ders_kaynagi_gecersiz", "ders_ekleme için ders_kaynagi 'eklenen' olmalıdır.")
            yeni = kayit.yeni_deger
            if not isinstance(yeni, dict):
                raise GorunumHatasi("ders_ekleme_gecersiz", "Eklenen dersin yeni_deger'i alan sözlüğü olmalıdır.")
            fazla = sorted(set(yeni) - set(self.alanlar))
            if fazla:
                raise GorunumHatasi(
                    "alan_gecersiz",
                    f"{self.belge_turu} dersinde olmayan alan: {', '.join(map(str, fazla))}.",
                )
            self.eklenen_dersler.append(GorunumDersi(
                ders_kaynagi=DersKaynagiEnum.eklenen.value,
                ders_sirasi=len(self.eklenen_dersler),
                degerler={a: yeni.get(a) for a in self.alanlar},
                alan_kaynaklari={a: OGRETIM_ELEMANI for a in self.alanlar},
                ekleme_duzeltme_id=kayit_id,
            ))
        elif tur == DuzeltmeTuruEnum.ders_degil.value:
            ders = self.ders(kayit.ders_kaynagi, kayit.ders_sirasi)
            if ders.ders_degil:
                raise GorunumHatasi("zaten_ders_degil", "Bu ders zaten 'ders değil' olarak işaretlenmiş.")
            ders.ders_degil = True
            ders.ders_degil_duzeltme_id = kayit_id
        elif tur == DuzeltmeTuruEnum.ders_degil_geri_al.value:
            ders = self.ders(kayit.ders_kaynagi, kayit.ders_sirasi)
            if not ders.ders_degil:
                raise GorunumHatasi(
                    "ders_degil_isaretlemesi_yok",
                    "Bu ders 'ders değil' olarak işaretli değil; yalnızca işaretli ders geri alınabilir.",
                )
            ders.ders_degil = False
            ders.ders_degil_duzeltme_id = None
        elif tur in (DuzeltmeTuruEnum.uyari_kapatma.value, DuzeltmeTuruEnum.uyari_acma.value):
            uyari = self.uyari(kayit.uyari_sirasi)
            kapat = tur == DuzeltmeTuruEnum.uyari_kapatma.value
            if kapat and not uyari.acik:
                raise GorunumHatasi("uyari_zaten_kapali",
                                    f"{kayit.uyari_sirasi}. uyarı zaten kapalı; yalnızca açık uyarı kapatılabilir.")
            if not kapat and uyari.acik:
                raise GorunumHatasi("uyari_zaten_acik",
                                    f"{kayit.uyari_sirasi}. uyarı zaten açık; yalnızca kapalı uyarı açılabilir.")
            uyari.acik = not kapat
            uyari.son_duzeltme_id = kayit_id
        else:
            raise GorunumHatasi("tur_gecersiz", f"Bilinmeyen düzeltme türü: {tur!r}.")
        surum = getattr(kayit, "surum_no", None)
        if isinstance(surum, int) and surum > self.duzeltme_surumu:
            self.duzeltme_surumu = surum

    def sozluk(self) -> dict:
        return {
            "belge_turu": self.belge_turu, "duzeltme_surumu": self.duzeltme_surumu,
            "dersler": [d.sozluk() for d in self.dersler],
            "uyarilar": [u.sozluk() for u in self.uyarilar],
        }


def _sira_anahtari(kayit: Any):
    # Kimliği olmayan (henüz kaydedilmemiş) kayıtlar verildikleri sırayı korur.
    return (getattr(kayit, "surum_no", 0) or 0, getattr(kayit, "id", None) is None, getattr(kayit, "id", 0) or 0)


def gorunum_olustur(cikti: dict, duzeltmeler: Iterable[Any] = (), *, surum: Optional[int] = None) -> ParserGorunumu:
    """Ham çıktıdan ve düzeltme kayıtlarından görünümü hesaplar.

    `surum` verilirse yalnızca `surum_no <= surum` olan düzeltmeler uygulanır (ör. onaylanan sürümü göstermek
    için). Düzeltmeler `(surum_no, id)` sırasıyla uygulanır; verilen sıra önemli değildir."""
    if not isinstance(cikti, dict):
        raise GorunumHatasi("ham_cikti_gecersiz", "Ham çıktı sözlük olmalıdır.")
    belge_turu = cikti.get("belge_turu")
    if belge_turu not in BELGE_ALANLARI:
        raise GorunumHatasi("belge_turu_gecersiz", f"Bilinmeyen belge türü: {belge_turu!r}.")
    alanlar = BELGE_ALANLARI[belge_turu]
    ham_dersler = []
    for sira, ham in enumerate(cikti.get("dersler") or []):
        if not isinstance(ham, dict):
            raise GorunumHatasi("ham_cikti_gecersiz", f"Ham çıktıdaki {sira}. ders sözlük değil.")
        ham_dersler.append(GorunumDersi(
            ders_kaynagi=DersKaynagiEnum.ham.value, ders_sirasi=sira,
            degerler={a: ham.get(a) for a in alanlar}, alan_kaynaklari={a: PARSER for a in alanlar}, ham=ham,
        ))
    uyarilar = [GorunumUyarisi(uyari_sirasi=i, uyari=dict(u)) for i, u in enumerate(cikti.get("uyarilar") or [])]
    gorunum = ParserGorunumu(belge_turu=belge_turu, duzeltme_surumu=0, ham_dersler=ham_dersler,
                             eklenen_dersler=[], uyarilar=uyarilar)
    for kayit in sorted(duzeltmeler, key=_sira_anahtari):
        if surum is not None and (getattr(kayit, "surum_no", 0) or 0) > surum:
            continue
        gorunum.uygula(kayit)
    if surum is not None:
        gorunum.duzeltme_surumu = surum
    return gorunum


def analiz_gorunumu(db: Session, analiz_id: int, *, surum: Optional[int] = None) -> ParserGorunumu:
    """Veritabanındaki analizin görünümü. `surum` verilmezse analizin güncel düzeltme sürümü kullanılır.

    Ham çıktısı olmayan analiz (bekliyor, işleniyor, çıktı üretemeden başarısız) için `GorunumHatasi`."""
    analiz = db.get(ParserAnaliz, analiz_id)
    if analiz is None:
        raise GorunumHatasi("analiz_bulunamadi", f"{analiz_id} numaralı analiz bulunamadı.")
    if analiz.ham_cikti is None:
        raise GorunumHatasi("ham_cikti_yok", f"{analiz_id} numaralı analizin ham çıktısı yok.")
    guncel = analiz.duzeltme_surumu
    if surum is None:
        surum = guncel
    elif isinstance(surum, bool) or not isinstance(surum, int) or not 0 <= surum <= guncel:
        raise GorunumHatasi("surum_gecersiz", f"Düzeltme sürümü 0 ile {guncel} arasında olmalıdır.")
    kayitlar = (
        db.query(ParserDuzeltme)
        .filter(ParserDuzeltme.analysis_id == analiz_id, ParserDuzeltme.surum_no <= surum)
        .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id)
        .all()
    )
    return gorunum_olustur(analiz.ham_cikti.cikti, kayitlar, surum=surum)

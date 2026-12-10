"""
Düzeltilmiş analiz görünümü (Parser Model Taslağı v3 §3.4).

Ham çıktı DEĞİŞMEZ; hocanın düzeltmeleri ayrı kayıtlardır. "Güncel değer" (ham çıktı + düzeltmeler) bu modülde TEK
yerde hesaplanır: `duzeltmeleri_kaydet` (eski_deger ve sıra denetimi), API'nin düzeltilmiş görünümü ve Matching girdisi
aynı hesabı kullanır; böylece birbirinden ayrışmazlar.

Kurallar:
- Düzeltmeler `(surum_no, id)` sırasıyla uygulanır; aynı kaydetmedeki düzeltmeler sürüm numarasını paylaşır, `id` sırası
  kaydetme sırasıdır.
- Ders sırası: `ham` dersler için ham çıktıdaki `dersler` listesi indeksi. `eklenen` dersler için o analizdeki
  `ders_ekleme` kayıtlarının `(surum_no, id)` sırasına göre 0'dan başlayan sıra; yeniden numaralanmaz.
- "Ders değil" işareti (ve geri alınması) sırayı kaydırmaz; ders listede kalır, yalnızca `ders_degil` bayrağı değişir.
- `uyari_sirasi` yalnızca ham çıktının `uyarilar` listesini gösterir (eklenen derslerin uyarısı yoktur).
- Uyarı: son kapatma/açma kaydı belirler; kayıt yoksa uyarı açıktır.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from app.models import DersKaynagiEnum, DuzeltmeTuruEnum, ParserDuzeltme, ParserHamCikti

HAM = DersKaynagiEnum.ham
EKLENEN = DersKaynagiEnum.eklenen

# Belge türüne göre düzeltilebilir ders alanları (Parser sözleşmesi: TranskriptDersi, DersPaketiDersi)
TRANSKRIPT_ALANLARI = ("ders_kodu", "ders_adi", "yerel_kredi", "not", "donem")
PAKET_ALANLARI = ("ders_kodu", "ders_adi", "yerel_kredi", "ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari")


def duzeltilebilir_alanlar(belge_turu: Optional[str]) -> tuple:
    """`transkript` ise transkript alanları; diğer her belge türü (ders bilgi paketi) paket alanlarıdır."""
    return TRANSKRIPT_ALANLARI if belge_turu == "transkript" else PAKET_ALANLARI


@dataclass
class GorunumDersi:
    kaynak: DersKaynagiEnum
    sira: int
    alanlar: Dict[str, Any]                 # güncel değerler (ham çıktı + düzeltmeler)
    ders_degil: bool = False
    duzeltilen_alanlar: List[str] = field(default_factory=list)


@dataclass
class GorunumUyarisi:
    sira: int
    uyari: Dict[str, Any]                   # ham çıktıdaki uyarı olduğu gibi
    etkin: bool = True


class DuzeltilmisGorunum:
    """Ham çıktıya düzeltmeleri sırayla uygular. Hem toplu hesap (`gorunum_olustur`) hem de bir kaydetmedeki
    düzeltmeleri tek tek denetlemek için (`uygula`) kullanılır."""

    def __init__(self, cikti: Dict[str, Any], belge_turu: Optional[str] = None):
        cikti = cikti or {}
        self.belge_turu = belge_turu
        self.dersler: List[GorunumDersi] = [
            GorunumDersi(HAM, i, deepcopy(d)) for i, d in enumerate(cikti.get("dersler") or [])]
        self.uyarilar: List[GorunumUyarisi] = [
            GorunumUyarisi(i, deepcopy(u)) for i, u in enumerate(cikti.get("uyarilar") or [])]
        self.ham_ders_sayisi = len(self.dersler)

    # ── Sorgular ───────────────────────────────────────────────────────────────
    @property
    def eklenen_ders_sayisi(self) -> int:
        return len(self.dersler) - self.ham_ders_sayisi

    def ders(self, kaynak: DersKaynagiEnum, sira: Optional[int]) -> Optional[GorunumDersi]:
        """Kaynağa özgü sıradan dersi bulur; yoksa None (negatif veya sınır dışı sıra dahil)."""
        if sira is None or isinstance(sira, bool) or not isinstance(sira, int) or sira < 0:
            return None
        if kaynak == HAM:
            return self.dersler[sira] if sira < self.ham_ders_sayisi else None
        indeks = self.ham_ders_sayisi + sira
        return self.dersler[indeks] if indeks < len(self.dersler) else None

    def uyari(self, sira: Optional[int]) -> Optional[GorunumUyarisi]:
        if sira is None or isinstance(sira, bool) or not isinstance(sira, int) or not 0 <= sira < len(self.uyarilar):
            return None
        return self.uyarilar[sira]

    # ── Düzeltme uygulama ───────────────────────────────────────────────────────
    def uygula(self, tur: DuzeltmeTuruEnum, *, ders_kaynagi: Optional[DersKaynagiEnum] = None,
               ders_sirasi: Optional[int] = None, uyari_sirasi: Optional[int] = None, alan: Optional[str] = None,
               yeni_deger: Any = None) -> None:
        """Bir düzeltmeyi uygular. Geçerlilik (sınır, tür kuralları) burada DEĞİL, servis katmanında denetlenir;
        bu yöntem yalnızca durumu ilerletir. Geçersiz (sınır dışı) bir kayıt sessizce yok sayılır."""
        tur = DuzeltmeTuruEnum(tur)
        if tur == DuzeltmeTuruEnum.ders_ekleme:
            self.dersler.append(GorunumDersi(EKLENEN, self.eklenen_ders_sayisi, deepcopy(yeni_deger or {})))
        elif tur in (DuzeltmeTuruEnum.alan_duzeltme, DuzeltmeTuruEnum.ders_degil, DuzeltmeTuruEnum.ders_degil_geri_al):
            d = self.ders(DersKaynagiEnum(ders_kaynagi), ders_sirasi) if ders_kaynagi is not None else None
            if d is None:
                return
            if tur == DuzeltmeTuruEnum.alan_duzeltme:
                d.alanlar[alan] = deepcopy(yeni_deger)
                if alan not in d.duzeltilen_alanlar:
                    d.duzeltilen_alanlar.append(alan)
            else:
                d.ders_degil = tur == DuzeltmeTuruEnum.ders_degil
        elif tur in (DuzeltmeTuruEnum.uyari_kapatma, DuzeltmeTuruEnum.uyari_acma):
            u = self.uyari(uyari_sirasi)
            if u is not None:
                u.etkin = tur == DuzeltmeTuruEnum.uyari_acma


def gorunum_olustur(cikti: Dict[str, Any], belge_turu: Optional[str],
                    duzeltmeler: Iterable[ParserDuzeltme]) -> DuzeltilmisGorunum:
    """Saf hesap: ham çıktı + sıralı düzeltmeler. `duzeltmeler` `(surum_no, id)` sırasında olmalıdır."""
    g = DuzeltilmisGorunum(cikti, belge_turu)
    for k in duzeltmeler:
        g.uygula(k.tur, ders_kaynagi=k.ders_kaynagi, ders_sirasi=k.ders_sirasi, uyari_sirasi=k.uyari_sirasi,
                 alan=k.alan, yeni_deger=k.yeni_deger)
    return g


def analiz_gorunumu(db: Session, analiz_id: int) -> Optional[DuzeltilmisGorunum]:
    """Bir analizin güncel görünümü. Ham çıktısı yoksa (başarısız/yarım analiz) None."""
    ham: Optional[ParserHamCikti] = db.query(ParserHamCikti).filter_by(analysis_id=analiz_id).one_or_none()
    if ham is None:
        return None
    duzeltmeler = (db.query(ParserDuzeltme).filter(ParserDuzeltme.analysis_id == analiz_id)
                   .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id).all())
    return gorunum_olustur(ham.cikti, ham.belge_turu, duzeltmeler)

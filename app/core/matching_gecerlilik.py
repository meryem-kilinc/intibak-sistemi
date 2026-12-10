"""
Matching çalıştırmasının geçerliliği (Matching Model Taslağı v2.2 §4). Hesaplanır, saklanmaz.

Nedenler:
  durum_tamamlanmadi   çalıştırma `tamamlandi` değil (G-0)
  cift_kumesi_degisti  G-A: girdi_ciftleri (D7 kodlu) != dilekçenin şimdiki çiftleri
  onay_surumu_degisti  G-B: onaylanan_duzeltme_surumu != analizin şimdiki duzeltme_surumu
  analiz_guncel_degil  G-C: analiz, belgenin güncel sürümündeki en güncel başarılı analiz değil
  onay_gecersiz        G-D: analizin şimdiki sürümü için onayı yok
  belge_kumesi_degisti G-E: bağlı belgeler != dilekçenin şimdiki transkript/ders içeriği/hedef içerik belgeleri
İlgisiz belge türleri geçerliliği bozmaz.
"""

from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.matching_servis import _cift_listesi
from app.core.parser_uygunluk import _onay_durumu, aday_analiz
from app.models import Document, DosyaTurEnum, MatchingCalistirma, MatchingDurumEnum


@dataclass
class Gecerlilik:
    gecerli: bool
    nedenler: List[str] = field(default_factory=list)


def _ilgili_turler() -> set:
    turler = {DosyaTurEnum.transkript, DosyaTurEnum.ders_icerigi}
    if "hedef_ders_icerigi" in DosyaTurEnum.__members__:
        turler.add(DosyaTurEnum.hedef_ders_icerigi)
    return turler


def calistirma_gecerli_mi(db: Session, c: MatchingCalistirma) -> Gecerlilik:
    if c.durum != MatchingDurumEnum.tamamlandi:
        return Gecerlilik(False, ["durum_tamamlanmadi"])
    nedenler: List[str] = []
    if c.girdi_ciftleri != _cift_listesi(db, c.petition_id):
        nedenler.append("cift_kumesi_degisti")
    bagli_belgeler = set()
    onay_surumu_bozuk = analiz_eski = onay_yok = False
    for ba in c.analizler:
        a = ba.analiz
        db.refresh(a)
        if ba.onaylanan_duzeltme_surumu != a.duzeltme_surumu:
            onay_surumu_bozuk = True
        belge = a.belge_surumu.belge
        bagli_belgeler.add(belge.id)
        guncel = aday_analiz(db, belge.id)
        if guncel is None or guncel.id != a.id:
            analiz_eski = True
        elif _onay_durumu(db, a) is not None:
            onay_yok = True
    if onay_surumu_bozuk:
        nedenler.append("onay_surumu_degisti")
    if analiz_eski:
        nedenler.append("analiz_guncel_degil")
    if onay_yok:
        nedenler.append("onay_gecersiz")
    simdiki = {d.id for d in db.query(Document).filter(Document.petition_id == c.petition_id,
                                                       Document.tur.in_(list(_ilgili_turler()))).all()}
    if simdiki != bagli_belgeler:
        nedenler.append("belge_kumesi_degisti")
    return Gecerlilik(not nedenler, nedenler)


def en_guncel_gecerli_calistirma(db: Session, petition_id: int) -> Optional[MatchingCalistirma]:
    """En büyük id'li `tamamlandi` çalıştırma; geçerliyse döner, değilse None."""
    c = (db.query(MatchingCalistirma)
         .filter(MatchingCalistirma.petition_id == petition_id,
                 MatchingCalistirma.durum == MatchingDurumEnum.tamamlandi)
         .order_by(MatchingCalistirma.id.desc()).first())
    if c is None:
        return None
    return c if calistirma_gecerli_mi(db, c).gecerli else None

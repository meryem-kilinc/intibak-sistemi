"""
Parser kayıtlarının değişmezliği ve `petition_id` tutarlılığı (Model Taslağı v3 §4.5, §4.7).

Bu dinleyiciler tüm veritabanlarında (SQLite testleri dahil) çalışır. PostgreSQL'de ek olarak
migration'daki `BEFORE UPDATE` tetikleyicileri vardır (alembic/versions/0002, 0003).

Kural: ham çıktı, düzeltme, onay ve belge sürümü kayıtları güncellenmez. Tek istisna, kullanıcı
silinince `ON DELETE SET NULL` ile **yalnızca kendi kullanıcı sütununun** dolu değerden NULL'a
geçmesidir (başka hiçbir sütun değişmez). `document_versions.sha256` ayrıca, boşken bir kez
doldurulabilir. `parser_analyses` yalnızca durum, hata kodu, tarihler ve düzeltme sürümü
sütunlarında güncellenebilir.

Kullanıcı silme yolu bu dinleyicilere takılmaz: `User` modelinde bu tablolara giden bir
`relationship` yoktur, `SET NULL` veritabanında yürür (SQLAlchemy toplu güncellemesi değildir).
"""

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session


class DegismezKayitHatasi(Exception):
    """Değişmez bir kayda güncelleme denendi."""


class TutarsizAnalizHatasi(Exception):
    """Analizin dilekçesi, belge sürümünün dilekçesiyle aynı değil (§4.7)."""


# tablo adı -> kullanıcı sütunu (NULL'a geçişine izin verilen) veya None
_DEGISMEZ_TABLOLAR = {
    "parser_raw_outputs": None,
    "parser_corrections": "duzelten_id",
    "parser_approvals": "onaylayan_id",
    "document_versions": "yukleyen_id",
}
_ANALIZ_IZINLI_SUTUNLAR = {"durum", "hata_kodu", "baslangic_tarihi", "bitis_tarihi", "duzeltme_surumu"}
_KORUNAN_TABLOLAR = set(_DEGISMEZ_TABLOLAR) | {"parser_analyses"}


def _degisiklikler(nesne) -> dict:
    """Değişen sütun -> (eski, yeni). Eski değer bilinmiyorsa (yüklenmemiş) eski = _BILINMIYOR."""
    durum = inspect(nesne)
    sonuc = {}
    for ozellik in durum.mapper.column_attrs:
        gecmis = durum.attrs[ozellik.key].history
        if gecmis.has_changes():
            eski = gecmis.deleted[0] if gecmis.deleted else _BILINMIYOR
            yeni = gecmis.added[0] if gecmis.added else None
            sonuc[ozellik.key] = (eski, yeni)
    return sonuc


_BILINMIYOR = object()


def _dolu_degerden_null(degisiklik) -> bool:
    eski, yeni = degisiklik
    return eski is not _BILINMIYOR and eski is not None and yeni is None


def _guncelleme_denetle(mapper, connection, nesne):
    tablo = mapper.local_table.name
    degisen = _degisiklikler(nesne)
    if not degisen:
        return

    if tablo == "parser_analyses":
        izinli = set(_ANALIZ_IZINLI_SUTUNLAR)
        if "baslatan_id" in degisen and _dolu_degerden_null(degisen["baslatan_id"]):
            izinli.add("baslatan_id")
        if set(degisen) <= izinli:
            return
        raise DegismezKayitHatasi(
            f"parser_analyses kaydında yalnızca {sorted(_ANALIZ_IZINLI_SUTUNLAR)} sütunları "
            f"(ve baslatan_id'nin NULL'a geçişi) güncellenebilir; denenen: {sorted(set(degisen) - izinli)}."
        )

    kullanici_sutunu = _DEGISMEZ_TABLOLAR[tablo]
    if kullanici_sutunu and set(degisen) == {kullanici_sutunu} and _dolu_degerden_null(degisen[kullanici_sutunu]):
        return  # ON DELETE SET NULL
    if tablo == "document_versions" and set(degisen) == {"sha256"}:
        eski, yeni = degisen["sha256"]
        if eski is None and yeni is not None:
            return  # boş sha256'nın betikle bir kez doldurulması
    raise DegismezKayitHatasi(f"{tablo} tablosundaki kayıtlar değiştirilemez.")


@event.listens_for(Session, "do_orm_execute")
def _toplu_guncellemeyi_reddet(durum):
    """Korunan tablolara yönelik toplu UPDATE'ler reddedilir.

    Tek istisna: `parser_analyses` için servis katmanının koşullu güncellemeleri (sürüm artırma ve
    onay kilidi). Bunlar `execution_options(parser_servis=True)` ile işaretlenir.
    """
    if not durum.is_update:
        return
    if durum.is_orm_statement:
        tablolar = {m.local_table.name for m in durum.all_mappers}
    else:
        tablolar = {durum.statement.table.name}
    if not tablolar & _KORUNAN_TABLOLAR:
        return
    if tablolar == {"parser_analyses"} and durum.execution_options.get("parser_servis"):
        return
    raise DegismezKayitHatasi(
        "Parser tablolarına toplu UPDATE yapılamaz: " + ", ".join(sorted(tablolar & _KORUNAN_TABLOLAR)) + "."
    )


def _kaydet():
    from app import models

    for sinif in (models.ParserHamCikti, models.ParserDuzeltme, models.ParserOnay,
                  models.DocumentVersion, models.ParserAnaliz):
        event.listen(sinif, "before_update", _guncelleme_denetle)

    @event.listens_for(models.ParserAnaliz, "before_insert")
    def _petition_tutarli_mi(mapper, connection, analiz):
        belge_petition_id = connection.execute(
            select(models.Document.petition_id)
            .select_from(models.DocumentVersion.__table__.join(
                models.Document.__table__, models.DocumentVersion.document_id == models.Document.id))
            .where(models.DocumentVersion.id == analiz.document_version_id)
        ).scalar()
        if belge_petition_id is None:
            raise TutarsizAnalizHatasi(f"{analiz.document_version_id} numaralı belge sürümü bulunamadı.")
        if belge_petition_id != analiz.petition_id:
            raise TutarsizAnalizHatasi(
                f"Analizin dilekçesi ({analiz.petition_id}), belge sürümünün dilekçesinden "
                f"({belge_petition_id}) farklı olamaz."
            )


_kaydet()

"""Belge sürümü servisi testleri (SQLite)."""

import pytest
from sqlalchemy import select

from app.core import belge_servis as bs
from app.core.matching_gecerlilik import calistirma_gecerli_mi
from app.models import DocumentVersion, DosyaTurEnum

from matching_yardimcilar import calistirma, hazir, kullanici, tamamla

SHA_A, SHA_B = "a" * 64, "b" * 64


def _belge(db, h):
    from app.models import Document
    return db.query(Document).filter_by(petition_id=h["p"].id, tur=DosyaTurEnum.transkript).one()


class TestBelgeSurumuEkle:
    def test_yeni_surum_numarasi_artar_ve_guncel_belge_guncellenir(self, db_session):
        h = hazir(db_session)
        belge = _belge(db_session, h)
        hoca = kullanici(db_session, "hoca@ksu.edu.tr")
        s2 = bs.belge_surumu_ekle(db_session, belge, dosya_adi="y.pdf", dosya_yolu="p/y2.pdf", sha256=SHA_A,
                                  boyut_bayt=123, yukleyen=hoca)
        s3 = bs.belge_surumu_ekle(db_session, belge, dosya_adi="z.pdf", dosya_yolu="p/z3.pdf", sha256=SHA_B,
                                  boyut_bayt=0)
        db_session.commit()
        assert (s2.surum_no, s3.surum_no) == (2, 3)
        assert s2.yukleyen_id == hoca.id and s3.yukleyen_id is None and s2.boyut_bayt == 123
        assert (belge.dosya_adi, belge.dosya_yolu) == ("z.pdf", "p/z3.pdf")  # en yüksek sürüm
        # eski sürümler silinmez
        assert [v.dosya_yolu for v in belge.surumler][-2:] == ["p/y2.pdf", "p/z3.pdf"]

    def test_ilk_surum_yeni_belge_icin_1(self, db_session):
        from app.models import Document
        h = hazir(db_session)
        belge = Document(petition_id=h["p"].id, tur=DosyaTurEnum.ders_icerigi, dosya_adi="a.pdf", dosya_yolu="a.pdf")
        db_session.add(belge)
        s = bs.belge_surumu_ekle(db_session, belge, dosya_adi="a.pdf", dosya_yolu="p/a1.pdf", sha256=SHA_A,
                                 boyut_bayt=5)
        assert s.surum_no == 1 and s.sha256 == SHA_A

    @pytest.mark.parametrize("kw", [
        dict(sha256="A" * 64), dict(sha256="a" * 63), dict(sha256=None), dict(boyut_bayt=-1), dict(boyut_bayt=True),
        dict(boyut_bayt="5"), dict(dosya_adi=""), dict(dosya_yolu=""),
    ])
    def test_gecersiz_bilgi_kayit_yazmaz(self, db_session, kw):
        h = hazir(db_session)
        belge = _belge(db_session, h)
        once = db_session.query(DocumentVersion).count()
        arg = dict(dosya_adi="y.pdf", dosya_yolu="p/y.pdf", sha256=SHA_A, boyut_bayt=1)
        arg.update(kw)
        with pytest.raises(bs.GecersizSurumBilgisi):
            bs.belge_surumu_ekle(db_session, belge, **arg)
        assert db_session.query(DocumentVersion).count() == once

    def test_cakisma_belge_surumu_cakismasi_olur_ve_kayit_yazmaz(self, db_session, monkeypatch):
        h = hazir(db_session)
        belge = _belge(db_session, h)
        once = db_session.query(DocumentVersion).count()
        monkeypatch.setattr(bs, "_sonraki_surum_no", lambda db, bid: 1)  # zaten var: eşzamanlı yüklemeyi taklit eder
        with pytest.raises(bs.BelgeSurumuCakismasi):
            bs.belge_surumu_ekle(db_session, belge, dosya_adi="y.pdf", dosya_yolu="p/y.pdf", sha256=SHA_A,
                                 boyut_bayt=1)
        assert db_session.query(DocumentVersion).count() == once
        assert belge.dosya_yolu != "p/y.pdf"

    def test_yeni_surum_eski_matching_calistirmasini_gecersiz_kilar(self, db_session):
        h = hazir(db_session)
        c = tamamla(db_session, h, calistirma(db_session, h))
        assert calistirma_gecerli_mi(db_session, c).gecerli
        bs.belge_surumu_ekle(db_session, _belge(db_session, h), dosya_adi="y.pdf", dosya_yolu="p/y.pdf",
                             sha256=SHA_A, boyut_bayt=1)
        db_session.commit()
        assert "analiz_guncel_degil" in calistirma_gecerli_mi(db_session, c).nedenler

    def test_sha256_hesapla(self):
        assert bs.sha256_hesapla(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    def test_sha256_zorunlu_kisit_surum_1_disinda(self, db_session):
        """Veritabanı güvencesi: surum_no > 1 için sha256 boş olamaz (servisi atlayan ham ekleme de reddedilir)."""
        from sqlalchemy.exc import IntegrityError
        h = hazir(db_session)
        belge = _belge(db_session, h)
        db_session.add(DocumentVersion(document_id=belge.id, surum_no=2, dosya_adi="x", dosya_yolu="x"))
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()


def test_sqlite_rollback_surum_kaydini_gercekten_geri_alir(db_session):
    """pysqlite SAVEPOINT tuzağı: oturumdaki ilk yazma SAVEPOINT ise rollback onu geri almıyordu (conftest'te
    isolation_level=None + açık BEGIN ile giderildi). Endpoint commit'i başarısız olursa sürüm kaydı kalmamalı."""
    h = hazir(db_session)
    belge = _belge(db_session, h)
    belge_id, once = belge.id, db_session.query(DocumentVersion).filter_by(document_id=belge.id).count()
    db_session.expire_all()                       # temiz oturum: ilk komut belge_surumu_ekle içindeki SAVEPOINT
    belge = db_session.get(type(belge), belge_id)
    bs.belge_surumu_ekle(db_session, belge, dosya_adi="y.pdf", dosya_yolu="p/y2.pdf", sha256=SHA_A, boyut_bayt=1)
    db_session.rollback()
    assert db_session.query(DocumentVersion).filter_by(document_id=belge_id).count() == once

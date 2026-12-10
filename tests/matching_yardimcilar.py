"""Matching testleri için ortak yardımcılar (SQLite ve PostgreSQL testleri paylaşır)."""

from app import models
from app.core import matching_servis as ms
from app.core import parser_servis as servis
from app.models import (
    AyrismaDurumuEnum, Document, DocumentVersion, DosyaTurEnum, MatchingRolEnum, Petition, PetitionCourse, User,
)

SHA = "a" * 64
CIKTI_P = {"sozlesme_surumu": "1.1", "dersler": [{"ders_adi": "Programlama I", "yerel_kredi": 4}], "guven": 0.95}
GEREKLI = (DosyaTurEnum.transkript, DosyaTurEnum.hedef_ders_icerigi)
AYARLAR = {"ad_esigi": 0.8}


def kullanici(db, email):
    return db.query(User).filter(User.email == email).one()


def dilekce(db, kodlar=(("ceng 101", "BM101"), ("Özel-Ders", "BM102"))):
    ogrenci = kullanici(db, "ogrenci@ksu.edu.tr")
    p = Petition(ogrenci_id=ogrenci.id, geldigi_universite="U", geldigi_bolum="B",
                 gelis_turu=models.GelisTuruEnum.yatay_gecis)
    db.add(p)
    db.flush()
    for k, h in kodlar:
        db.add(PetitionCourse(petition_id=p.id, kaynak_ders_kodu=k, kaynak_ders_adi="Kaynak",
                              hedef_ders_kodu=h, hedef_ders_adi="Hedef"))
    db.flush()
    return p


def onayli_belge(db, p, tur, hoca, durum=AyrismaDurumuEnum.tamamlandi):
    belge = Document(petition_id=p.id, tur=tur, dosya_adi="t.pdf", dosya_yolu="petitions/x/0.pdf")
    db.add(belge)
    db.flush()
    surum = DocumentVersion(document_id=belge.id, surum_no=1, dosya_adi="t.pdf", dosya_yolu="petitions/x/1.pdf",
                            sha256=SHA, boyut_bayt=10)
    db.add(surum)
    db.flush()
    a = servis.analiz_olustur(db, surum.id, hoca)
    servis.analizi_baslat(db, a)
    ham_cikti = dict(CIKTI_P, belge_turu="transkript" if tur == DosyaTurEnum.transkript else "ders_bilgi_paketi")
    servis.analizi_basarili_bitir(db, a, cikti=ham_cikti, belge_turu=tur.value, parser_surumu="p-0.1",
                                  sozlesme_surumu="1.1", ayrisma_durumu=durum)
    servis.onay_ver(db, a.id, hoca, 0)
    return belge, surum, a


def hazir(db, kodlar=None):
    """Dilekçe + onaylı transkript ve hedef paket analizi. Dönüş sözlüğü."""
    hoca = kullanici(db, "hoca@ksu.edu.tr")
    p = dilekce(db) if kodlar is None else dilekce(db, kodlar)
    _, _, a_k = onayli_belge(db, p, DosyaTurEnum.transkript, hoca)
    _, _, a_h = onayli_belge(db, p, DosyaTurEnum.hedef_ders_icerigi, hoca)
    db.commit()
    return {"p": p, "hoca": hoca, "kaynak": a_k, "hedef": a_h}


def analizler(h):
    return {MatchingRolEnum.kaynak_transkript: h["kaynak"].id, MatchingRolEnum.hedef_ders_paketi: h["hedef"].id}


def calistirma(db, h, baslat=True):
    c = ms.calistirma_olustur(db, h["p"].id, h["hoca"], matching_surumu="matching-0.2.0",
                              ad_yontemi="kelime-jaccard-0.1", ayarlar=AYARLAR, gerekli_turler=GEREKLI)
    if baslat:
        ms.calistirmayi_baslat(db, c)
    db.commit()
    return c


def sonuc_satiri(h, g, **kw):
    """Bir girdi çifti için geçerli, `degerlendirildi` türünde sonuç sözlüğü."""
    s = dict(petition_course_id=g["petition_course_id"], sonuc_turu="degerlendirildi",
             kaynak_analiz_id=h["kaynak"].id, kaynak_ders_sirasi=0, hedef_analiz_id=h["hedef"].id,
             hedef_ders_sirasi=0, kaynak_ders_kodu=g["kaynak_ders_kodu"], kaynak_ders_adi="Kaynak",
             hedef_ders_kodu=g["hedef_ders_kodu"], hedef_ders_adi="Hedef", oneri="kabul",
             uygulanan_kural="R1", gerekce="aynı", ad_benzerligi=0.9, icerik_benzerligi=0.8,
             icerik_aciklama=0.7, icerik_konular=None, icerik_ciktilar=0.5,
             icerik_karsilastirmasi_yapildi=True, kaynak_kredi=4, hedef_kredi=3, delta_k=1,
             belirsizlik_nedenleri=[], uyarilar=[])
    s.update(kw)
    return s


def cikti(h, c, **kw):
    return {"sozlesme_surumu": "1.0", "sonuclar": [sonuc_satiri(h, g, **kw) for g in c.girdi_ciftleri]}


def tamamla(db, h, c, c_ozel=None):
    ms.calistirmayi_tamamla(db, c, c_ozel or cikti(h, c), analizler(h))
    db.commit()
    return c


def gercek_cikti_kur(db):
    """Matching ekibinin `eslestir()` örnek çıktısını (tests/veri) bu veritabanındaki gerçek kimliklere eşler.

    Dönüş: (hazir sözlüğü, isleniyor çalıştırma, eşlenmiş cikti sözlüğü)."""
    import copy
    import json
    from pathlib import Path

    ornek = json.loads((Path(__file__).parent / "veri" / "matching_ornek_cikti.json").read_text("utf-8"))
    h = hazir(db, kodlar=[("BLM 101", "BIL101"), ("MAT101", "GM102"), ("FIZ101", "GM111"), ("ZZ-9", "YY-9")])
    c = calistirma(db, h)
    pc = {11 + i: g["petition_course_id"] for i, g in enumerate(c.girdi_ciftleri)}
    analiz = {10: h["kaynak"].id, 30: h["hedef"].id}
    girdi = copy.deepcopy(ornek)
    girdi["petition_id"] = h["p"].id
    for b in girdi["belgeler"]:
        b["analiz_id"] = analiz.get(b["analiz_id"], b["analiz_id"])
    for r in girdi["sonuclar"]:
        r["petition_course_id"] = pc[r["petition_course_id"]]
        for ref in ("kaynak_ders_ref", "hedef_ders_ref"):
            if r[ref]:
                r[ref]["analiz_id"] = analiz[r[ref]["analiz_id"]]
    return h, c, girdi

"""
PUT /petitions/{id}/degerlendirme ve PATCH /petitions/{id}/status sınırları.

İzole in-memory SQLite veritabanı kullanılır (bkz. conftest.py).
"""

from datetime import datetime

import pytest
from sqlalchemy.exc import OperationalError

from app.models import DurumEnum, KararEnum, Petition, PetitionCourse, User

GEREKCE = "Ders içerikleri %70 oranında örtüşmüyor."


def _degerlendir(client, yetki, dilekce_id, govde, rol="hoca"):
    return client.put(f"/petitions/{dilekce_id}/degerlendirme", json=govde, headers=yetki(rol))


def _kararlar(dilekce, *kararlar):
    """Dilekçenin derslerine sırasıyla verilen kararları istek formatına çevirir."""
    return [
        {"ders_id": ders["id"], "karar": karar, "gerekce": None if karar in (None, "uygun") else GEREKCE}
        for ders, karar in zip(dilekce["dersler"], kararlar)
    ]


def _hoca_id(db_session):
    return db_session.query(User).filter(User.email == "hoca@ksu.edu.tr").one().id


# ── Taslak ────────────────────────────────────────────────────────────────────

def test_ogretim_elemani_taslak_kaydedebilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur(ders_sayisi=2)

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak",
        "intibak_sinifi": 2,
        "dersler": _kararlar(dilekce, "uygun", None),
    })

    assert res.status_code == 200, res.text
    govde = res.json()
    assert govde["degerlendirme_durumu"] == "taslak"
    assert govde["durum"] == "İnceleniyor"  # Frontend: taslak kaydı Beklemede -> İnceleniyor
    assert govde["intibak_sinifi"] == 2
    assert govde["degerlendirme_tarihi"] is None
    assert [d["karar"] for d in govde["dersler"]] == ["uygun", None]
    assert govde["ozet"] == {"toplam": 2, "uygun": 1, "uygun_degil": 0, "ek_belge": 0, "bekleyen": 1}

    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.degerlendiren_id == _hoca_id(db_session)
    assert kayit.intibak_sinifi == "2"
    assert sorted(d.karar for d in kayit.dersler) == sorted([KararEnum.uygun, KararEnum.bekliyor])


def test_taslak_ogrenciye_nihai_karar_gibi_gosterilmez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak", "intibak_sinifi": 3, "dersler": _kararlar(dilekce, "uygun_degil"),
    })

    ogrenci = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json()
    hoca = client.get(f"/petitions/{dilekce['id']}", headers=yetki("hoca")).json()

    assert ogrenci["durum"] == "İnceleniyor"
    assert ogrenci["dersler"][0]["karar"] is None
    assert ogrenci["dersler"][0]["gerekce"] is None
    assert ogrenci["intibak_sinifi"] is None
    # Hoca kendi taslağını görmeye devam eder
    assert hoca["dersler"][0]["karar"] == "uygun_degil"
    assert hoca["intibak_sinifi"] == 3


def test_taslak_sonradan_guncellenebilir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun_degil")})

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun")})

    assert res.status_code == 200
    assert res.json()["dersler"][0]["karar"] == "uygun"
    assert res.json()["dersler"][0]["gerekce"] is None


# ── Ek bilgi ──────────────────────────────────────────────────────────────────

def test_ogretim_elemani_ek_bilgi_isteyebilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur(ders_sayisi=2)

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "ek_bilgi", "dersler": _kararlar(dilekce, "ek_belge", "uygun"),
    })

    assert res.status_code == 200, res.text
    assert res.json()["durum"] == "Ek Bilgi İstendi"
    assert res.json()["degerlendirme_durumu"] == "taslak"
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.durum is DurumEnum.iade_edildi
    assert kayit.degerlendirme_durumu == "taslak"
    assert kayit.degerlendirme_tarihi is None


def test_ek_bilgi_icin_en_az_bir_ek_belge_karari_gerekir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "ek_bilgi", "dersler": _kararlar(dilekce, "uygun")})

    assert res.status_code == 422


# ── Kesinleştirme ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "kararlar, beklenen",
    [
        (("uygun", "uygun", "uygun"), "Onaylandı"),
        (("uygun_degil", "uygun_degil", "uygun_degil"), "Reddedildi"),
        (("uygun", "uygun_degil", "uygun"), "Kısmen Onaylandı"),
        # Frontend kuralı: ek_belge kararı uygun sayılmaz
        (("uygun", "ek_belge", "uygun"), "Kısmen Onaylandı"),
        (("ek_belge", "uygun_degil", "ek_belge"), "Reddedildi"),
    ],
)
def test_kesinlestirmede_nihai_durum_ders_kararlarindan_hesaplanir(
    client, yetki, dilekce_olustur, db_session, kararlar, beklenen
):
    dilekce = dilekce_olustur(ders_sayisi=3, belgeli=True)
    once = datetime.utcnow()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 2, "dersler": _kararlar(dilekce, *kararlar),
    })

    assert res.status_code == 200, res.text
    govde = res.json()
    assert govde["durum"] == beklenen
    assert govde["degerlendirme_durumu"] == "kesin"
    assert govde["degerlendirme_tarihi"] is not None
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.degerlendiren_id == _hoca_id(db_session)
    assert kayit.degerlendirme_tarihi >= once


def test_kesinlesen_degerlendirme_ogrenciye_tamamen_gosterilir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur(ders_sayisi=2, belgeli=True)
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 4, "dersler": _kararlar(dilekce, "uygun", "uygun_degil"),
    })

    govde = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json()

    assert govde["durum"] == "Kısmen Onaylandı"
    assert govde["intibak_sinifi"] == 4
    assert [d["karar"] for d in govde["dersler"]] == ["uygun", "uygun_degil"]
    assert govde["dersler"][1]["gerekce"] == GEREKCE


def test_taslaktaki_kararlar_kesinlestirmede_korunur(client, yetki, dilekce_olustur):
    """İstekte gönderilmeyen dersler daha önce kaydedilen kararlarını korur."""
    dilekce = dilekce_olustur(ders_sayisi=2, belgeli=True)
    _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun", "uygun")})

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "kesinlestir", "intibak_sinifi": 1})

    assert res.status_code == 200
    assert res.json()["durum"] == "Onaylandı"


def test_karar_bekleyen_ders_varken_kesinlestirilemez(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur(ders_sayisi=2)

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 1, "dersler": _kararlar(dilekce, "uygun"),
    })

    assert res.status_code == 422
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.durum is DurumEnum.beklemede
    assert kayit.degerlendirme_durumu is None
    assert all(d.karar is KararEnum.bekliyor for d in kayit.dersler)


def test_kesinlesen_degerlendirme_degistirilemez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur(belgeli=True)
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 1, "dersler": _kararlar(dilekce, "uygun"),
    })

    tekrar = _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun_degil")})
    patch = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki("hoca"))

    assert tekrar.status_code == 409
    assert patch.status_code == 409
    assert client.get(f"/petitions/{dilekce['id']}", headers=yetki("hoca")).json()["durum"] == "Onaylandı"


# ── İntibak sınıfı ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("sinif", [0, 5, -1, "2", 2.5, True, "Hazırlık"])
def test_gecersiz_intibak_sinifi_reddedilir(client, yetki, dilekce_olustur, sinif):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": sinif, "dersler": _kararlar(dilekce, "uygun"),
    })

    assert res.status_code == 422


def test_kesinlestirmede_intibak_sinifi_zorunlu(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "kesinlestir", "dersler": _kararlar(dilekce, "uygun")})

    assert res.status_code == 422


@pytest.mark.parametrize("islem", ["taslak", "ek_bilgi"])
def test_taslak_ve_ek_bilgide_intibak_sinifi_zorunlu_degil(client, yetki, dilekce_olustur, islem):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": islem, "dersler": _kararlar(dilekce, "ek_belge")})

    assert res.status_code == 200


# ── Ders kararları ve gerekçeler ──────────────────────────────────────────────

@pytest.mark.parametrize("karar", ["uygun_degil", "ek_belge"])
@pytest.mark.parametrize("gerekce", [None, "", "   "])
def test_gerekcesiz_taslak_kaydi_basarili(client, yetki, dilekce_olustur, db_session, karar, gerekce):
    """Frontend taslağı gerekçeler doldurulmadan da kaydedebilir."""
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak",
        "dersler": [{"ders_id": dilekce["dersler"][0]["id"], "karar": karar, "gerekce": gerekce}],
    })

    assert res.status_code == 200, res.text
    assert res.json()["dersler"][0]["karar"] == karar
    assert res.json()["dersler"][0]["gerekce"] is None
    assert res.json()["degerlendirme_durumu"] == "taslak"
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).dersler[0].karar is KararEnum[karar]


@pytest.mark.parametrize("karar", ["uygun_degil", "ek_belge"])
@pytest.mark.parametrize("gerekce", [None, "", "   "])
def test_gerekcesiz_kesinlestirme_basarisiz(client, yetki, dilekce_olustur, db_session, karar, gerekce):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 1,
        "dersler": [{"ders_id": dilekce["dersler"][0]["id"], "karar": karar, "gerekce": gerekce}],
    })

    assert res.status_code == 422
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.dersler[0].karar is KararEnum.bekliyor
    assert kayit.degerlendirme_durumu is None
    assert kayit.durum is DurumEnum.beklemede


@pytest.mark.parametrize("gerekce", [None, "", "   "])
def test_gerekcesiz_ek_bilgi_istegi_basarisiz(client, yetki, dilekce_olustur, db_session, gerekce):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "ek_bilgi",
        "dersler": [{"ders_id": dilekce["dersler"][0]["id"], "karar": "ek_belge", "gerekce": gerekce}],
    })

    assert res.status_code == 422
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.dersler[0].karar is KararEnum.bekliyor
    assert kayit.durum is DurumEnum.beklemede


def test_ek_bilgide_gerekcesiz_uygun_degil_karari_da_reddedilir(client, yetki, dilekce_olustur):
    """Mevcut davranış korunur (frontend de ek bilgi için bütün gerekçelerin dolu olmasını ister)."""
    dilekce = dilekce_olustur(ders_sayisi=2)

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "ek_bilgi",
        "dersler": [
            {"ders_id": dilekce["dersler"][0]["id"], "karar": "ek_belge", "gerekce": GEREKCE},
            {"ders_id": dilekce["dersler"][1]["id"], "karar": "uygun_degil"},
        ],
    })

    assert res.status_code == 422


@pytest.mark.parametrize("islem", ["ek_bilgi", "kesinlestir"])
def test_taslakta_gerekcesiz_kalan_karar_sonradan_gerekcesiz_tamamlanamaz(client, yetki, dilekce_olustur, islem):
    """İstekte gönderilmeyen derslerin taslaktaki gerekçesiz kararları da kontrol edilir."""
    dilekce = dilekce_olustur()
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak", "dersler": [{"ders_id": dilekce["dersler"][0]["id"], "karar": "ek_belge"}],
    })

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": islem, "intibak_sinifi": 1})

    assert res.status_code == 422


@pytest.mark.parametrize("islem", ["taslak", "ek_bilgi", "kesinlestir"])
def test_uygun_karari_gerekcesiz_kaydedilebilir(client, yetki, dilekce_olustur, islem):
    dilekce = dilekce_olustur(ders_sayisi=2, belgeli=True)
    # ek_bilgi için en az bir ek_belge kararı gerekir
    ikinci = {"karar": "ek_belge", "gerekce": GEREKCE} if islem == "ek_bilgi" else {"karar": "uygun"}

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": islem, "intibak_sinifi": 1,
        "dersler": [
            {"ders_id": dilekce["dersler"][0]["id"], "karar": "uygun"},
            {"ders_id": dilekce["dersler"][1]["id"], **ikinci},
        ],
    })

    assert res.status_code == 200, res.text
    assert res.json()["dersler"][0]["karar"] == "uygun"
    assert res.json()["dersler"][0]["gerekce"] is None


@pytest.mark.parametrize("karar", ["Uygun", "onaylandi", "bekliyor", "", 1])
def test_gecersiz_karar_degeri_422(client, yetki, dilekce_olustur, karar):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak", "dersler": [{"ders_id": dilekce["dersler"][0]["id"], "karar": karar}],
    })

    assert res.status_code == 422


@pytest.mark.parametrize("islem", ["onayla", "kesin", "", None])
def test_gecersiz_islem_422(client, yetki, dilekce_olustur, islem):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": islem, "dersler": []})

    assert res.status_code == 422


def test_ayni_ders_iki_kez_gonderilemez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    ders = {"ders_id": dilekce["dersler"][0]["id"], "karar": "uygun"}

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": [ders, ders]})

    assert res.status_code == 422


def test_baska_dilekceye_ait_ders_id_reddedilir(client, yetki, dilekce_olustur, db_session):
    hedef = dilekce_olustur()
    baska = dilekce_olustur(ogrenci="ogrenci2")
    baska_ders_id = baska["dersler"][0]["id"]

    res = _degerlendir(client, yetki, hedef["id"], {
        "islem": "taslak",
        "dersler": [
            {"ders_id": hedef["dersler"][0]["id"], "karar": "uygun"},
            {"ders_id": baska_ders_id, "karar": "uygun_degil", "gerekce": GEREKCE},
        ],
    })

    assert res.status_code == 422
    db_session.expire_all()
    # Hiçbir ders değişmemeli: ne hedef dilekçenin dersi ne de başka dilekçenin dersi
    assert db_session.get(PetitionCourse, baska_ders_id).karar is KararEnum.bekliyor
    assert db_session.get(PetitionCourse, hedef["dersler"][0]["id"]).karar is KararEnum.bekliyor
    assert db_session.get(Petition, hedef["id"]).durum is DurumEnum.beklemede


def test_olmayan_ders_id_reddedilir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": [{"ders_id": 99999, "karar": "uygun"}]})

    assert res.status_code == 422


# ── Yetki ve hata yönetimi ────────────────────────────────────────────────────

@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_ogrenci_ve_ogrenci_isleri_403_alir(client, yetki, dilekce_olustur, db_session, rol):
    dilekce = dilekce_olustur()

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 1, "dersler": _kararlar(dilekce, "uygun"),
    }, rol=rol)

    assert res.status_code == 403
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).durum is DurumEnum.beklemede


def test_token_olmadan_401(client, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = client.put(f"/petitions/{dilekce['id']}/degerlendirme", json={"islem": "taslak", "dersler": []})

    assert res.status_code == 401


def test_olmayan_dilekce_404(client, yetki):
    res = _degerlendir(client, yetki, 99999, {"islem": "taslak", "dersler": []})

    assert res.status_code == 404


def test_degerlendiren_istek_govdesinden_alinmaz(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    ogrenci_id = dilekce["ogrenci_id"]

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak", "degerlendiren_id": ogrenci_id, "dersler": _kararlar(dilekce, "uygun"),
    })

    assert res.status_code == 200
    assert res.json()["degerlendiren_id"] == _hoca_id(db_session)


def test_arsivlenmis_dilekce_degerlendirilemez(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    db_session.get(Petition, dilekce["id"]).arsivlendi = True
    db_session.commit()

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun")})

    assert res.status_code == 409


def test_veritabani_hatasinda_rollback_ve_ham_mesaj_gizlenir(client, yetki, dilekce_olustur, db_session, monkeypatch):
    dilekce = dilekce_olustur(belgeli=True)

    def bozuk_commit():
        raise OperationalError("UPDATE petitions ...", {}, Exception("GIZLI_HAM_VERITABANI_MESAJI"))

    # context(): yalnızca commit yaması geri alınır (autouse UPLOAD_DIR ayarı korunur)
    with monkeypatch.context() as m:
        m.setattr(db_session, "commit", bozuk_commit)
        res = _degerlendir(client, yetki, dilekce["id"], {
            "islem": "kesinlestir", "intibak_sinifi": 1, "dersler": _kararlar(dilekce, "uygun"),
        })

    assert res.status_code == 500
    assert "GIZLI_HAM_VERITABANI_MESAJI" not in res.text
    assert "UPDATE" not in res.text
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.durum is DurumEnum.beklemede
    assert kayit.degerlendirme_durumu is None
    assert kayit.dersler[0].karar is KararEnum.bekliyor


# ── PATCH /status sınırları ───────────────────────────────────────────────────

@pytest.mark.parametrize(
    "durum",
    ["Onaylandı", "Reddedildi", "Kısmen Onaylandı", "Ek Bilgi İstendi", "İade Edildi",
     "onaylandi", "kismen_onaylandi", "iade_edildi", "Beklemede", "Arşivlendi"],
)
def test_patch_ile_nihai_karar_verilemez(client, yetki, dilekce_olustur, db_session, durum):
    dilekce = dilekce_olustur()

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": durum}, headers=yetki("hoca"))

    assert res.status_code == 422
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).durum is DurumEnum.beklemede


def test_patch_ile_incelemeye_alinabilir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = client.patch(
        f"/petitions/{dilekce['id']}/status",
        json={"durum": "İnceleniyor", "hoca_notu": "İncelemeye alındı."},
        headers=yetki("hoca"),
    )

    assert res.status_code == 200
    assert res.json()["durum"] == "İnceleniyor"
    assert res.json()["hoca_notu"] == "İncelemeye alındı."


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_patch_hoca_disindaki_rollere_kapali(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki(rol))

    assert res.status_code == 403


# ── Kesinleştirme öncesi zorunlu belgeler ─────────────────────────────────────

from app.models import Document, DocumentVersion, DosyaTurEnum  # noqa: E402


def _kesinlestir(client, yetki, dilekce, *kararlar):
    return _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 2, "dersler": _kararlar(dilekce, *(kararlar or ("uygun",))),
    })


def _degismedi(db_session, dilekce_id, durum=DurumEnum.beklemede, degerlendirme_durumu=None):
    """Başarısız kesinleştirmeden sonra dilekçenin ve ders kararlarının değişmediğini doğrular."""
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce_id)
    assert kayit.durum is durum
    assert kayit.degerlendirme_durumu == degerlendirme_durumu
    assert kayit.degerlendirme_tarihi is None
    assert kayit.degerlendiren_id is None or degerlendirme_durumu is not None
    return kayit


def test_iki_belge_mevcutken_kesinlestirme_basarili(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur(belgeli=True)

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 200, res.text
    assert res.json()["degerlendirme_durumu"] == "kesin"
    assert res.json()["durum"] == "Onaylandı"


@pytest.mark.parametrize("mevcut, eksik", [
    (DosyaTurEnum.hedef_ders_icerigi, "transkript"),
    (DosyaTurEnum.transkript, "hedef_ders_icerikleri"),
])
def test_eksik_belgeyle_kesinlestirme_reddedilir(client, yetki, dilekce_olustur, belge_ekle, db_session, mevcut, eksik):
    dilekce = dilekce_olustur()
    belge_ekle(dilekce["id"], mevcut)

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert f"'{eksik}'" in res.json()["detail"]
    kayit = _degismedi(db_session, dilekce["id"])
    assert kayit.intibak_sinifi is None
    assert kayit.dersler[0].karar is KararEnum.bekliyor


def test_hic_belge_yokken_kesinlestirme_reddedilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert "'transkript'" in res.json()["detail"] and "'hedef_ders_icerikleri'" in res.json()["detail"]
    _degismedi(db_session, dilekce["id"])


def test_basarisiz_kesinlestirmede_taslak_degerlendirme_degismez(client, yetki, dilekce_olustur, db_session):
    """Önceden kaydedilmiş taslak, başarısız kesinleştirme denemesinden sonra olduğu gibi kalır."""
    dilekce = dilekce_olustur(ders_sayisi=2)
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "taslak", "intibak_sinifi": 1, "hoca_notu": "Taslak not",
        "dersler": _kararlar(dilekce, "uygun_degil", None),
    })

    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 3, "hoca_notu": "Kesin not",
        "dersler": _kararlar(dilekce, "uygun", "uygun"),
    })

    assert res.status_code == 422
    kayit = _degismedi(db_session, dilekce["id"], durum=DurumEnum.inceleniyor, degerlendirme_durumu="taslak")
    assert kayit.intibak_sinifi == "1"
    assert kayit.hoca_notu == "Taslak not"
    assert sorted(d.karar for d in kayit.dersler) == sorted([KararEnum.uygun_degil, KararEnum.bekliyor])
    assert db_session.query(Document).count() == 0


def test_dosyasi_sunucuda_olmayan_belge_eksik_sayilir(client, yetki, dilekce_olustur, belge_ekle, db_session):
    dilekce = dilekce_olustur()
    belge_ekle(dilekce["id"], DosyaTurEnum.transkript)
    belge_ekle(dilekce["id"], DosyaTurEnum.hedef_ders_icerigi, dosya_yaz=False)

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert "'hedef_ders_icerikleri'" in res.json()["detail"]
    assert "transkript" not in res.json()["detail"].split("belgeler:")[1]
    _degismedi(db_session, dilekce["id"])


def test_yukleme_klasoru_disini_gosteren_belge_eksik_sayilir(client, yetki, dilekce_olustur, belge_ekle, db_session):
    dilekce = dilekce_olustur()
    transkript, _ = belge_ekle(dilekce["id"])
    transkript.dosya_yolu = "../../conftest.py"
    # Kesinleştirme güncel sürümün yolunu denetler; sürüm kayıtları değiştirilemediği için klasör dışını
    # gösteren yeni bir güncel sürüm eklenir.
    db_session.add(DocumentVersion(document_id=transkript.id, surum_no=2, dosya_adi="transkript.pdf",
                                   dosya_yolu="../../conftest.py", sha256="0" * 64, boyut_bayt=1))
    db_session.commit()

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert "'transkript'" in res.json()["detail"]


def test_baska_dilekcenin_belgeleri_sayilmaz(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    dilekce_olustur(ogrenci="ogrenci2", belgeli=True)  # belgeler başka dilekçede

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    _degismedi(db_session, dilekce["id"])


@pytest.mark.parametrize("islem", ["taslak", "ek_bilgi"])
def test_taslak_ve_ek_bilgide_belge_kontrolu_yapilmaz(client, yetki, dilekce_olustur, islem):
    dilekce = dilekce_olustur()  # belgesiz

    res = _degerlendir(client, yetki, dilekce["id"], {"islem": islem, "dersler": _kararlar(dilekce, "ek_belge")})

    assert res.status_code == 200, res.text


# ── hoca_notu (öğrenciye gösterilen genel açıklama) ve gerekce ────────────────

@pytest.mark.parametrize("islem", ["taslak", "ek_bilgi", "kesinlestir"])
def test_hoca_notu_ogrenci_yanitinda_gorunur(client, yetki, dilekce_olustur, islem):
    dilekce = dilekce_olustur(belgeli=True)
    not_metni = "Başvurunuz incelendi, eksik belgeler nedeniyle iade edilmiştir."
    karar = "uygun" if islem == "kesinlestir" else "ek_belge"
    res = _degerlendir(client, yetki, dilekce["id"], {
        "islem": islem, "intibak_sinifi": 1, "hoca_notu": not_metni, "dersler": _kararlar(dilekce, karar),
    })
    assert res.status_code == 200, res.text

    detay = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json()
    liste = client.get("/petitions/mine", headers=yetki("ogrenci")).json()

    assert detay["hoca_notu"] == not_metni
    assert liste[0]["hoca_notu"] == not_metni


def test_patch_ile_yazilan_hoca_notu_ogrenciye_gorunur(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    not_metni = "Başvurunuz incelemeye alınmıştır."
    client.patch(
        f"/petitions/{dilekce['id']}/status",
        json={"durum": "İnceleniyor", "hoca_notu": not_metni},
        headers=yetki("hoca"),
    )

    detay = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json()

    assert detay["hoca_notu"] == not_metni


def test_hoca_notu_guncellemesi_ders_gerekcelerini_degistirmez(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur(ders_sayisi=2, belgeli=True)
    _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": _kararlar(dilekce, "uygun_degil", "ek_belge")})

    # Yalnızca hoca_notu gönderilir; dersler istekte yok
    _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "hoca_notu": "Genel açıklama"})
    res = _degerlendir(client, yetki, dilekce["id"], {"islem": "kesinlestir", "intibak_sinifi": 1, "hoca_notu": "Son açıklama"})

    assert res.status_code == 200, res.text
    assert [d["gerekce"] for d in res.json()["dersler"]] == [GEREKCE, GEREKCE]
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.hoca_notu == "Son açıklama"
    assert [d.gerekce for d in kayit.dersler] == [GEREKCE, GEREKCE]
    # Kesinleşen değerlendirmede öğrenci ders gerekçelerini ve genel açıklamayı birlikte görür
    ogrenci = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json()
    assert ogrenci["hoca_notu"] == "Son açıklama"
    assert [d["gerekce"] for d in ogrenci["dersler"]] == [GEREKCE, GEREKCE]


def test_openapi_hoca_notu_ve_gerekce_aciklamalari(client):
    semalar = client.get("/openapi.json").json()["components"]["schemas"]

    for sema in ("PetitionResponse", "DegerlendirmeIstek", "PetitionStatusUpdate"):
        assert "öğrenciye gösterilen genel açıklama" in semalar[sema]["properties"]["hoca_notu"]["description"]
    assert "Ders bazında" in semalar["PetitionCourseResponse"]["properties"]["gerekce"]["description"]


# ── Arşivlenmemiş dilekçede PATCH davranışı ───────────────────────────────────

@pytest.mark.parametrize("hazirlik", ["beklemede", "ek_bilgi", "taslak"])
def test_arsivlenmemis_dilekcede_patch_calisir(client, yetki, dilekce_olustur, db_session, hazirlik):
    dilekce = dilekce_olustur()
    if hazirlik != "beklemede":
        _degerlendir(client, yetki, dilekce["id"], {"islem": hazirlik, "dersler": _kararlar(dilekce, "ek_belge")})

    res = client.patch(
        f"/petitions/{dilekce['id']}/status",
        json={"durum": "İnceleniyor", "hoca_notu": "İncelemeye alındı."},
        headers=yetki("hoca"),
    )

    assert res.status_code == 200, res.text
    assert res.json()["durum"] == "İnceleniyor"
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.arsivlendi is False
    assert kayit.hoca_notu == "İncelemeye alındı."


def test_patch_kesinlesmis_arsivlenmemis_dilekcede_409_korunur(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur(belgeli=True)
    _degerlendir(client, yetki, dilekce["id"], {
        "islem": "kesinlestir", "intibak_sinifi": 1, "dersler": _kararlar(dilekce, "uygun"),
    })

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki("hoca"))

    assert res.status_code == 409
    assert "kesinleştirilmiş" in res.json()["detail"]


# ── Ders sıralaması ───────────────────────────────────────────────────────────

def test_dersler_iliskisi_id_ile_siralanir(db_session):
    from sqlalchemy.orm import joinedload

    order_by = Petition.dersler.property.order_by
    assert [str(k) for k in order_by] == [str(PetitionCourse.__table__.c.id)]
    # joinedload ile yapılan sorgularda da ORDER BY eklenir
    sql = str(db_session.query(Petition).options(joinedload(Petition.dersler)).statement)
    assert "ORDER BY petition_courses_1.id" in sql


def test_dersler_artan_id_sirasiyla_doner(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur(ders_sayisi=3)
    # Ders ID'leri ekleme sırasından farklı olsun: büyük ID'li ders önce eklenir
    ornek = dict(kaynak_ders_kodu="X", kaynak_ders_adi="X", hedef_ders_kodu="Y", hedef_ders_adi="Y")
    db_session.add(PetitionCourse(id=900, petition_id=dilekce["id"], **ornek))
    db_session.commit()
    db_session.add(PetitionCourse(id=500, petition_id=dilekce["id"], **ornek))
    db_session.commit()
    db_session.expire_all()

    yanitlar = {
        "detay_hoca": client.get(f"/petitions/{dilekce['id']}", headers=yetki("hoca")).json(),
        "detay_ogrenci": client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci")).json(),
        "mine": client.get("/petitions/mine", headers=yetki("ogrenci")).json()[0],
        "liste": client.get("/petitions/", headers=yetki("ogrenci_isleri")).json()[0],
        "degerlendirme": _degerlendir(client, yetki, dilekce["id"], {"islem": "taslak", "dersler": []}).json(),
    }

    for ad, govde in yanitlar.items():
        idler = [d["id"] for d in govde["dersler"]]
        assert len(idler) == 5, ad
        assert idler == sorted(idler), ad
        assert idler[-2:] == [500, 900], ad

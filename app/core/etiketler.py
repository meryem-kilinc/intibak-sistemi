"""
Backend kodları ile frontend etiketleri arasındaki merkezi eşleştirmeler.

Veritabanı kararlı backend kodlarını saklar; API yanıtları frontend'in beklediği
etiketleri döndürür. Bütün dönüşümler bu dosyadan yapılır.

Ek Bilgi İste akışı:
    Backend durumu : DurumEnum.iade_edildi  (veritabanında 'iade_edildi')
    Frontend etiketi: "Ek Bilgi İstendi"
"""

from typing import Optional, Union

from app.models import DosyaTurEnum, DurumEnum, KararEnum

# Ek Bilgi İste akışının backend'deki karşılığı (bu akış için ayrı bir durum değeri yoktur).
EK_BILGI_DURUMU = DurumEnum.iade_edildi
EK_BILGI_ETIKETI = "Ek Bilgi İstendi"

# Backend durumu -> frontend etiketi.
# Yalnızca frontend'de farklı adlandırılan durumlar özel olarak eşlenir;
# diğer durumların etiketi enum değeriyle aynıdır (ör. "Beklemede", "Onaylandı").
DURUM_ETIKETLERI = {durum: durum.value for durum in DurumEnum}
DURUM_ETIKETLERI[EK_BILGI_DURUMU] = EK_BILGI_ETIKETI

# Girişte kabul edilen yazımlar -> backend durumu:
# frontend etiketi ("Ek Bilgi İstendi"), enum değeri ("İade Edildi") ve enum adı ("iade_edildi").
_DURUM_GIRISLERI = {}
for _durum in DurumEnum:
    _DURUM_GIRISLERI[_durum.name] = _durum
    _DURUM_GIRISLERI[_durum.value] = _durum
for _durum, _etiket in DURUM_ETIKETLERI.items():
    _DURUM_GIRISLERI[_etiket] = _durum


def durum_etiketi(durum: DurumEnum) -> str:
    """Backend durumunu frontend'in gösterdiği etikete çevirir."""
    return DURUM_ETIKETLERI[DurumEnum(durum)]


def durum_coz(deger: Union[str, DurumEnum]) -> DurumEnum:
    """Frontend etiketi, enum değeri veya enum adını backend durumuna çevirir.

    Tanınmayan bir değer için ValueError fırlatır (Pydantic bunu 422'ye dönüştürür).
    """
    if isinstance(deger, DurumEnum):
        return deger
    if isinstance(deger, str) and deger.strip() in _DURUM_GIRISLERI:
        return _DURUM_GIRISLERI[deger.strip()]
    gecerli = ", ".join(f"'{etiket}'" for etiket in DURUM_ETIKETLERI.values())
    raise ValueError(f"Geçersiz dilekçe durumu: '{deger}'. Geçerli değerler: {gecerli}.")


# ── Ders kararları ────────────────────────────────────────────────────────────
# Frontend ders kararlarını enum adlarıyla kullanır: 'uygun', 'uygun_degil', 'ek_belge'.
# Henüz karar verilmemiş ders frontend'de null'dır (backend: KararEnum.bekliyor).
KARAR_KODLARI = {karar.name: karar for karar in KararEnum if karar is not KararEnum.bekliyor}

# Gerekçe yazılması zorunlu kararlar
GEREKCE_ZORUNLU_KARARLAR = {KararEnum.uygun_degil, KararEnum.ek_belge}


def karar_kodu(karar: Optional[KararEnum]) -> Optional[str]:
    """Backend kararını frontend koduna çevirir (bekliyor/boş -> None)."""
    if karar is None:
        return None
    karar = KararEnum(karar)
    return None if karar is KararEnum.bekliyor else karar.name


def karar_coz(deger: Union[str, KararEnum, None]) -> Optional[KararEnum]:
    """Frontend karar kodunu ('uygun', 'uygun_degil', 'ek_belge' veya null) backend kararına çevirir.

    None, "karar verilmedi" anlamına gelir. Tanınmayan bir değer için ValueError fırlatır.
    """
    if deger is None:
        return None
    if isinstance(deger, KararEnum):
        return None if deger is KararEnum.bekliyor else deger
    if isinstance(deger, str) and deger.strip() in KARAR_KODLARI:
        return KARAR_KODLARI[deger.strip()]
    gecerli = ", ".join(f"'{kod}'" for kod in KARAR_KODLARI)
    raise ValueError(f"Geçersiz ders kararı: '{deger}'. Geçerli değerler: {gecerli} veya null.")


# ── Belge türleri ─────────────────────────────────────────────────────────────
# Frontend belge anahtarları: 'transkript', 'ders_icerikleri' (backend: DosyaTurEnum.ders_icerigi; kaynak
# üniversite ders paketi) ve 'hedef_ders_icerikleri' (backend: DosyaTurEnum.hedef_ders_icerigi; KSÜ hedef paketi).
BELGE_TURU_KODLARI = {
    DosyaTurEnum.transkript: "transkript",
    DosyaTurEnum.ders_icerigi: "ders_icerikleri",
    DosyaTurEnum.hedef_ders_icerigi: "hedef_ders_icerikleri",
}

_BELGE_TURU_GIRISLERI = {}
for _tur in DosyaTurEnum:
    _BELGE_TURU_GIRISLERI[_tur.name] = _tur
    _BELGE_TURU_GIRISLERI[_tur.value] = _tur
for _tur, _kod in BELGE_TURU_KODLARI.items():
    _BELGE_TURU_GIRISLERI[_kod] = _tur


def belge_turu_kodu(tur: DosyaTurEnum) -> str:
    """Backend belge türünü frontend anahtarına çevirir (ders_icerigi -> 'ders_icerikleri')."""
    return BELGE_TURU_KODLARI[DosyaTurEnum(tur)]


def belge_turu_coz(deger: Union[str, DosyaTurEnum]) -> DosyaTurEnum:
    """Frontend anahtarını ('transkript', 'ders_icerikleri') veya enum adını backend belge türüne çevirir."""
    if isinstance(deger, DosyaTurEnum):
        return deger
    if isinstance(deger, str) and deger.strip() in _BELGE_TURU_GIRISLERI:
        return _BELGE_TURU_GIRISLERI[deger.strip()]
    gecerli = ", ".join(f"'{kod}'" for kod in BELGE_TURU_KODLARI.values())
    raise ValueError(f"Geçersiz belge türü: '{deger}'. Geçerli değerler: {gecerli}.")

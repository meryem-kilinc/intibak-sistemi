"""
Backend kodları ile frontend etiketleri arasındaki merkezi eşleştirmeler.

Veritabanı kararlı backend kodlarını saklar; API yanıtları frontend'in beklediği
etiketleri döndürür. Bütün dönüşümler bu dosyadan yapılır.

Ek Bilgi İste akışı:
    Backend durumu : DurumEnum.iade_edildi  (veritabanında 'iade_edildi')
    Frontend etiketi: "Ek Bilgi İstendi"
"""

from typing import Union

from app.models import DurumEnum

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

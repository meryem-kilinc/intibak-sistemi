"""
Matching kural katmanı (sözleşme §0, §4; talimat §6.1, §6.2, §6.4, §6.7).

Saf fonksiyonlardır: Pydantic modeline, veritabanına veya dosyaya bağlı değildir. Girdi olarak sayılar ve
metinler alır; yalnızca sözleşmedeki kod enum'larını döndürür.

Kredi kuralı (M2, M7), ΔK = kaynak yerel kredisi − hedef yerel kredisi:
    kredi null          → belirsiz (kaynak_kredi_yok), kural kredi_hesaplanamadi
    ΔK ≤ −2             → ret (ad benzerliğine bakılmaz)
    ΔK = −1, ad ≥ 0,70  → kabul
    ΔK ≥ 0,  ad > 0,50  → kabul
    eşik geçilemedi     → A1: geçici belirsiz (esik_alti_karar_bekliyor)
Öncelik: ΔK ≤ −2 ise her durumda ret; aksi hâlde herhangi bir belirsizlik nedeni varsa öneri kabul olamaz.
"""

from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from app.agents.matching.benzerlik import _ad_parcalari
from app.agents.matching.sozlesme import BelirsizlikKodu, KuralKodu, MatchingUyariKodu, Oneri

# Kural tablosu ekip kararıdır; ayarlanabilir değildir.
AD_ESIGI_DK_SIFIR_VE_ARTI = 0.50  # kesin büyük
AD_ESIGI_DK_EKSI_BIR = 0.70       # büyük veya eşit
SKOR_BASAMAGI = 4


def _yuvarla(deger: Optional[float]) -> Optional[float]:
    """Skorları karşılaştırmadan önce 4 basamağa yuvarlar; aynı değer çıktıya yazılır."""
    return None if deger is None else round(deger, SKOR_BASAMAGI)


def _delta_k(kaynak_kredi: Optional[int], hedef_kredi: Optional[int]) -> Optional[int]:
    """ΔK = kaynak − hedef (M2). Kredilerden biri null ise None (tahmin yok, 0 sayılmaz)."""
    if kaynak_kredi is None or hedef_kredi is None:
        return None
    return kaynak_kredi - hedef_kredi


def _kredi_kurali(delta_k: Optional[int]) -> KuralKodu:
    if delta_k is None:
        return KuralKodu.kredi_hesaplanamadi
    if delta_k <= -2:
        return KuralKodu.dk_eksi_iki_ve_alti
    if delta_k == -1:
        return KuralKodu.dk_eksi_bir
    return KuralKodu.dk_sifir_veya_arti


def _ad_esigi(kural: KuralKodu) -> Optional[float]:
    """Kuralın ad benzerliği eşiği; eşiği olmayan kurallarda None."""
    if kural == KuralKodu.dk_eksi_bir:
        return AD_ESIGI_DK_EKSI_BIR
    if kural == KuralKodu.dk_sifir_veya_arti:
        return AD_ESIGI_DK_SIFIR_VE_ARTI
    return None


def _esik_gecildi(kural: KuralKodu, ad_benzerligi: float) -> bool:
    if kural == KuralKodu.dk_eksi_bir:
        return ad_benzerligi >= AD_ESIGI_DK_EKSI_BIR
    if kural == KuralKodu.dk_sifir_veya_arti:
        return ad_benzerligi > AD_ESIGI_DK_SIFIR_VE_ARTI
    return False


def _genel_ad_koku(metin: Optional[str]) -> str:
    """Ad normalleştirmesi + sondaki sayı atılır (ortak yardımcı `_ad_parcalari`)."""
    return " ".join(_ad_parcalari(metin)[0])


def _genel_ad_mi(ders_adi: Optional[str], ifadeler: Iterable[str]) -> bool:
    """Ad, genel ifade listesindeki bir ifadeye (aynı normalleştirmeyle) birebir eşit mi (M17)?

    "Seçmeli Ders I" → "seçmeli ders" genel addır; "Bitirme Projesi" birebir eşit olmadığı için değildir.
    """
    kok = _genel_ad_koku(ders_adi)
    if not kok:
        return False
    return kok in {k for k in (_genel_ad_koku(i) for i in ifadeler) if k}


def _farkli_ders_numaralari(kaynak_adi: Optional[str], hedef_adi: Optional[str]) -> Optional[Tuple[int, int]]:
    """M20: iki ad da numarayla bitiyor ve numaralar farklıysa (kaynak, hedef) numaraları; değilse None.

    Yalnızca biri numaralıysa kontrol uygulanmaz ("Görsel Programlama I" / "Görsel Programlama"). Ad
    benzerliği yönteminden bağımsızdır. Numaralar sayı olarak karşılaştırılır ("01" = "1").
    """
    kaynak_numarasi = _ad_parcalari(kaynak_adi)[1]
    hedef_numarasi = _ad_parcalari(hedef_adi)[1]
    if kaynak_numarasi is None or hedef_numarasi is None or kaynak_numarasi == hedef_numarasi:
        return None
    return kaynak_numarasi, hedef_numarasi


@dataclass(frozen=True)
class _KuralSonucu:
    oneri: Oneri
    uygulanan_kural: KuralKodu
    belirsizlik_nedenleri: Tuple[BelirsizlikKodu, ...]
    uyarilar: Tuple[MatchingUyariKodu, ...]


def _sirala(kodlar, enum_sinifi) -> tuple:
    """Kodları enum tanım sırasına dizer (determinizm)."""
    return tuple(k for k in enum_sinifi if k in kodlar)


def _kurali_uygula(
    delta_k: Optional[int],
    ad_benzerligi: Optional[float],
    icerik_benzerligi: Optional[float],
    genel_ad: bool,
    esik_yakinlik_toleransi: Optional[float] = None,
    icerik_celiski_esigi: Optional[float] = None,
    ders_numarasi_farkli: bool = False,
) -> _KuralSonucu:
    """Kredi kuralı + belirsizlik kontrolleri. Skorlar önceden `_yuvarla` ile yuvarlanmış olmalıdır.

    `ders_numarasi_farkli` (M20) ve `genel_ad` (M17) kredi hesaplanamasa da belirsizlik nedenidir; ΔK ≤ −2
    ise öneri her durumda ret kalır.

    `icerik_benzerligi` hiçbir eşiğe girmez; yalnızca `icerik_celiski_esigi` açıksa ad–içerik çelişkisinde
    (ad eşiği geçildi, içerik eşiğin altında) belirsizlik ve `icerik_uyumsuzlugu` uyarısı üretir.
    """
    kural = _kredi_kurali(delta_k)
    if kural == KuralKodu.dk_eksi_iki_ve_alti:
        return _KuralSonucu(Oneri.ret, kural, (), ())

    nedenler = set()
    uyarilar = set()
    if kural == KuralKodu.kredi_hesaplanamadi:
        nedenler.add(BelirsizlikKodu.kaynak_kredi_yok)
    else:
        if ad_benzerligi is None:
            raise ValueError("Kredi kuralı uygulanırken ad benzerliği gereklidir.")
        esik = _ad_esigi(kural)
        gecti = _esik_gecildi(kural, ad_benzerligi)
        if not gecti:
            nedenler.add(BelirsizlikKodu.esik_alti_karar_bekliyor)
        if esik_yakinlik_toleransi is not None and _yuvarla(abs(ad_benzerligi - esik)) <= esik_yakinlik_toleransi:
            nedenler.add(BelirsizlikKodu.esige_yakin)
        if (gecti and icerik_celiski_esigi is not None and icerik_benzerligi is not None
                and icerik_benzerligi < icerik_celiski_esigi):
            nedenler.add(BelirsizlikKodu.ad_icerik_celiskisi)
            uyarilar.add(MatchingUyariKodu.icerik_uyumsuzlugu)
    if genel_ad:
        nedenler.add(BelirsizlikKodu.genel_ders_adi)
    if ders_numarasi_farkli:
        nedenler.add(BelirsizlikKodu.ders_numarasi_farkli)

    oneri = Oneri.belirsiz if nedenler else Oneri.kabul
    return _KuralSonucu(oneri, kural, _sirala(nedenler, BelirsizlikKodu), _sirala(uyarilar, MatchingUyariKodu))


# ── Gerekçe ────────────────────────────────────────────────────────────────────

def _sayi(deger: float) -> str:
    """Skor biçimi: 4 basamak, ondalık ayırıcı virgül (karar 11)."""
    return f"{deger:.{SKOR_BASAMAGI}f}".replace(".", ",")


def _esik_metni(esik: float) -> str:
    return f"{esik:.2f}".replace(".", ",")


def _delta_metni(delta_k: int) -> str:
    if delta_k < 0:
        return f"−{abs(delta_k)}"
    if delta_k > 0:
        return f"+{delta_k}"
    return "0"


_NEDEN_CUMLELERI = {
    BelirsizlikKodu.esik_alti_karar_bekliyor: "Eşik altı durumlar için karar bekleniyor.",
    BelirsizlikKodu.genel_ders_adi: "Ders adı genel bir ifade olduğu için ad benzerliği yanıltıcı olabilir.",
    BelirsizlikKodu.esige_yakin: "Ders adı benzerliği eşiğe yakın.",
    BelirsizlikKodu.ad_icerik_celiskisi: "Ders adı benzerliği ile içerik benzerliği çelişiyor.",
}


def _gerekce(
    kaynak_kredi: Optional[int],
    hedef_kredi: Optional[int],
    delta_k: Optional[int],
    ad_benzerligi: Optional[float],
    icerik_benzerligi: Optional[float],
    sonuc: _KuralSonucu,
    ders_numaralari: Optional[Tuple[int, int]] = None,
) -> str:
    """Uygulanan kural ve değerlerden şablonla Türkçe gerekçe üretir (talimat §6.7).

    `ders_numaralari`, M20 nedeni varsa (kaynak, hedef) numaralarıdır; gerekçede "(1 / 2)" biçiminde yazılır.

    Yalnızca sayı ve sabit metin içerir; kişisel veri, dosya yolu ve ham PDF metni yazılmaz.
    """
    kural = sonuc.uygulanan_kural
    if kural == KuralKodu.kredi_hesaplanamadi:
        if kaynak_kredi is None and hedef_kredi is None:
            eksik = "kaynak ve hedef dersin yerel kredisi yok"
        elif kaynak_kredi is None:
            eksik = "kaynak dersin yerel kredisi yok"
        else:
            eksik = "hedef dersin yerel kredisi yok"
        cumleler = [f"Kredi hesaplanamadı: {eksik}."]
        if ad_benzerligi is not None:
            cumleler.append(f"Ders adı benzerliği {_sayi(ad_benzerligi)}.")
    elif kural == KuralKodu.dk_eksi_iki_ve_alti:
        cumleler = [f"Kredi farkı {_delta_metni(delta_k)}; kaynak kredisi hedef kredisinden en az 2 düşük.",
                    "Ders adı benzerliği bu kuralda kullanılmaz."]  # U15
    else:
        esik = _ad_esigi(kural)
        gecti = _esik_gecildi(kural, ad_benzerligi)
        if kural == KuralKodu.dk_eksi_bir:
            isaret = "≥" if gecti else "<"
        else:
            isaret = ">" if gecti else "≤"
        cumleler = [f"Kredi farkı {_delta_metni(delta_k)}; ders adı benzerliği "
                    f"{_sayi(ad_benzerligi)} {isaret} {_esik_metni(esik)}."]

    if icerik_benzerligi is not None:
        cumleler.append(f"İçerik benzerliği {_sayi(icerik_benzerligi)} (bilgi amaçlı).")
    for neden in sonuc.belirsizlik_nedenleri:
        if neden == BelirsizlikKodu.ders_numarasi_farkli:
            if ders_numaralari is None:
                raise ValueError("ders_numarasi_farkli nedeni için ders numaraları gereklidir.")
            cumleler.append(f"Ders numaraları farklı ({ders_numaralari[0]} / {ders_numaralari[1]}); "
                            "otomatik kabul önerilmez.")
        elif neden in _NEDEN_CUMLELERI:
            cumleler.append(_NEDEN_CUMLELERI[neden])
    return " ".join(cumleler)

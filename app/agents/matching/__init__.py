"""
Matching Agent: öğrencinin dilekçede seçtiği her kaynak ders → KSÜ hedef ders çifti için öneri üretir.

Ne yapar:
    - Dilekçedeki çiftleri (`petition_courses`) onaylı Parser dersleriyle ders kodu üzerinden eşler (M14, M15).
    - Ders adı benzerliğini (metin), içerik benzerliğini (bilgi amaçlı) ve ΔK = kaynak − hedef yerel kredisini
      hesaplar; kredi kuralını uygular ve `kabul` / `ret` / `belirsiz` önerisi ile gerekçe üretir (M1, M2, M7).

Ne yapmaz:
    - Nihai karar vermez; `petition_courses.karar` alanına yazmaz. Karar öğretim elemanınındır.
    - Hedef dersler arasında arama yapmaz, dilekçede olmayan derslere dokunmaz (M14, M16).
    - Veritabanına, API'ye veya dosyaya erişmez; PDF okumaz.
    - AKTS ve Parser güven skorunu kullanmaz (M5).

Parser'a dokunulmaz (M19): Parser çıktısı yalnızca okunur. Parser dosyaları, modelleri, uyarı kodları ve
sürümleri değiştirilmez; Parser'ın ürettiği alanlar yeniden normalleştirilmez. Dilekçedeki kod yalnızca
Parser'ın `ders_kodu_normallestir` fonksiyonuyla normalleştirilir. Parser'da bir eksik görülürse burada
geçici çözüm yazılmaz.

Modüller:
    sozlesme   : Girdi/çıktı Pydantic modelleri ve kod enum'ları (çıktı şeması v1.1)
    girdi      : `girdi_olustur` ve G1–G5 kontrolleri
    eslestirme : Çiftlerin Parser dersleriyle eşlenmesi (C1–C5)
    benzerlik  : Ad ve içerik benzerliği arayüzleri ve yöntemleri; kodlayıcı arayüzü (M23)
    kurallar   : Kredi kuralı, belirsizlik, genel ad ve gerekçe (saf fonksiyonlar)
    ajan       : `eslestir`

Kullanım:
    from app.agents.matching import eslestir, girdi_olustur

    girdi = girdi_olustur(petition_id, ciftler, [(girdi_belgesi, parser_ciktisi), ...])
    cikti = eslestir(girdi, kodlayici=kodlayici)   # kodlayıcıyı API verir; model kapalıysa
                                                   # KullanilamayanKodlayici("neden")
    cikti.sozlesme_json()

Matching modeli yüklemez; `torch`, `sentence_transformers`, `transformers` ve `numpy` içe aktarılmaz.
"""

from app.agents.matching.ajan import eslestir
from app.agents.matching.benzerlik import Kodlayici, KodlayiciIcerikYontemi, KullanilamayanKodlayici
from app.agents.matching.girdi import GirdiHatasi, girdi_olustur

__all__ = [
    "eslestir", "girdi_olustur", "GirdiHatasi",
    "Kodlayici", "KodlayiciIcerikYontemi", "KullanilamayanKodlayici",
]

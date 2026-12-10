"""
Belge dosyalarının doğrulanması ve diskte saklanması.

Saklama düzeni:
    <UPLOAD_DIR>/petitions/<petition_id>/<uuid4>.<uzantı>

Veritabanındaki `dosya_yolu`, UPLOAD_DIR'a göre GÖRELİ yoldur (ör. "petitions/12/3f2a...e1.pdf");
sunucunun fiziksel yolu API yanıtlarında hiçbir zaman gösterilmez. Kullanıcının verdiği dosya adı
yalnızca görüntüleme ve indirme adı olarak `dosya_adi` alanında tutulur, diskteki adda kullanılmaz.

Yalnızca PDF yüklenebilir (ekip kararı: Parser yalnızca PDF okur). Önceden yüklenmiş JPG/PNG dosyaları
silinmez ve doğru MIME türüyle indirilebilmeye devam eder (`INDIRME_MIME_TURLERI`).

Ayarlar (ortam değişkenleri):
    UPLOAD_DIR   : Belgelerin saklandığı klasör (varsayılan: proje kökündeki uploads/;
                   göreli değerler proje köküne göre çözülür, mutlak yollar aynen kullanılır)
    MAX_DOSYA_MB : En büyük dosya boyutu, MB (varsayılan: 10)
"""

import hashlib
import logging
import os
import re
import unicodedata
import uuid
from pathlib import Path
from typing import NamedTuple, Optional

from fastapi import UploadFile

logger = logging.getLogger(__name__)

PROJE_KOKU = Path(__file__).resolve().parent.parent.parent
VARSAYILAN_MAX_DOSYA_MB = 10
OKUMA_PARCASI = 1024 * 1024  # 1 MB

# Yüklenebilen türler: uzantı -> (kabul edilen MIME türleri, dosyanın başındaki imza baytları)
IZINLI_TURLER = {
    ".pdf": ({"application/pdf"}, (b"%PDF-",)),
}
# İndirmede kullanılan MIME türü. JPG/PNG artık yüklenemez; yalnızca önceden yüklenmiş dosyalar için durur.
INDIRME_MIME_TURLERI = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


class KaydedilenDosya(NamedTuple):
    """Diske yazılan dosyanın bilgileri (belge sürümü kaydı için)."""
    dosya_adi: str      # Görüntüleme/indirme adı
    dosya_yolu: str     # UPLOAD_DIR'a göre göreli yol
    sha256: str         # İçeriğin SHA-256 özeti (64 karakter, küçük harfli onaltılık)
    boyut_bayt: int


class DosyaHatasi(Exception):
    """Kullanıcıya gösterilebilecek dosya doğrulama hatası (HTTP durum kodu ile)."""

    def __init__(self, durum_kodu: int, mesaj: str):
        super().__init__(mesaj)
        self.durum_kodu = durum_kodu
        self.mesaj = mesaj


def yukleme_dizini() -> Path:
    """Belgelerin saklandığı kök klasör (ortam değişkeni her çağrıda okunur).

    UPLOAD_DIR verilmezse proje kökündeki uploads/ kullanılır. Göreli bir değer (ör. "./uploads")
    uygulamanın başlatıldığı çalışma klasörüne değil, PROJE KÖKÜNE göre çözülür; mutlak yol aynen kullanılır.
    """
    deger = (os.getenv("UPLOAD_DIR") or "").strip()
    yol = Path(deger).expanduser() if deger else Path("uploads")
    if not yol.is_absolute():
        yol = PROJE_KOKU / yol
    return yol.resolve()


def max_dosya_bayt() -> int:
    try:
        mb = float(os.getenv("MAX_DOSYA_MB", VARSAYILAN_MAX_DOSYA_MB))
    except ValueError:
        mb = VARSAYILAN_MAX_DOSYA_MB
    return int(mb * 1024 * 1024)


def guvenli_dosya_adi(ad: Optional[str]) -> str:
    """Kullanıcının dosya adını görüntüleme için temizler (klasör kısmı, kontrol karakterleri atılır)."""
    ad = unicodedata.normalize("NFC", ad or "")
    ad = re.split(r"[\\/]", ad)[-1]  # Yalnızca son bileşen: "../../x.pdf" ve "C:\\x.pdf" -> "x.pdf"
    ad = "".join(k for k in ad if unicodedata.category(k)[0] != "C")  # kontrol karakterleri
    ad = re.sub(r'[<>:"|?*]', "_", ad).strip().strip(".")
    if not ad:
        raise DosyaHatasi(422, "Geçerli bir dosya adı bulunamadı.")
    kok, uzanti = os.path.splitext(ad)
    if len(ad) > 200:
        ad = kok[: 200 - len(uzanti)] + uzanti
    return ad


def dosya_uzantisi(ad: str) -> str:
    uzanti = os.path.splitext(ad)[1].lower()
    if uzanti not in IZINLI_TURLER:
        raise DosyaHatasi(415, "Yalnızca PDF dosyaları yüklenebilir.")
    return uzanti


def indirme_mime_turu(dosya_yolu: str) -> str:
    uzanti = os.path.splitext(dosya_yolu)[1].lower()
    return INDIRME_MIME_TURLERI.get(uzanti, "application/octet-stream")


def dosyayi_kaydet(dosya: UploadFile, petition_id: int) -> KaydedilenDosya:
    """Yüklenen dosyayı doğrular, diske kaydeder ve SHA-256 özetini yazarken hesaplar.

    Dosya önce geçici bir adla yazılır, bütün kontroller geçince benzersiz adına taşınır;
    böylece yarım veya geçersiz dosya hiçbir zaman kalıcı adla diskte bulunmaz. Diskteki ad rastgeledir
    (uuid4), sürüm numarasına bağlı değildir.
    """
    gorunen_ad = guvenli_dosya_adi(dosya.filename)
    uzanti = dosya_uzantisi(gorunen_ad)
    izinli_mime, imzalar = IZINLI_TURLER[uzanti]

    mime = (dosya.content_type or "").split(";")[0].strip().lower()
    if mime not in izinli_mime:
        raise DosyaHatasi(415, f"Dosya türü uzantısıyla uyuşmuyor: '{mime or 'bilinmiyor'}'.")

    sinir = max_dosya_bayt()
    hedef_klasor = yukleme_dizini() / "petitions" / str(int(petition_id))
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    benzersiz_ad = f"{uuid.uuid4().hex}{uzanti}"
    gecici = hedef_klasor / f".{benzersiz_ad}.yukleniyor"
    hedef = hedef_klasor / benzersiz_ad

    boyut = 0
    bas = b""
    ozet = hashlib.sha256()
    try:
        with open(gecici, "xb") as cikti:
            while True:
                parca = dosya.file.read(OKUMA_PARCASI)
                if not parca:
                    break
                boyut += len(parca)
                if boyut > sinir:
                    raise DosyaHatasi(413, f"Dosya boyutu en fazla {sinir // (1024 * 1024)} MB olabilir.")
                if len(bas) < 16:
                    bas += parca[: 16 - len(bas)]
                ozet.update(parca)
                cikti.write(parca)
            cikti.flush()
            os.fsync(cikti.fileno())

        if boyut == 0:
            raise DosyaHatasi(422, "Boş dosya yüklenemez.")
        if not any(bas.startswith(imza) for imza in imzalar):
            raise DosyaHatasi(415, "Dosya içeriği PDF değil.")

        os.replace(gecici, hedef)
    finally:
        if gecici.exists():
            gecici.unlink()

    return KaydedilenDosya(gorunen_ad, hedef.relative_to(yukleme_dizini()).as_posix(), ozet.hexdigest(), boyut)


def dosya_yolunu_coz(dosya_yolu: str) -> Optional[Path]:
    """Veritabanındaki göreli yolu güvenli biçimde mutlak yola çevirir.

    Yol UPLOAD_DIR dışına çıkıyorsa (ör. '../', mutlak yol) veya dosya yoksa None döner.
    """
    kok = yukleme_dizini()
    try:
        yol = (kok / dosya_yolu).resolve()
        yol.relative_to(kok)
    except (ValueError, OSError):
        logger.warning("Yükleme klasörü dışındaki dosya yolu reddedildi: %r", dosya_yolu)
        return None
    return yol if yol.is_file() else None


def dosyayi_sil(dosya_yolu: Optional[str]) -> None:
    """Dosyayı siler; hata olursa yalnızca loglar (veritabanı tutarlılığı önceliklidir)."""
    if not dosya_yolu:
        return
    yol = dosya_yolunu_coz(dosya_yolu)
    if yol is None:
        return
    try:
        yol.unlink()
    except OSError:
        logger.exception("Dosya silinemedi: %s", dosya_yolu)

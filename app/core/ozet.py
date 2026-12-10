"""
Özet (hash) yardımcıları (Model Taslağı v3 §4.8).

`cikti_ozeti`: Parser `sozlesme_json()` çıktısının kanonik JSON biçimindeki SHA-256 özeti.
Yöntem etiketi `sha256-json-v1`; biçim ileride değişirse eski kayıtlar etiketle doğrulanabilir kalır.
Bu biçim RFC 8785 (JCS) DEĞİLDİR; Python'a özgü, belgelenmiş bir kanonik biçimdir.
"""

import hashlib
import json
from pathlib import Path
from typing import Union

HASH_YONTEMI = "sha256-json-v1"


def cikti_ozeti(cikti: dict) -> str:
    """Küçük harf hex, 64 karakter. Anahtar sırasından ve boşluktan bağımsızdır."""
    govde = json.dumps(
        cikti,
        ensure_ascii=False,      # Türkçe karakterler olduğu gibi
        sort_keys=True,          # anahtar sırası sabit
        separators=(",", ":"),   # boşluksuz
        allow_nan=False,         # NaN/Infinity hata verir
    )
    return hashlib.sha256(govde.encode("utf-8")).hexdigest()


def dosya_ozeti(yol: Union[str, Path]) -> str:
    """Dosya içeriğinin SHA-256 özeti (küçük harf hex)."""
    ozet = hashlib.sha256()
    with open(yol, "rb") as dosya:
        for parca in iter(lambda: dosya.read(1024 * 1024), b""):
            ozet.update(parca)
    return ozet.hexdigest()


def baytlarin_ozeti(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()

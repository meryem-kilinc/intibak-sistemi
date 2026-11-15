from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field, field_serializer

from app.core.etiketler import belge_turu_kodu
from app.models import DosyaTurEnum


class DocumentResponse(BaseModel):
    """Belge bilgisi. Sunucudaki fiziksel dosya yolu (`dosya_yolu`) yanıtta bulunmaz.

    `tur` frontend anahtarıyla döner: 'transkript' veya 'ders_icerikleri'.
    """
    id: int
    petition_id: int
    tur: DosyaTurEnum
    dosya_adi: str
    yuklenme_tarihi: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("tur")
    def _tur_kodu(self, tur: DosyaTurEnum) -> str:
        return belge_turu_kodu(tur)

    @computed_field
    @property
    def indirme_url(self) -> str:
        return f"/petitions/{self.petition_id}/documents/{self.id}/download"

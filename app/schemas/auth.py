from typing import Optional
from pydantic import BaseModel, ConfigDict
from app.models import RolEnum


class LoginRequest(BaseModel):
    """Giriş isteği JSON şeması."""
    email: str
    sifre: str


class Token(BaseModel):
    """Giriş sonrası döndürülen JWT access token şeması."""
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """Kullanıcı bilgilerini döndüren güvenli şema (şifre alanı içermez)."""
    id: int
    ad_soyad: str
    email: str
    rol: RolEnum
    ogrenci_no: Optional[str] = None
    bolum: Optional[str] = None
    donem: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LoginResponse(Token, UserResponse):
    """Giriş yanıtı: JWT token ve veritabanındaki kullanıcı bilgileri (şifre alanı içermez).

    `token`, frontend uyumluluğu için `access_token` ile aynı JWT değerini taşır.
    """
    token: str

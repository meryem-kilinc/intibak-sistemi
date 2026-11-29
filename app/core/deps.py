from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, RolEnum
from app.core.security import decode_access_token

# auto_error=False yaparak eksik token durumunda 403 yerine 401 Unauthorized dönülmesi sağlanır
security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """Authorization başlığındaki Bearer token'ı doğrular ve veritabanından kullanıcıyı döner."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kimlik doğrulama başlığı (Bearer token) bulunamadı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz veya süresi dolmuş token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    email: str = payload.get("sub")
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token içeriğinde kullanıcı kimliği (sub) bulunamadı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı bulunamadı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_ogrenci(current_user: User = Depends(get_current_user)) -> User:
    """Yalnızca öğrenci rolündeki kullanıcıların erişimine izin verir."""
    if current_user.rol != RolEnum.ogrenci:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem yalnızca öğrenciler tarafından gerçekleştirilebilir.",
        )
    return current_user


def require_hoca(current_user: User = Depends(get_current_user)) -> User:
    """Yalnızca öğretim elemanı (hoca) rolündeki kullanıcıların erişimine izin verir."""
    if current_user.rol != RolEnum.hoca:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem yalnızca öğretim elemanları tarafından gerçekleştirilebilir.",
        )
    return current_user


def require_ogrenci_isleri(current_user: User = Depends(get_current_user)) -> User:
    """Yalnızca öğrenci işleri rolündeki kullanıcıların erişimine izin verir."""
    if current_user.rol != RolEnum.ogrenci_isleri:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem yalnızca öğrenci işleri tarafından gerçekleştirilebilir.",
        )
    return current_user


def require_staff(current_user: User = Depends(get_current_user)) -> User:
    """Yalnızca hoca veya öğrenci işleri rolündeki personelin erişimine izin verir."""
    if current_user.rol not in [RolEnum.hoca, RolEnum.ogrenci_isleri]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için personel yetkisi (hoca veya öğrenci işleri) gerekmektedir.",
        )
    return current_user

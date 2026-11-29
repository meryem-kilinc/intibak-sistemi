from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.auth import LoginRequest, LoginResponse, UserResponse
from app.core.security import verify_password, create_access_token
from app.core.deps import get_current_user

router = APIRouter()


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Kullanıcı Girişi",
    description="E-posta ve şifre ile giriş yaparak JWT access token ve kullanıcı bilgilerini alır.",
)
def login(login_data: LoginRequest, db: Session = Depends(get_db)):
    """JSON formatında e-posta ve şifre kabul ederek kullanıcıyı doğrular ve JWT token üretir."""
    user = db.query(User).filter(User.email == login_data.email).first()
    if not user or not verify_password(login_data.sifre, user.sifre_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-posta veya şifre hatalı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_data = {
        "sub": user.email,
        "id": user.id,
        "rol": user.rol.value,
    }
    access_token = create_access_token(data=token_data)

    # Kullanıcı bilgileri doğrudan veritabanı kaydından alınır (UserResponse şifre alanı içermez).
    kullanici = UserResponse.model_validate(user).model_dump()
    return LoginResponse(
        access_token=access_token,
        token=access_token,
        token_type="bearer",
        **kullanici,
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Aktif Kullanıcı Bilgisi",
    description="Authorization başlığındaki Bearer token ile doğrulanmış kullanıcının profilini döner.",
)
def get_me(current_user: User = Depends(get_current_user)):
    """Giriş yapmış olan kullanıcının temel bilgilerini şifre olmaksızın döndürür."""
    return current_user

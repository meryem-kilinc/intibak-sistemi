from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Şema Alembic ile yönetilir (`alembic upgrade head`); uygulama tablo oluşturmaz.

app = FastAPI(
    title="İntibak Sistemi API",
    description="Ders intibak dilekçe yönetim sistemi",
    version="0.1.0",
)

# CORS ayarı — geliştirme ortamı için açık
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Frontend farklı kökenden (5173 -> 8000) çağırır; tarayıcı özel yanıt başlıklarını ancak burada izin
    # verilirse JavaScript'e gösterir. Parser API hata kodunu bu başlıkta döner (`detail` metin kalır).
    expose_headers=["X-Hata-Kodu"],
)

# Router'ları bağla
from app.routers import auth, documents, parser, petitions
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(petitions.router, prefix="/petitions", tags=["petitions"])
app.include_router(documents.router, prefix="/petitions", tags=["documents"])
# Agent API'leri sürümlü ön ekle (/api/v1) yayınlanır; ilk prototipin endpoint'leri ön eksiz kalır.
app.include_router(parser.router, prefix="/api/v1", tags=["parser"])


@app.get("/health", tags=["meta"])
def health_check():
    """Sunucunun ayakta olduğunu doğrular."""
    return {"status": "ok", "version": "0.1.0"}

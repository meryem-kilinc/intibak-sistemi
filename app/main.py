from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import engine
from app import models

# Tabloları oluştur (yoksa)
models.Base.metadata.create_all(bind=engine)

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
)

# Router'ları bağla
from app.routers import auth, documents, petitions
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(petitions.router, prefix="/petitions", tags=["petitions"])
app.include_router(documents.router, prefix="/petitions", tags=["documents"])


@app.get("/health", tags=["meta"])
def health_check():
    """Sunucunun ayakta olduğunu doğrular."""
    return {"status": "ok", "version": "0.1.0"}

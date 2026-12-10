"""Alembic ortamı.

Bağlantı adresi yalnızca DATABASE_URL ortam değişkeninden gelir. Kabuktan verilen değer,
.env dosyasındakini ezer (override=False). Adres hiçbir yerde varsayılana düşmez: tanımsızsa
Alembic hata verir, böylece yanlışlıkla başka bir veritabanına bağlanılamaz.

Her çalıştırmada hedef sunucu ve veritabanı adı (şifresiz) ekrana yazılır.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv(override=False)

# Not: app.database içe aktarılırken kendi engine'ini kurar (bağlanmaz, yalnızca hazırlar).
from app.database import Base  # noqa: E402
from app import models  # noqa: E402,F401  (tabloların Base.metadata'ya kaydolması için)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _veritabani_adresi() -> str:
    adres = os.getenv("DATABASE_URL")
    if not adres:
        raise RuntimeError(
            "DATABASE_URL tanımlı değil. Örnek: "
            "DATABASE_URL=postgresql://kullanici@localhost:5432/intibak_kopya alembic check"
        )
    return adres


def _hedefi_yaz(adres: str) -> None:
    url = make_url(adres)
    print(
        f"[alembic] hedef: {url.get_backend_name()} | sunucu={url.host or '-'}:{url.port or '-'} "
        f"| veritabanı={url.database}",
        file=sys.stderr,
    )


def _sqlite_mi(adres: str) -> bool:
    return make_url(adres).get_backend_name() == "sqlite"


def run_migrations_offline() -> None:
    adres = _veritabani_adresi()
    _hedefi_yaz(adres)
    context.configure(
        url=adres,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        render_as_batch=_sqlite_mi(adres),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    adres = _veritabani_adresi()
    _hedefi_yaz(adres)
    engine = create_engine(adres, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            render_as_batch=_sqlite_mi(adres),
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

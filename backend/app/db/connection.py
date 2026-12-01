"""Database connection options shared by the API and Alembic."""

import ssl

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def connection_options(database_url: str) -> tuple[URL, dict]:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")
    if url.drivername != "postgresql+asyncpg":
        raise ValueError("DATABASE_URL must use PostgreSQL with asyncpg")

    query = dict(url.query)
    ssl_mode = query.pop("sslmode", None)
    ssl_option = query.pop("ssl", None)
    if ssl_mode and ssl_option:
        raise ValueError("Specify either sslmode or ssl, not both")
    mode = ssl_mode or ssl_option
    neon = bool(url.host and url.host.endswith(".neon.tech"))
    connect_args = {"timeout": 30, "command_timeout": 60}
    if mode in {"require", "verify-ca", "verify-full", "true"} or (mode is None and neon):
        # Keep certificate and hostname verification enabled, including on Windows.
        connect_args["ssl"] = ssl.create_default_context()
    elif mode in {"disable", "false"}:
        if neon:
            raise ValueError("Neon connections require verified TLS")
        connect_args["ssl"] = False
    elif mode is not None:
        raise ValueError("Use sslmode=require, verify-ca, verify-full, or disable")
    return url.set(query=query), connect_args


def create_database_engine(*, migrations: bool = False) -> AsyncEngine:
    url, connect_args = connection_options(settings.DATABASE_URL)
    options = {"poolclass": NullPool} if migrations else {
        "pool_size": 5,
        "max_overflow": 10,
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }
    return create_async_engine(
        url,
        connect_args=connect_args,
        echo=False,
        hide_parameters=True,
        **options,
    )

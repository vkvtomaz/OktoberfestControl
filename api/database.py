import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, make_url


load_dotenv()


def obter_database_url():
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL não está configurada")

    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("DATABASE_URL deve utilizar PostgreSQL com Psycopg 3")
    return url


engine = create_engine(
    obter_database_url(),
    pool_pre_ping=True,
)


def obter_engine():
    return engine

import os
import re
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, make_url, text


RAIZ_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ_PROJETO / ".env")

database_url_teste = (
    os.getenv("TEST_DATABASE_URL", "").strip()
    or os.getenv("DATABASE_URL", "").strip()
)
if not database_url_teste:
    raise RuntimeError("Configure TEST_DATABASE_URL com um banco PostgreSQL de teste")

url_teste = make_url(database_url_teste)
if url_teste.drivername in {"postgres", "postgresql"}:
    url_teste = url_teste.set(drivername="postgresql+psycopg")
if url_teste.drivername != "postgresql+psycopg":
    raise RuntimeError("Os testes desta etapa exigem PostgreSQL com Psycopg 3")

TEST_DB_NAME = url_teste.database or ""
if not re.fullmatch(r"[a-zA-Z0-9_]+_test", TEST_DB_NAME):
    raise RuntimeError(
        "O banco de testes deve ter nome simples terminado em '_test' para proteção"
    )

TEST_DATABASE_URL = url_teste.render_as_string(hide_password=False)
os.environ.update(
    {
        "DATABASE_URL": TEST_DATABASE_URL,
        "TEST_DATABASE_URL": TEST_DATABASE_URL,
        "FLASK_DEBUG": "false",
    }
)

sys.path.insert(0, str(RAIZ_PROJETO))

from api import api as api_module  # noqa: E402
from api.schema import (  # noqa: E402
    cartao,
    cliente,
    lojas,
    movimentacao_cartao,
    produtos,
    transacao_itens,
    transacoes,
)
from init_db import inicializar_banco  # noqa: E402
from seed_db import aplicar_seed  # noqa: E402


def obter_engine_administrativo():
    database_administrativo = os.getenv("TEST_ADMIN_DATABASE", "postgres")
    url_administrativa = url_teste.set(database=database_administrativo)
    return create_engine(
        url_administrativa,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
    )


def encerrar_conexoes_banco(conexao):
    conexao.execute(
        text(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = :nome_banco AND pid <> pg_backend_pid()
            """
        ),
        {"nome_banco": TEST_DB_NAME},
    )


@pytest.fixture(scope="session", autouse=True)
def preparar_banco_teste():
    engine_administrativo = obter_engine_administrativo()
    nome_citado = engine_administrativo.dialect.identifier_preparer.quote(TEST_DB_NAME)

    with engine_administrativo.connect() as conexao:
        encerrar_conexoes_banco(conexao)
        conexao.execute(text(f"DROP DATABASE IF EXISTS {nome_citado}"))
        conexao.execute(text(f"CREATE DATABASE {nome_citado}"))

    inicializar_banco(api_module.engine)
    aplicar_seed(api_module.engine)

    yield

    api_module.engine.dispose()
    with engine_administrativo.connect() as conexao:
        encerrar_conexoes_banco(conexao)
        conexao.execute(text(f"DROP DATABASE IF EXISTS {nome_citado}"))
    engine_administrativo.dispose()


@pytest.fixture(autouse=True)
def limpar_dados():
    tabelas = (
        transacao_itens,
        transacoes,
        movimentacao_cartao,
        produtos,
        lojas,
        cartao,
        cliente,
    )
    with api_module.engine.begin() as conexao:
        for tabela in tabelas:
            conexao.execute(tabela.delete())


@pytest.fixture
def client():
    api_module.app.config.update(TESTING=True)
    with api_module.app.test_client() as cliente_teste:
        yield cliente_teste


@pytest.fixture
def db_connection():
    with api_module.engine.connect() as conexao:
        yield conexao
        conexao.rollback()

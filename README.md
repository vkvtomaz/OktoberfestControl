# OktoberfestControl

Sistema de gestão de cartões de consumo para eventos. O projeto concentra em uma única aplicação o cadastro de clientes, a emissão de cartões, as recargas, as compras em lojas e a consulta do histórico financeiro.

O fluxo de compra foi desenvolvido com atenção especial à integridade do saldo: valores monetários são tratados com `Decimal`, e o cartão é bloqueado durante a transação com `SELECT ... FOR UPDATE`. Assim, a criação da compra e de seus itens é confirmada apenas quando toda a operação termina com sucesso.

## Status

- Aplicação local: validada
- Testes automatizados: 12 testes passando
- Live Demo: [oktoberfestcontrol.streamlit.app](https://oktoberfestcontrol.streamlit.app/)
- Deploy concluído: Streamlit Community Cloud, Render e Neon PostgreSQL

👉 **[Acessar Live Demo](https://oktoberfestcontrol.streamlit.app/)** OBS: APÓS ACESSAR AGUARDE ALGUNS SEGUNDOS PARA A API "ACORDAR"

## Funcionalidades

- cadastro e listagem de clientes;
- emissão de cartões de consumo;
- recarga por diferentes formas de pagamento;
- consulta de saldo;
- cadastro de lojas e produtos;
- compra com verificação de saldo e cartão ativo;
- histórico de recargas e compras;
- dashboard com indicadores e rankings de vendas.

## Arquitetura

```text
Streamlit (frontend)
        ↓ HTTP
Flask API (backend)
        ↓
SQLAlchemy 2.0 Core
        ↓
PostgreSQL + Psycopg 3
```

O frontend não acessa o banco diretamente. Todas as operações passam pela API Flask, responsável pelas validações e transações.

## Decisões técnicas

### SQLAlchemy Core

O acesso ao banco utiliza SQLAlchemy 2.0 Core. As tabelas e consultas são declaradas explicitamente, sem uma camada ORM, mantendo o fluxo SQL visível e adequado ao tamanho do projeto.

O arquivo `api/schema.py` é a fonte de verdade do schema. A criação das tabelas é feita por `init_db.py` com `metadata.create_all()`.

### Integridade financeira

- valores monetários são representados por `Decimal` no Python e `NUMERIC(12, 2)` no PostgreSQL;
- recargas, compras e saldos não utilizam `float`;
- valores e quantidades precisam ser maiores que zero;
- a compra bloqueia a linha do cartão com `SELECT ... FOR UPDATE`;
- transação, itens e atualização financeira são confirmados somente ao final;
- qualquer falha provoca rollback integral da compra.

### Testes em PostgreSQL

A suíte utiliza pytest e um banco PostgreSQL separado. Durante a sessão de testes, o banco é criado, recebe o schema e o seed, tem os dados isolados entre os casos e é removido ao final.

Por segurança, o nome do banco informado em `TEST_DATABASE_URL` deve terminar em `_test`.

## Tecnologias

- Python 3.12
- Streamlit
- Flask
- SQLAlchemy 2.0 Core
- PostgreSQL
- Psycopg 3
- pandas
- requests
- pytest
- Gunicorn

## Pré-requisitos

- Python 3.12 ou versão compatível com as dependências;
- PostgreSQL acessível localmente ou em outro ambiente;
- permissão para criar um banco separado caso os testes sejam executados.

## Execução local

### 1. Entre na pasta do projeto

```bash
cd OktoberfestControl
```

### 2. Crie o ambiente virtual

```bash
python -m venv .venv
```

Ativação no Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Ativação no Linux ou macOS:

```bash
source .venv/bin/activate
```

### 3. Instale as dependências

Aplicação:

```bash
python -m pip install -r requirements.txt
```

Testes e desenvolvimento:

```bash
python -m pip install -r requirements-dev.txt
```

### 4. Configure as variáveis de ambiente

Copie `.env.example` para `.env` e preencha somente o arquivo local. O `.env` não deve ser enviado ao Git.

Exemplo de configuração local com valores ilustrativos:

```dotenv
DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/oktoberfestcontrol
TEST_DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/oktoberfestcontrol_test
API_BASE_URL=http://127.0.0.1:5000
API_TIMEOUT_SECONDS=5
FLASK_DEBUG=false
HOST=127.0.0.1
PORT=5000
```

Variáveis:

| Variável | Uso |
| --- | --- |
| `DATABASE_URL` | Conexão PostgreSQL utilizada pela API e pelos scripts de banco |
| `TEST_DATABASE_URL` | Banco PostgreSQL descartável usado pelo pytest; o nome deve terminar em `_test` |
| `API_BASE_URL` | Endereço da API consumido pelo Streamlit |
| `API_TIMEOUT_SECONDS` | Timeout das requisições HTTP do frontend |
| `FLASK_DEBUG` | Ativa o debug somente quando definido explicitamente como verdadeiro |
| `HOST` | Host do servidor Flask durante a execução local |
| `PORT` | Porta do servidor Flask durante a execução local |

URLs iniciadas por `postgresql://` também são aceitas e normalizadas para o driver Psycopg 3.

### 5. Prepare o banco

Crie previamente o banco definido em `DATABASE_URL`. Depois execute:

```bash
python init_db.py
python seed_db.py
```

`init_db.py` cria as tabelas que ainda não existem. `seed_db.py` insere ou atualiza os dados estruturais necessários: situações do cartão, tipo de movimentação e formas de pagamento.

### 6. Inicie a API

```bash
python -m api.api
```

Com a configuração local do exemplo, o health check estará disponível em:

```text
http://127.0.0.1:5000/health
```

Resposta esperada quando a API e o PostgreSQL estão disponíveis:

```json
{
  "status": "ok",
  "database": "connected"
}
```

### 7. Inicie o Streamlit

Em outro terminal, com o mesmo ambiente virtual ativo:

```bash
python -m streamlit run aplicacao/app.py
```

## Testes

Configure `TEST_DATABASE_URL` com um banco descartável cujo nome termine em `_test`. O usuário PostgreSQL também precisa ter permissão para criar e remover esse banco.

Execute:

```bash
python -m pytest -q
```

Os testes cobrem:

- criação de cliente;
- emissão de cartão;
- recarga e cálculo do saldo;
- precisão monetária sem `float`;
- compra com saldo suficiente;
- rejeição de compra sem saldo;
- cartão bloqueado;
- validações de valores, quantidades e IDs;
- histórico de movimentações;
- rollback da compra em falha intermediária;
- conexão do health check com o banco.

## Estrutura do projeto

```text
OktoberfestControl/
├── api/
│   ├── api.py            # Rotas, validações e regras de negócio
│   ├── database.py       # Engine e configuração do PostgreSQL
│   └── schema.py         # Schema SQLAlchemy Core
├── aplicacao/
│   └── app.py            # Interface Streamlit
├── tests/
│   ├── conftest.py       # Banco e fixtures de teste
│   └── test_fluxos.py    # Testes dos fluxos críticos
├── .env.example          # Nomes das variáveis de ambiente
├── init_db.py            # Criação idempotente das tabelas
├── seed_db.py            # Dados estruturais iniciais
├── requirements.txt      # Dependências da aplicação
└── requirements-dev.txt  # Dependências de desenvolvimento e testes
```

## Execução em produção

A API está preparada para ser servida por Gunicorn em ambiente Linux:

```bash
gunicorn api.api:app --bind 0.0.0.0:$PORT
```

O deploy está concluído com a seguinte arquitetura:

- frontend: Streamlit Community Cloud;
- API: Render;
- banco: Neon PostgreSQL.

A aplicação está disponível em [oktoberfestcontrol.streamlit.app](https://oktoberfestcontrol.streamlit.app/).

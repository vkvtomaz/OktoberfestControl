import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Flask, jsonify, request
from sqlalchemy import and_, func, literal, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

try:
    from database import obter_engine
    from schema import (
        cartao,
        cliente,
        forma_pagamento,
        lojas,
        movimentacao_cartao,
        produtos,
        transacao_itens,
        transacoes,
    )
except ModuleNotFoundError:
    from .database import obter_engine
    from .schema import (
        cartao,
        cliente,
        forma_pagamento,
        lojas,
        movimentacao_cartao,
        produtos,
        transacao_itens,
        transacoes,
    )


app = Flask(__name__)
engine = obter_engine()

SITUACAO_ATIVA_ID = 1
TIPO_RECARGA_ID = 1
CENTAVOS = Decimal("0.01")


class ApiError(Exception):
    def __init__(self, mensagem, status=400, detalhes=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status
        self.detalhes = detalhes or {}


@app.errorhandler(ApiError)
def tratar_erro_api(erro):
    resposta = {"erro": erro.mensagem, **erro.detalhes}
    return jsonify(resposta), erro.status


@app.errorhandler(IntegrityError)
def tratar_erro_integridade(erro):
    app.logger.warning("Erro de integridade no banco: %s", erro)
    return jsonify({"erro": "Registro duplicado ou relacionamento inválido"}), 409


@app.errorhandler(SQLAlchemyError)
def tratar_erro_banco(erro):
    app.logger.exception("Erro ao acessar o banco de dados", exc_info=erro)
    return jsonify({"erro": "Erro ao acessar o banco de dados"}), 500


def texto_obrigatorio(campo):
    valor = request.form.get(campo, "").strip()
    if not valor:
        raise ApiError(f"O campo {campo} é obrigatório")
    return valor


def inteiro_positivo(campo):
    valor = request.form.get(campo, "").strip()
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise ApiError(f"O campo {campo} deve ser um número inteiro positivo")

    if numero <= 0:
        raise ApiError(f"O campo {campo} deve ser maior que zero")
    return numero


def decimal_positivo(campo):
    valor = request.form.get(campo, "").strip()
    try:
        numero = Decimal(valor)
    except (InvalidOperation, ValueError):
        raise ApiError(f"O campo {campo} deve ser um valor monetário válido")

    if not numero.is_finite() or numero <= 0:
        raise ApiError(f"O campo {campo} deve ser maior que zero")
    return numero.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def registros(resultado):
    return [dict(linha) for linha in resultado.mappings().all()]


def id_inserido(resultado):
    return resultado.inserted_primary_key[0]


def buscar_cartao(conexao, cartao_id, bloquear=False, exigir_ativo=False):
    consulta = select(cartao.c.id, cartao.c.situacaoId).where(cartao.c.id == cartao_id)
    if bloquear:
        consulta = consulta.with_for_update()

    registro = conexao.execute(consulta).mappings().one_or_none()
    if registro is None:
        raise ApiError("Cartão não encontrado", 404)
    if exigir_ativo and registro["situacaoId"] != SITUACAO_ATIVA_ID:
        raise ApiError("Cartão bloqueado ou inativo", 409)
    return registro


def exigir_registro(conexao, tabela, registro_id, mensagem):
    existe = conexao.execute(
        select(tabela.c.id).where(tabela.c.id == registro_id)
    ).scalar_one_or_none()
    if existe is None:
        raise ApiError(mensagem, 404)


def total_recargas(conexao, cartao_id=None):
    filtros = movimentacao_cartao.c.tipoMovimentoId == TIPO_RECARGA_ID
    if cartao_id is not None:
        filtros = and_(filtros, movimentacao_cartao.c.cartaoId == cartao_id)
    return conexao.execute(
        select(func.coalesce(func.sum(movimentacao_cartao.c.valorMovimentacao), 0)).where(
            filtros
        )
    ).scalar_one()


def total_compras(conexao, cartao_id=None):
    consulta = select(func.coalesce(func.sum(transacoes.c.valorTransacao), 0))
    if cartao_id is not None:
        consulta = consulta.where(transacoes.c.cartaoId == cartao_id)
    return conexao.execute(consulta).scalar_one()


@app.route("/health", methods=["GET"])
def health_check():
    try:
        with engine.connect() as conexao:
            conexao.execute(select(literal(1))).scalar_one()
        return jsonify({"status": "ok", "database": "connected"})
    except (SQLAlchemyError, KeyError, ValueError):
        return jsonify({"status": "degraded", "database": "unavailable"}), 503


@app.route("/clientes", methods=["GET"])
def listar_clientes():
    with engine.connect() as conexao:
        resultado = conexao.execute(
            select(cliente.c.id, cliente.c.nomeCompleto, cliente.c.cpf, cliente.c.contato)
        )
        return jsonify(registros(resultado))


@app.route("/cadastrar/cliente", methods=["POST"])
def cadastrar_cliente():
    nome = texto_obrigatorio("nomeCompleto")
    cpf = texto_obrigatorio("cpf")
    contato = request.form.get("contato", "").strip() or None

    with engine.begin() as conexao:
        resultado = conexao.execute(
            cliente.insert().values(nomeCompleto=nome, cpf=cpf, contato=contato)
        )
        cliente_id = id_inserido(resultado)
    return jsonify({"mensagem": "Cliente cadastrado com sucesso", "id": cliente_id}), 201


@app.route("/emitir/cartao", methods=["POST"])
def emitir_cartao():
    numero = texto_obrigatorio("numeroCartao")
    cliente_id = inteiro_positivo("clienteId")

    with engine.begin() as conexao:
        exigir_registro(conexao, cliente, cliente_id, "Cliente não encontrado")
        resultado = conexao.execute(
            cartao.insert().values(
                numeroCartao=numero,
                clienteId=cliente_id,
                situacaoId=SITUACAO_ATIVA_ID,
                dataCriacao=func.now(),
            )
        )
        cartao_id = id_inserido(resultado)
    return jsonify({"mensagem": "Cartão emitido com sucesso", "id": cartao_id}), 201


@app.route("/cartoes", methods=["GET"])
def listar_cartoes():
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(select(cartao))))


@app.route("/formas", methods=["GET"])
def listar_formas():
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(select(forma_pagamento))))


@app.route("/recarga", methods=["POST"])
def recarga_cartao():
    cartao_id = inteiro_positivo("cartaoId")
    valor = decimal_positivo("valorMovimentacao")
    forma_pagamento_id = inteiro_positivo("formaPagamentoId")

    with engine.begin() as conexao:
        buscar_cartao(conexao, cartao_id, bloquear=True, exigir_ativo=True)
        exigir_registro(
            conexao,
            forma_pagamento,
            forma_pagamento_id,
            "Forma de pagamento não encontrada",
        )
        resultado = conexao.execute(
            movimentacao_cartao.insert().values(
                cartaoId=cartao_id,
                valorMovimentacao=valor,
                tipoMovimentoId=TIPO_RECARGA_ID,
                formaPagamentoId=forma_pagamento_id,
                dataMovimento=func.now(),
            )
        )
        movimentacao_id = id_inserido(resultado)
    return jsonify({"mensagem": "Recarga realizada com sucesso", "id": movimentacao_id}), 201


@app.route("/compra", methods=["POST"])
def compra():
    cartao_id = inteiro_positivo("cartaoId")
    produto_id = inteiro_positivo("produtoId")
    quantidade = inteiro_positivo("quantidade")

    with engine.begin() as conexao:
        buscar_cartao(conexao, cartao_id, bloquear=True, exigir_ativo=True)

        produto = conexao.execute(
            select(produtos.c.valorUnitario, produtos.c.lojaId).where(
                produtos.c.id == produto_id
            )
        ).mappings().one_or_none()
        if produto is None:
            raise ApiError("Produto não encontrado", 404)

        valor_total = (produto["valorUnitario"] * quantidade).quantize(CENTAVOS)
        saldo_atual = total_recargas(conexao, cartao_id) - total_compras(
            conexao, cartao_id
        )
        if saldo_atual < valor_total:
            raise ApiError(
                "Saldo insuficiente",
                400,
                {
                    "saldoAtual": str(saldo_atual.quantize(CENTAVOS)),
                    "valorCompra": str(valor_total),
                },
            )

        resultado = conexao.execute(
            transacoes.insert().values(
                cartaoId=cartao_id,
                lojaId=produto["lojaId"],
                dataTransacao=func.now(),
                valorTransacao=valor_total,
            )
        )
        transacao_id = id_inserido(resultado)
        conexao.execute(
            transacao_itens.insert().values(
                transacaoId=transacao_id,
                produtoId=produto_id,
                quantidade=quantidade,
                valorUnitario=produto["valorUnitario"],
            )
        )

    return jsonify(
        {
            "mensagem": "Compra realizada com sucesso",
            "id": transacao_id,
            "valorTotal": str(valor_total),
        }
    ), 201


@app.route("/produtos", methods=["GET"])
def listar_produtos():
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(select(produtos))))


@app.route("/cadastrar/produto", methods=["POST"])
def cadastrar_produto():
    nome = texto_obrigatorio("nomeProduto")
    valor = decimal_positivo("valorUnitario")
    loja_id = inteiro_positivo("lojaId")

    with engine.begin() as conexao:
        exigir_registro(conexao, lojas, loja_id, "Loja não encontrada")
        resultado = conexao.execute(
            produtos.insert().values(nomeProduto=nome, valorUnitario=valor, lojaId=loja_id)
        )
        produto_id = id_inserido(resultado)
    return jsonify({"mensagem": "Produto cadastrado com sucesso", "id": produto_id}), 201


@app.route("/lojas", methods=["GET"])
def listar_lojas():
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(select(lojas))))


@app.route("/produtos/loja/<int:loja_id>", methods=["GET"])
def produtos_por_loja(loja_id):
    if loja_id <= 0:
        raise ApiError("Loja não encontrada", 404)

    with engine.connect() as conexao:
        exigir_registro(conexao, lojas, loja_id, "Loja não encontrada")
        resultado = conexao.execute(
            select(produtos.c.id, produtos.c.nomeProduto, produtos.c.valorUnitario).where(
                produtos.c.lojaId == loja_id
            )
        )
        return jsonify(registros(resultado))


@app.route("/saldo/<int:cartao_id>", methods=["GET"])
def consultar_saldo(cartao_id):
    with engine.connect() as conexao:
        buscar_cartao(conexao, cartao_id)
        recargas = total_recargas(conexao, cartao_id)
        compras = total_compras(conexao, cartao_id)
        saldo = recargas - compras

    return jsonify(
        {
            "cartaoId": cartao_id,
            "recargas": str(recargas.quantize(CENTAVOS)),
            "compras": str(compras.quantize(CENTAVOS)),
            "saldo": str(saldo.quantize(CENTAVOS)),
        }
    )


@app.route("/historico/cartao/<int:cartao_id>", methods=["GET"])
def historico_cartao(cartao_id):
    with engine.connect() as conexao:
        buscar_cartao(conexao, cartao_id)

        recargas = registros(
            conexao.execute(
                select(
                    movimentacao_cartao.c.dataMovimento.label("data"),
                    literal("Recarga").label("tipo"),
                    literal(None).label("local"),
                    movimentacao_cartao.c.valorMovimentacao.label("valor"),
                ).where(movimentacao_cartao.c.cartaoId == cartao_id)
            )
        )
        compras = registros(
            conexao.execute(
                select(
                    transacoes.c.dataTransacao.label("data"),
                    literal("Compra").label("tipo"),
                    lojas.c.nomeLoja.label("local"),
                    transacoes.c.valorTransacao.label("valor"),
                )
                .select_from(
                    transacoes.join(lojas, transacoes.c.lojaId == lojas.c.id)
                )
                .where(transacoes.c.cartaoId == cartao_id)
            )
        )
        historico = sorted(recargas + compras, key=lambda item: item["data"], reverse=True)
        return jsonify(historico)


@app.route("/dashboard", methods=["GET"])
def dashboard():
    with engine.connect() as conexao:
        clientes = conexao.execute(select(func.count()).select_from(cliente)).scalar_one()
        cartoes = conexao.execute(select(func.count()).select_from(cartao)).scalar_one()
        compras = conexao.execute(select(func.count()).select_from(transacoes)).scalar_one()
        recargas = total_recargas(conexao)
        gastos = total_compras(conexao)
        saldo_total = recargas - gastos

    return jsonify(
        {
            "clientes": clientes,
            "cartoes": cartoes,
            "compras": compras,
            "saldoTotal": str(saldo_total.quantize(CENTAVOS)),
        }
    )


@app.route("/ranking/lojas", methods=["GET"])
def ranking_lojas():
    total_vendas = func.coalesce(func.sum(transacoes.c.valorTransacao), 0).label(
        "totalVendas"
    )
    quantidade_compras = func.count(transacoes.c.id).label("quantidadeCompras")
    consulta = (
        select(lojas.c.nomeLoja, lojas.c.setor, total_vendas, quantidade_compras)
        .select_from(lojas.outerjoin(transacoes, transacoes.c.lojaId == lojas.c.id))
        .group_by(lojas.c.id, lojas.c.nomeLoja, lojas.c.setor)
        .order_by(total_vendas.desc())
    )
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(consulta)))


@app.route("/ranking/produtos", methods=["GET"])
def ranking_produtos():
    quantidade_vendida = func.sum(transacao_itens.c.quantidade).label(
        "quantidadeVendida"
    )
    valor_total = func.sum(
        transacao_itens.c.quantidade * transacao_itens.c.valorUnitario
    ).label("valorTotal")
    consulta = (
        select(
            produtos.c.nomeProduto,
            lojas.c.nomeLoja,
            quantidade_vendida,
            valor_total,
        )
        .select_from(
            transacao_itens.join(
                produtos, transacao_itens.c.produtoId == produtos.c.id
            ).join(lojas, produtos.c.lojaId == lojas.c.id)
        )
        .group_by(produtos.c.id, produtos.c.nomeProduto, lojas.c.nomeLoja)
        .order_by(quantidade_vendida.desc())
    )
    with engine.connect() as conexao:
        return jsonify(registros(conexao.execute(consulta)))


@app.route("/cadastrar/loja", methods=["POST"])
def cadastrar_loja():
    nome = texto_obrigatorio("nomeLoja")
    setor = request.form.get("setor", "").strip() or None

    with engine.begin() as conexao:
        resultado = conexao.execute(lojas.insert().values(nomeLoja=nome, setor=setor))
        loja_id = id_inserido(resultado)
    return jsonify({"mensagem": "Loja cadastrada com sucesso", "id": loja_id}), 201


def modo_debug_ativo():
    return os.getenv("FLASK_DEBUG", "false").strip().lower() in {"1", "true", "yes", "on"}


def porta_configurada():
    try:
        porta = int(os.getenv("PORT", "5000"))
    except ValueError as erro:
        raise RuntimeError("PORT deve ser um número inteiro") from erro
    if not 1 <= porta <= 65535:
        raise RuntimeError("PORT deve estar entre 1 e 65535")
    return porta


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=porta_configurada(),
        debug=modo_debug_ativo(),
        use_reloader=False,
    )

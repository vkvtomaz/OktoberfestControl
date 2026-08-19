from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from sqlalchemy import func, select

from api import api as api_module
from api.schema import transacoes


def preparar_cenario(client, sufixo, saldo, valor_produto):
    resposta_cliente = client.post(
        "/cadastrar/cliente",
        data={
            "nomeCompleto": f"Cliente Concorrência {sufixo}",
            "cpf": f"CONC-{sufixo}",
            "contato": "CONTATO-FICTICIO",
        },
    )
    assert resposta_cliente.status_code == 201

    resposta_cartao = client.post(
        "/emitir/cartao",
        data={
            "numeroCartao": f"CARTAO-CONC-{sufixo}",
            "clienteId": resposta_cliente.get_json()["id"],
        },
    )
    assert resposta_cartao.status_code == 201
    cartao_id = resposta_cartao.get_json()["id"]

    resposta_loja = client.post(
        "/cadastrar/loja",
        data={"nomeLoja": f"Loja Concorrência {sufixo}", "setor": "Teste"},
    )
    assert resposta_loja.status_code == 201

    resposta_produto = client.post(
        "/cadastrar/produto",
        data={
            "nomeProduto": f"Produto Concorrência {sufixo}",
            "valorUnitario": valor_produto,
            "lojaId": resposta_loja.get_json()["id"],
        },
    )
    assert resposta_produto.status_code == 201

    resposta_recarga = client.post(
        "/recarga",
        data={
            "cartaoId": cartao_id,
            "valorMovimentacao": saldo,
            "formaPagamentoId": 2,
        },
    )
    assert resposta_recarga.status_code == 201

    return cartao_id, resposta_produto.get_json()["id"]


def comprar_apos_barreira(barreira, cartao_id, produto_id):
    with api_module.app.test_client() as client:
        barreira.wait(timeout=10)
        resposta = client.post(
            "/compra",
            data={
                "cartaoId": cartao_id,
                "produtoId": produto_id,
                "quantidade": 1,
            },
        )
        return resposta.status_code


def test_compras_simultaneas_saldo_disputado(client, db_connection):
    cartao_id, produto_id = preparar_cenario(client, "001", "50.00", "35.00")
    barreira = Barrier(2)

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(
            executor.map(
                lambda _: comprar_apos_barreira(barreira, cartao_id, produto_id),
                range(2),
            )
        )

    assert sorted(resultados) == [201, 400]

    saldo = client.get(f"/saldo/{cartao_id}").get_json()
    assert Decimal(saldo["saldo"]) == Decimal("15.00")

    total_transacoes = db_connection.execute(
        select(func.count()).select_from(transacoes)
    ).scalar_one()
    assert total_transacoes == 1


def test_multiplas_compras_simultaneas_com_saldo(client, db_connection):
    cartao_id, produto_id = preparar_cenario(client, "002", "100.00", "10.00")
    barreira = Barrier(10)

    with ThreadPoolExecutor(max_workers=10) as executor:
        resultados = list(
            executor.map(
                lambda _: comprar_apos_barreira(barreira, cartao_id, produto_id),
                range(10),
            )
        )

    assert resultados == [201] * 10

    saldo = client.get(f"/saldo/{cartao_id}").get_json()
    assert Decimal(saldo["saldo"]) == Decimal("0.00")

    total_transacoes = db_connection.execute(
        select(func.count()).select_from(transacoes)
    ).scalar_one()
    assert total_transacoes == 10

from decimal import Decimal

from sqlalchemy import func, select, text

from api.schema import cartao, transacao_itens, transacoes


def criar_cliente(client):
    resposta = client.post(
        "/cadastrar/cliente",
        data={
            "nomeCompleto": "Cliente Fictício",
            "cpf": "CPF-TESTE-001",
            "contato": "CONTATO-FICTICIO",
        },
    )
    assert resposta.status_code == 201
    return resposta.get_json()["id"]


def emitir_cartao(client):
    cliente_id = criar_cliente(client)
    resposta = client.post(
        "/emitir/cartao",
        data={"numeroCartao": "CARTAO-TESTE-001", "clienteId": cliente_id},
    )
    assert resposta.status_code == 201
    return resposta.get_json()["id"]


def criar_produto(client, valor="3.33"):
    resposta_loja = client.post(
        "/cadastrar/loja",
        data={"nomeLoja": "Loja Fictícia", "setor": "Teste"},
    )
    assert resposta_loja.status_code == 201
    loja_id = resposta_loja.get_json()["id"]

    resposta_produto = client.post(
        "/cadastrar/produto",
        data={"nomeProduto": "Produto Fictício", "valorUnitario": valor, "lojaId": loja_id},
    )
    assert resposta_produto.status_code == 201
    return resposta_produto.get_json()["id"]


def recarregar(client, cartao_id, valor="10.00"):
    return client.post(
        "/recarga",
        data={"cartaoId": cartao_id, "valorMovimentacao": valor, "formaPagamentoId": 2},
    )


def test_criacao_de_cliente(client):
    cliente_id = criar_cliente(client)
    clientes = client.get("/clientes").get_json()

    assert clientes == [
        {
            "id": cliente_id,
            "nomeCompleto": "Cliente Fictício",
            "cpf": "CPF-TESTE-001",
            "contato": "CONTATO-FICTICIO",
        }
    ]


def test_emissao_de_cartao(client):
    cartao_id = emitir_cartao(client)
    cartoes = client.get("/cartoes").get_json()

    assert cartoes[0]["id"] == cartao_id
    assert cartoes[0]["numeroCartao"] == "CARTAO-TESTE-001"
    assert cartoes[0]["situacaoId"] == 1


def test_recarga(client):
    cartao_id = emitir_cartao(client)
    resposta = recarregar(client, cartao_id, "25.40")

    assert resposta.status_code == 201
    saldo = client.get(f"/saldo/{cartao_id}").get_json()
    assert Decimal(saldo["recargas"]) == Decimal("25.40")


def test_calculo_de_saldo_sem_float(client):
    cartao_id = emitir_cartao(client)
    assert recarregar(client, cartao_id, "10.10").status_code == 201
    assert recarregar(client, cartao_id, "0.20").status_code == 201

    saldo = client.get(f"/saldo/{cartao_id}").get_json()
    assert Decimal(saldo["saldo"]) == Decimal("10.30")


def test_compra_com_saldo_suficiente(client):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client, "3.33")
    recarregar(client, cartao_id, "10.00")

    resposta = client.post(
        "/compra",
        data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 3},
    )

    assert resposta.status_code == 201
    assert Decimal(resposta.get_json()["valorTotal"]) == Decimal("9.99")
    saldo = client.get(f"/saldo/{cartao_id}").get_json()
    assert Decimal(saldo["saldo"]) == Decimal("0.01")


def test_compra_sem_saldo_suficiente_nao_grava_transacao(client, db_connection):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client, "3.00")
    recarregar(client, cartao_id, "5.00")

    resposta = client.post(
        "/compra",
        data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 2},
    )

    assert resposta.status_code == 400
    assert resposta.get_json()["erro"] == "Saldo insuficiente"
    total = db_connection.execute(
        select(func.count()).select_from(transacoes)
    ).scalar_one()
    assert total == 0


def test_historico_de_movimentacoes(client):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client, "2.50")
    recarregar(client, cartao_id, "10.00")
    client.post(
        "/compra",
        data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 2},
    )

    historico = client.get(f"/historico/cartao/{cartao_id}").get_json()

    assert len(historico) == 2
    assert {item["tipo"] for item in historico} == {"Recarga", "Compra"}
    assert {Decimal(item["valor"]) for item in historico} == {Decimal("10.00"), Decimal("5.00")}


def test_valida_valores_e_ids(client):
    cartao_id = emitir_cartao(client)

    recarga_negativa = recarregar(client, cartao_id, "-1.00")
    produto_sem_loja = client.post(
        "/cadastrar/produto",
        data={"nomeProduto": "Produto", "valorUnitario": "5.00", "lojaId": 99999},
    )
    cliente_vazio = client.post(
        "/cadastrar/cliente",
        data={"nomeCompleto": "   ", "cpf": "CPF-TESTE-002"},
    )

    assert recarga_negativa.status_code == 400
    assert produto_sem_loja.status_code == 404
    assert cliente_vazio.status_code == 400


def test_rejeita_quantidade_e_preco_invalidos(client):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client, "2.00")
    recarregar(client, cartao_id, "10.00")

    quantidade_zero = client.post(
        "/compra",
        data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 0},
    )
    loja_id = client.get("/lojas").get_json()[0]["id"]
    preco_zero = client.post(
        "/cadastrar/produto",
        data={"nomeProduto": "Inválido", "valorUnitario": "0", "lojaId": loja_id},
    )

    assert quantidade_zero.status_code == 400
    assert preco_zero.status_code == 400


def test_cartao_bloqueado_nao_recarrega_nem_compra(client, db_connection):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client)
    db_connection.execute(
        cartao.update().where(cartao.c.id == cartao_id).values(situacaoId=2)
    )
    db_connection.commit()

    recarga = recarregar(client, cartao_id, "10.00")
    compra = client.post(
        "/compra",
        data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 1},
    )

    assert recarga.status_code == 409
    assert compra.status_code == 409


def test_compra_faz_rollback_se_item_falhar(client, db_connection):
    cartao_id = emitir_cartao(client)
    produto_id = criar_produto(client)
    recarregar(client, cartao_id, "10.00")

    db_connection.execute(
        text(
            """
            CREATE FUNCTION falhar_item_teste() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Falha fictícia no item';
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    db_connection.execute(
        text(
            'CREATE TRIGGER falhar_item_teste BEFORE INSERT ON "transacaoItens" '
            "FOR EACH ROW EXECUTE FUNCTION falhar_item_teste()"
        )
    )
    db_connection.commit()

    try:
        resposta = client.post(
            "/compra",
            data={"cartaoId": cartao_id, "produtoId": produto_id, "quantidade": 1},
        )
        assert resposta.status_code == 500

        total_transacoes = db_connection.execute(
            select(func.count()).select_from(transacoes)
        ).scalar_one()
        total_itens = db_connection.execute(
            select(func.count()).select_from(transacao_itens)
        ).scalar_one()
        assert total_transacoes == 0
        assert total_itens == 0
    finally:
        db_connection.rollback()
        db_connection.execute(
            text('DROP TRIGGER IF EXISTS falhar_item_teste ON "transacaoItens"')
        )
        db_connection.execute(text("DROP FUNCTION IF EXISTS falhar_item_teste()"))
        db_connection.commit()


def test_health_check_inclui_banco(client):
    resposta = client.get("/health")

    assert resposta.status_code == 200
    assert resposta.get_json() == {"status": "ok", "database": "connected"}

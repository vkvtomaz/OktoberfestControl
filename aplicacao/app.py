import os
from decimal import Decimal, InvalidOperation

import streamlit as st
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = (os.getenv("API_BASE_URL") or "http://127.0.0.1:5000").rstrip("/")

try:
    API_TIMEOUT_SECONDS = float(os.getenv("API_TIMEOUT_SECONDS") or "5")
    if API_TIMEOUT_SECONDS <= 0:
        raise ValueError
except ValueError:
    API_TIMEOUT_SECONDS = 5.0


def api_request(method, endpoint, **kwargs):
    try:
        return requests.request(
            method,
            f"{API_BASE_URL}{endpoint}",
            timeout=API_TIMEOUT_SECONDS,
            **kwargs,
        )
    except requests.exceptions.Timeout:
        st.error("A API demorou demais para responder. Tente novamente.")
        st.stop()
    except requests.exceptions.ConnectionError:
        st.error("Não foi possível conectar à API. Verifique se ela está em execução.")
        st.stop()
    except requests.exceptions.RequestException:
        st.error("Ocorreu um erro inesperado ao comunicar com a API.")
        st.stop()


def api_get(endpoint):
    return api_request("GET", endpoint)


def api_post(endpoint, data):
    return api_request("POST", endpoint, data=data)


def resposta_json(response):
    try:
        return response.json()
    except ValueError:
        st.error("A API retornou uma resposta inválida.")
        st.stop()


def exigir_json(response, status_esperado=200):
    if response.status_code != status_esperado:
        try:
            erro = response.json().get("erro")
        except ValueError:
            erro = None
        st.error(erro or f"A API retornou o status HTTP {response.status_code}.")
        st.stop()
    return resposta_json(response)


def formatar_moeda(valor):
    try:
        return f"R$ {Decimal(str(valor)):.2f}"
    except (InvalidOperation, ValueError):
        return "R$ 0.00"


def normalizar_moeda_digitada(valor):
    try:
        numero = Decimal(valor.strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        st.error("Informe um valor monetário válido.")
        st.stop()

    if not numero.is_finite() or numero <= 0:
        st.error("O valor deve ser maior que zero.")
        st.stop()
    return f"{numero:.2f}"

st.set_page_config(
    page_title="Oktoberfest Control",
    layout="wide"
)

st.title("🍺 Oktoberfest Control")

pagina = st.sidebar.radio(
    "Menu",
    [
        "📊 Dashboard",
        "👤 Clientes",
        "💳 Cartões",
        "💰 Recargas",
        "🛒 Compras",
        "📦 Produtos",
        "📜 Histórico"
    ]
)

# =========================
# DASHBOARD
# =========================
if pagina == "📊 Dashboard":

    st.header("Dashboard")

    response_dashboard = api_get("/dashboard")

    if response_dashboard.status_code == 200:

        dashboard = resposta_json(response_dashboard)

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Clientes", dashboard["clientes"])

        with col2:
            st.metric("Cartões", dashboard["cartoes"])

        with col3:
            st.metric("Compras", dashboard["compras"])

        with col4:
            st.metric("Saldo Total", formatar_moeda(dashboard["saldoTotal"]))

    else:
        st.error("Erro ao carregar dashboard.")

    st.divider()

    st.subheader("Ranking de lojas por vendas")

    response_ranking_lojas = api_get("/ranking/lojas")

    if response_ranking_lojas.status_code == 200:

        ranking_lojas = resposta_json(response_ranking_lojas)

        if ranking_lojas:

            df_ranking_lojas = pd.DataFrame(ranking_lojas)

            df_ranking_lojas = df_ranking_lojas.rename(columns={
                "nomeLoja": "Loja",
                "setor": "Setor",
                "totalVendas": "Total Vendido",
                "quantidadeCompras": "Compras"
            })

            df_ranking_lojas["Total Vendido"] = df_ranking_lojas["Total Vendido"].apply(
                formatar_moeda
            )

            st.dataframe(df_ranking_lojas, width="stretch")

        else:
            st.info("Nenhuma venda registrada ainda.")

    else:
        st.error("Erro ao carregar ranking de lojas.")

    st.subheader("Produtos mais vendidos")

    response_ranking_produtos = api_get("/ranking/produtos")

    if response_ranking_produtos.status_code == 200:

        ranking_produtos = resposta_json(response_ranking_produtos)

        if ranking_produtos:

            df_ranking_produtos = pd.DataFrame(ranking_produtos)

            df_ranking_produtos = df_ranking_produtos.rename(columns={
                "nomeProduto": "Produto",
                "nomeLoja": "Loja",
                "quantidadeVendida": "Quantidade Vendida",
                "valorTotal": "Valor Total"
            })

            df_ranking_produtos["Valor Total"] = df_ranking_produtos["Valor Total"].apply(
                formatar_moeda
            )

            st.dataframe(df_ranking_produtos, width="stretch")

        else:
            st.info("Nenhum produto vendido ainda.")

    else:
        st.error("Erro ao carregar produtos mais vendidos.")


# =========================
# CLIENTES
# =========================
if pagina == "👤 Clientes":

    st.header("Clientes")

    st.subheader("Cadastrar cliente")

    with st.form("form_cliente"):

        nome = st.text_input("Nome completo")
        cpf = st.text_input("CPF")
        contato = st.text_input("Contato")

        enviar = st.form_submit_button("Cadastrar")

        if enviar:

            dados = {
                "nomeCompleto": nome,
                "cpf": cpf,
                "contato": contato
            }

            response = api_post("/cadastrar/cliente", dados)

            if response.status_code == 201:
                st.success("Cliente cadastrado com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao cadastrar cliente")

    st.divider()

    st.subheader("Clientes cadastrados")

    response_clientes = api_get("/clientes")

    if response_clientes.status_code == 200:

        clientes = resposta_json(response_clientes)
        df_clientes = pd.DataFrame(clientes)

        st.dataframe(df_clientes, width="stretch")


# =========================
# CARTÕES
# =========================
if pagina == "💳 Cartões":

    st.header("Cartões")

    st.subheader("Emitir cartão")

    response_clientes = api_get("/clientes")
    clientes = exigir_json(response_clientes)

    if not clientes:
        st.warning("Cadastre um cliente antes de emitir cartões.")
        st.stop()

    opcoes_clientes = {
        f"{c['id']} - {c['nomeCompleto']}": c["id"]
        for c in clientes
    }

    with st.form("form_cartao"):

        cliente_selecionado = st.selectbox("Cliente", list(opcoes_clientes.keys()))
        numero_cartao = st.text_input("Número do cartão (ex: OKT0001)")

        enviar = st.form_submit_button("Emitir cartão")

        if enviar:

            dados = {
                "numeroCartao": numero_cartao,
                "clienteId": opcoes_clientes[cliente_selecionado]
            }

            response = api_post("/emitir/cartao", dados)

            if response.status_code == 201:
                st.success("Cartão emitido com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao emitir cartão")


# =========================
# RECARGAS
# =========================
if pagina == "💰 Recargas":

    st.header("Recargas")

    response_cartoes = api_get("/cartoes")
    cartoes = exigir_json(response_cartoes)

    if not cartoes:
        st.warning("Emita um cartão antes de realizar recargas.")
        st.stop()

    opcoes_cartoes = {
        f"{c['id']} - {c['numeroCartao']}": c["id"]
        for c in cartoes
    }

    response_formas = api_get("/formas")
    formas = exigir_json(response_formas)

    opcoes_formas = {
        f"{f['id']} - {f['formaPagamento']}": f["id"]
        for f in formas
    }

    st.subheader("Nova recarga")

    cartao_selecionado = st.selectbox("Cartão", list(opcoes_cartoes.keys()))
    forma_selecionada = st.selectbox("Forma de pagamento", list(opcoes_formas.keys()))

    with st.form("form_recarga"):

        valor_digitado = st.text_input("Valor da recarga", placeholder="0.00")

        enviar = st.form_submit_button("Recarregar")

        if enviar:

            valor = normalizar_moeda_digitada(valor_digitado)

            dados = {
                "cartaoId": opcoes_cartoes[cartao_selecionado],
                "valorMovimentacao": valor,
                "formaPagamentoId": opcoes_formas[forma_selecionada]
            }

            response = api_post("/recarga", dados)

            if response.status_code == 201:
                st.success("Recarga realizada com sucesso!")
            else:
                st.error("Erro na recarga")

    st.divider()

    st.subheader("Consultar saldo do cartão")

    cartao_saldo_selecionado = st.selectbox(
        "Cartão para consulta",
        list(opcoes_cartoes.keys()),
        key="select_saldo_cartao"
    )

    if st.button("Consultar saldo"):

        cartao_id = opcoes_cartoes[cartao_saldo_selecionado]

        response = api_get(f"/saldo/{cartao_id}")

        if response.status_code == 200:

            dados = resposta_json(response)

            st.metric("Saldo Atual", formatar_moeda(dados["saldo"]))

            col1, col2 = st.columns(2)

            with col1:
                st.success(f"Recargas: {formatar_moeda(dados['recargas'])}")

            with col2:
                st.error(f"Compras: {formatar_moeda(dados['compras'])}")

        else:
            st.error("Erro ao consultar saldo.")


# =========================
# COMPRAS
# =========================
if pagina == "🛒 Compras":

    st.header("Compra de produtos")

    response_cartoes = api_get("/cartoes")
    cartoes = exigir_json(response_cartoes)

    response_produtos = api_get("/produtos")
    produtos = exigir_json(response_produtos)

    if not cartoes:
        st.warning("Emita um cartão antes de realizar compras.")
        st.stop()

    if not produtos:
        st.warning("Cadastre produtos antes de realizar compras.")
        st.stop()

    opcoes_cartoes = {
        f"{c['id']} - {c['numeroCartao']}": c["id"]
        for c in cartoes
    }

    opcoes_produtos = {
        f"{p['id']} - {p['nomeProduto']} (R$ {p['valorUnitario']})": p["id"]
        for p in produtos
    }

    cartao_selecionado = st.selectbox(
        "Cartão",
        list(opcoes_cartoes.keys()),
        key="cartao_compra"
    )

    cartao_id = opcoes_cartoes[cartao_selecionado]

    response_saldo = api_get(f"/saldo/{cartao_id}")

    if response_saldo.status_code == 200:

        saldo_info = resposta_json(response_saldo)

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Saldo Atual", formatar_moeda(saldo_info["saldo"]))

        with col2:
            st.metric("Recargas", formatar_moeda(saldo_info["recargas"]))

        with col3:
            st.metric("Compras", formatar_moeda(saldo_info["compras"]))

    with st.form("form_compra"):

        produto_selecionado = st.selectbox(
            "Produto",
            list(opcoes_produtos.keys())
        )

        quantidade = st.number_input(
            "Quantidade",
            min_value=1,
            value=1
        )

        enviar = st.form_submit_button("Comprar")

        if enviar:

            dados = {
                "cartaoId": cartao_id,
                "produtoId": opcoes_produtos[produto_selecionado],
                "quantidade": quantidade
            }

            response = api_post("/compra", dados)

            if response.status_code == 201:

                retorno = resposta_json(response)

                st.success("Compra realizada com sucesso!")

                col1, col2 = st.columns(2)

                with col1:
                    st.metric("Quantidade", quantidade)

                with col2:
                    st.metric("Valor Total", formatar_moeda(retorno["valorTotal"]))

            else:

                erro = resposta_json(response)

                if erro.get("erro") == "Saldo insuficiente":

                    st.error("Saldo insuficiente para realizar a compra.")

                    col1, col2 = st.columns(2)

                    with col1:
                        st.metric("Saldo atual", formatar_moeda(erro["saldoAtual"]))

                    with col2:
                        st.metric("Valor da compra", formatar_moeda(erro["valorCompra"]))

                else:
                    st.error("Erro na compra")


# =========================
# PRODUTOS E LOJAS
# =========================
if pagina == "📦 Produtos":

    st.header("Lojas e Produtos")

    st.subheader("Cadastrar loja")

    with st.form("form_loja"):

        nome_loja = st.text_input("Nome da loja")
        setor = st.text_input("Setor da loja")

        enviar_loja = st.form_submit_button("Cadastrar loja")

        if enviar_loja:

            dados = {
                "nomeLoja": nome_loja,
                "setor": setor
            }

            response = api_post("/cadastrar/loja", dados)

            if response.status_code == 201:
                st.success("Loja cadastrada com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao cadastrar loja")

    st.divider()

    st.subheader("Cadastrar produto")

    response_lojas = api_get("/lojas")
    lojas = exigir_json(response_lojas)

    if not lojas:
        st.warning("Cadastre uma loja antes de cadastrar produtos.")
        st.stop()

    opcoes_lojas = {
        f"{l['id']} - {l['nomeLoja']}": l["id"]
        for l in lojas
    }

    loja_selecionada = st.selectbox(
        "Loja (selecione antes do produto)",
        list(opcoes_lojas.keys())
    )

    loja_id = opcoes_lojas[loja_selecionada]
    loja_info = next(l for l in lojas if l["id"] == loja_id)

    st.caption(f"Setor: {loja_info['setor']}")

    response_produtos = api_get(f"/produtos/loja/{loja_id}")

    if response_produtos.status_code == 200:

        produtos_loja = resposta_json(response_produtos)

        st.subheader("Produtos desta loja")

        if produtos_loja:

            df_produtos = pd.DataFrame(produtos_loja)

            st.dataframe(
                df_produtos,
                width="stretch"
            )

        else:
            st.info("Nenhum produto cadastrado para esta loja.")

    with st.form("form_produto"):

        nome = st.text_input("Nome do produto")
        valor_digitado = st.text_input("Valor unitário", placeholder="0.00")

        enviar = st.form_submit_button("Cadastrar novo produto")

        if enviar:

            valor = normalizar_moeda_digitada(valor_digitado)

            dados = {
                "nomeProduto": nome,
                "valorUnitario": valor,
                "lojaId": loja_id
            }

            response = api_post("/cadastrar/produto", dados)

            if response.status_code == 201:
                st.success("Produto cadastrado com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao cadastrar produto")


# =========================
# HISTÓRICO
# =========================
if pagina == "📜 Histórico":

    st.header("Histórico do cartão")

    response_cartoes = api_get("/cartoes")
    cartoes = exigir_json(response_cartoes)

    if not cartoes:
        st.warning("Nenhum cartão emitido.")
        st.stop()

    opcoes_historico = {
        f"{c['id']} - {c['numeroCartao']}": c["id"]
        for c in cartoes
    }

    cartao_historico = st.selectbox(
        "Cartão",
        list(opcoes_historico.keys()),
        key="historico_cartao"
    )

    if st.button("Consultar histórico"):

        cartao_id = opcoes_historico[cartao_historico]

        response = api_get(f"/historico/cartao/{cartao_id}")

        if response.status_code == 200:

            historico = resposta_json(response)

            if historico:

                dados_tabela = []

                for item in historico:

                    valor = Decimal(str(item["valor"]))

                    if item["tipo"] == "Compra":
                        tipo_formatado = "🛒 Compra"
                        valor_formatado = f"- R$ {valor:.2f}"
                        local = item["local"]
                    else:
                        tipo_formatado = "💰 Recarga"
                        valor_formatado = f"+ R$ {valor:.2f}"
                        local = "Recarga"

                    dados_tabela.append({
                        "Data": item["data"],
                        "Tipo": tipo_formatado,
                        "Local": local,
                        "Valor": valor_formatado
                    })

                df_historico = pd.DataFrame(dados_tabela)

                st.dataframe(
                    df_historico,
                    width="stretch"
                )

            else:
                st.info("Nenhuma movimentação encontrada.")

        else:
            st.error("Erro ao consultar histórico.")

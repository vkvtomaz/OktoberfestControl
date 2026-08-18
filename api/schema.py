from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    func,
)


CONVENCAO_NOMES = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=CONVENCAO_NOMES)

cliente = Table(
    "cliente",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("nomeCompleto", String(255), nullable=False),
    Column("cpf", String(15), nullable=False, unique=True),
    Column("contato", String(255)),
)

situacao_cartao = Table(
    "situacaoCartao",
    metadata,
    Column("id", Integer, Identity(start=3), primary_key=True),
    Column("situacaoCartao", String(30), nullable=False, unique=True),
)

cartao = Table(
    "cartao",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("numeroCartao", String(20), nullable=False, unique=True),
    Column(
        "clienteId",
        Integer,
        ForeignKey("cliente.id", ondelete="SET NULL"),
    ),
    Column(
        "situacaoId",
        Integer,
        ForeignKey("situacaoCartao.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "dataCriacao",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("dataAtribuicao", DateTime(timezone=True)),
)
Index("ix_cartao_cliente_id", cartao.c.clienteId)
Index("ix_cartao_situacao_id", cartao.c.situacaoId)

tipo_movimentacao = Table(
    "tipoMovimentacao",
    metadata,
    Column("id", Integer, Identity(start=2), primary_key=True),
    Column("tipoMovimento", String(50), nullable=False, unique=True),
)

forma_pagamento = Table(
    "formaPagamento",
    metadata,
    Column("id", Integer, Identity(start=4), primary_key=True),
    Column("formaPagamento", String(50), nullable=False, unique=True),
)

movimentacao_cartao = Table(
    "movimentacaoCartao",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column(
        "cartaoId",
        Integer,
        ForeignKey("cartao.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("valorMovimentacao", Numeric(12, 2), nullable=False),
    Column(
        "tipoMovimentoId",
        Integer,
        ForeignKey("tipoMovimentacao.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "formaPagamentoId",
        Integer,
        ForeignKey("formaPagamento.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "dataMovimento",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    CheckConstraint('"valorMovimentacao" > 0', name="valor_movimentacao_positivo"),
)
Index("ix_movimentacao_cartao_cartao_id", movimentacao_cartao.c.cartaoId)
Index("ix_movimentacao_cartao_tipo_id", movimentacao_cartao.c.tipoMovimentoId)
Index("ix_movimentacao_cartao_forma_id", movimentacao_cartao.c.formaPagamentoId)

lojas = Table(
    "lojas",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("nomeLoja", String(100), nullable=False),
    Column("setor", String(50)),
)

produtos = Table(
    "produtos",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("nomeProduto", String(100), nullable=False),
    Column("valorUnitario", Numeric(12, 2), nullable=False),
    Column(
        "lojaId",
        Integer,
        ForeignKey("lojas.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    CheckConstraint('"valorUnitario" > 0', name="valor_unitario_positivo"),
)
Index("ix_produtos_loja_id", produtos.c.lojaId)

transacoes = Table(
    "transacoes",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column(
        "cartaoId",
        Integer,
        ForeignKey("cartao.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "lojaId",
        Integer,
        ForeignKey("lojas.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column(
        "dataTransacao",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("valorTransacao", Numeric(12, 2), nullable=False),
    CheckConstraint('"valorTransacao" > 0', name="valor_transacao_positivo"),
)
Index("ix_transacoes_cartao_id", transacoes.c.cartaoId)
Index("ix_transacoes_loja_id", transacoes.c.lojaId)

transacao_itens = Table(
    "transacaoItens",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column(
        "transacaoId",
        Integer,
        ForeignKey("transacoes.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "produtoId",
        Integer,
        ForeignKey("produtos.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    Column("quantidade", Integer, nullable=False),
    Column("valorUnitario", Numeric(12, 2), nullable=False),
    CheckConstraint("quantidade > 0", name="quantidade_positiva"),
    CheckConstraint('"valorUnitario" > 0', name="valor_unitario_positivo"),
)
Index("ix_transacao_itens_transacao_id", transacao_itens.c.transacaoId)
Index("ix_transacao_itens_produto_id", transacao_itens.c.produtoId)

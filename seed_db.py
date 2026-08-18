from sqlalchemy import select

from api.database import obter_engine
from api.schema import forma_pagamento, situacao_cartao, tipo_movimentacao


DADOS_INICIAIS = (
    (
        situacao_cartao,
        (
            {"id": 1, "situacaoCartao": "Ativo"},
            {"id": 2, "situacaoCartao": "Bloqueado"},
        ),
    ),
    (
        tipo_movimentacao,
        ({"id": 1, "tipoMovimento": "Recarga"},),
    ),
    (
        forma_pagamento,
        (
            {"id": 1, "formaPagamento": "Dinheiro"},
            {"id": 2, "formaPagamento": "PIX"},
            {"id": 3, "formaPagamento": "Cartão de débito"},
        ),
    ),
)


def aplicar_seed(engine=None):
    engine = engine or obter_engine()
    with engine.begin() as conexao:
        for tabela, registros in DADOS_INICIAIS:
            for registro in registros:
                registro_id = registro["id"]
                existe = conexao.execute(
                    select(tabela.c.id).where(tabela.c.id == registro_id)
                ).scalar_one_or_none()
                if existe is None:
                    conexao.execute(tabela.insert().values(**registro))
                else:
                    valores = {chave: valor for chave, valor in registro.items() if chave != "id"}
                    conexao.execute(
                        tabela.update().where(tabela.c.id == registro_id).values(**valores)
                    )


if __name__ == "__main__":
    aplicar_seed()
    print("Dados iniciais inseridos ou atualizados.")

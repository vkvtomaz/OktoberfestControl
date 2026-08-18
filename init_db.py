from api.database import obter_engine
from api.schema import metadata


def inicializar_banco(engine=None):
    engine = engine or obter_engine()
    metadata.create_all(engine)


if __name__ == "__main__":
    inicializar_banco()
    print("Tabelas criadas ou já existentes.")

"""
banco/conexao.py
Responsável por abrir a conexão com o SQLite e criar o banco na primeira execução.
Usado por todos os arquivos de servicos/ que precisam ler ou gravar dados.
"""

import sqlite3
from pathlib import Path

# --- Caminhos dos arquivos do banco ---
# Path(__file__).parent = a própria pasta "banco/"
PASTA_BANCO = Path(__file__).parent
ARQUIVO_BANCO = PASTA_BANCO / "financeiro.db"
ARQUIVO_SCHEMA = PASTA_BANCO / "schema.sql"


def conectar():
    """
    Abre uma conexão com o banco financeiro.db.

    Retorna: sqlite3.Connection configurada para:
      - devolver linhas como dicionário (linha["nome"] em vez de linha[1]);
      - respeitar as chaves estrangeiras (não deixa apagar conta com lançamentos).

    Uso:
        con = conectar()
        try:
            con.execute("SELECT * FROM contas")
        finally:
            con.close()   # sempre fecha, mesmo se der erro
    """
    con = sqlite3.connect(ARQUIVO_BANCO)
    con.row_factory = sqlite3.Row            # permite acessar colunas pelo nome
    con.execute("PRAGMA foreign_keys = ON")  # SQLite vem com isso desligado por padrão
    return con


def inicializar_banco():
    """
    Cria as tabelas e categorias padrão, lendo o schema.sql.
    Pode ser chamada toda vez que o app inicia: não apaga dados existentes.
    """
    sql = ARQUIVO_SCHEMA.read_text(encoding="utf-8")
    con = conectar()
    try:
        con.executescript(sql)  # executa vários comandos SQL de uma vez
        _migrar(con)
        con.commit()
    finally:
        con.close()


# Colunas acrescentadas depois da primeira versão:
#   (tabela, coluna, tipo SQL, SQL para rodar UMA vez logo após criar a coluna ou None)
# "CREATE TABLE IF NOT EXISTS" não altera tabela que já existe,
# então bancos antigos (e novos) recebem essas colunas aqui.
COLUNAS_NOVAS = [
    # Etapa 3: agrupa parcelas da mesma compra
    ("transacoes", "grupo_parcela", "TEXT", None),
    # Categoria fixa (aluguel, contas mensais): conta no mês, mas fica fora do limite diário/semanal.
    # Ao criar a coluna, já marca as categorias padrão que costumam ser fixas.
    ("categorias", "fixa", "INTEGER NOT NULL DEFAULT 0",
     "UPDATE categorias SET fixa = 1 WHERE nome IN ('Moradia', 'Contas fixas')"),
    # Categoria arquivada (0): some das listas, mas o histórico de lançamentos continua
    ("categorias", "ativa", "INTEGER NOT NULL DEFAULT 1", None),
    # Orçamento DIÁRIO definido pelo usuário (categorias não fixas):
    # valor por dia + dias da semana em que vale ("0,1,2,3,4" = seg a sex)
    ("orcamentos", "valor_diario", "REAL", None),
    ("orcamentos", "dias_semana", "TEXT", None),
]


def _migrar(con):
    """Adiciona ao banco as colunas de COLUNAS_NOVAS que ainda faltam."""
    for tabela, coluna, tipo, sql_inicial in COLUNAS_NOVAS:
        # PRAGMA table_info lista as colunas atuais da tabela
        existentes = {linha["name"] for linha in con.execute(f"PRAGMA table_info({tabela})")}
        if coluna not in existentes:
            con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
            if sql_inicial:
                con.execute(sql_inicial)


def linhas_para_dicts(linhas):
    """
    Converte o resultado de uma consulta (lista de sqlite3.Row)
    em lista de dicionários comuns, que o Flask consegue transformar em JSON.
    """
    return [dict(linha) for linha in linhas]

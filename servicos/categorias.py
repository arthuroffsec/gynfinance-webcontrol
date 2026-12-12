"""
servicos/categorias.py
Leitura das categorias (Alimentação, Salário...).
Usado por rotas/api_categorias.py e pela validação de servicos/transacoes.py.
"""

from banco.conexao import conectar, linhas_para_dicts


def listar_categorias(tipo=None):
    """
    Retorna as categorias em ordem alfabética.
    tipo = 'despesa' ou 'receita' filtra; None traz todas.
    """
    sql = "SELECT * FROM categorias"
    parametros = ()
    if tipo:
        sql += " WHERE tipo = ?"
        parametros = (tipo,)
    sql += " ORDER BY nome"

    con = conectar()
    try:
        return linhas_para_dicts(con.execute(sql, parametros).fetchall())
    finally:
        con.close()


def definir_fixa(categoria_id, fixa):
    """
    Marca (fixa=True) ou desmarca uma categoria de DESPESA como fixa.
    Retorna (categoria_atualizada, None) ou (None, erro).
    """
    categoria = buscar_categoria(categoria_id)
    if not categoria:
        return None, "Categoria não encontrada."
    if categoria["tipo"] != "despesa":
        return None, "Só categorias de despesa podem ser fixas."

    con = conectar()
    try:
        con.execute("UPDATE categorias SET fixa = ? WHERE id = ?", (1 if fixa else 0, categoria_id))
        con.commit()
    finally:
        con.close()
    return buscar_categoria(categoria_id), None


def buscar_categoria(categoria_id):
    """Retorna uma categoria (dicionário) ou None se não existir."""
    con = conectar()
    try:
        linha = con.execute("SELECT * FROM categorias WHERE id = ?", (categoria_id,)).fetchone()
    finally:
        con.close()
    return dict(linha) if linha else None

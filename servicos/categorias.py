"""
servicos/categorias.py
Cadastro das categorias (Alimentação, Salário...): listar, criar, editar,
marcar como fixa e remover/arquivar.
Usado por rotas/api_categorias.py e pela validação de servicos/transacoes.py.

Remover uma categoria:
  - se ela já foi usada (lançamentos, orçamentos ou remanejamentos), ela é
    ARQUIVADA (ativa = 0): some das listas, mas o histórico continua com o nome;
  - categorias padrão (as do schema.sql) também só são arquivadas, porque o
    schema.sql as recriaria na próxima vez que o app abrisse;
  - nas outras, é apagada de vez.
Criar uma categoria com o nome de uma arquivada (mesmo tipo) reativa a antiga.
"""

import re

from banco.conexao import conectar, linhas_para_dicts
from servicos.validacao import texto_grande_demais

# Nomes inseridos pelo schema.sql (se apagados, voltariam ao reiniciar o app)
CATEGORIAS_PADRAO = {
    "Alimentação", "Transporte", "Moradia", "Saúde", "Lazer", "Educação",
    "Compras", "Contas fixas", "Outros", "Salário", "Extra",
}

COR_PADRAO = "#888888"
_FORMATO_COR = re.compile(r"^#[0-9a-fA-F]{6}$")   # "#e4572e"


def listar_categorias(tipo=None, incluir_arquivadas=False):
    """
    Retorna as categorias em ordem alfabética.
    tipo = 'despesa' ou 'receita' filtra; None traz todas.
    incluir_arquivadas = True traz também as arquivadas (campo ativa = 0).
    """
    condicoes, parametros = [], []
    if tipo:
        condicoes.append("tipo = ?")
        parametros.append(tipo)
    if not incluir_arquivadas:
        condicoes.append("ativa = 1")

    sql = "SELECT * FROM categorias"
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY nome COLLATE NOCASE"

    con = conectar()
    try:
        return linhas_para_dicts(con.execute(sql, parametros).fetchall())
    finally:
        con.close()


def buscar_categoria(categoria_id):
    """Retorna uma categoria (dicionário) ou None se não existir."""
    con = conectar()
    try:
        linha = con.execute("SELECT * FROM categorias WHERE id = ?", (categoria_id,)).fetchone()
    finally:
        con.close()
    return dict(linha) if linha else None


# =====================================================================
# Validação comum de criar/editar
# =====================================================================

def _limpar(dados, tipo):
    """
    Confere nome, cor e fixa. Retorna ({nome, cor, fixa}, None) ou (None, erro).
    tipo = tipo da categoria (fixa só vale para despesa).
    """
    nome = " ".join(str(dados.get("nome") or "").split())   # tira espaços duplicados
    if not nome:
        return None, "Informe o nome da categoria."
    erro = texto_grande_demais(nome, "nome")
    if erro:
        return None, erro

    cor = str(dados.get("cor") or COR_PADRAO).strip()
    if not _FORMATO_COR.match(cor):
        return None, "Cor inválida (use o formato #rrggbb)."

    fixa = bool(dados.get("fixa")) and tipo == "despesa"
    return {"nome": nome, "cor": cor.lower(), "fixa": 1 if fixa else 0}, None


def _nome_em_uso(con, nome, ignorar_id=None):
    """Categoria (Row) que já usa esse nome, sem diferenciar maiúsculas; ou None."""
    return con.execute(
        "SELECT * FROM categorias WHERE nome = ? COLLATE NOCASE AND id IS NOT ?",
        (nome, ignorar_id),
    ).fetchone()


# =====================================================================
# Criar / editar / fixa / remover
# =====================================================================

def criar_categoria(dados):
    """
    dados = {nome, tipo ('despesa'|'receita'), cor ('#rrggbb'), fixa (bool)}.
    Retorna (categoria, None) ou (None, erro).
    """
    tipo = dados.get("tipo")
    if tipo not in ("despesa", "receita"):
        return None, "Escolha o tipo: despesa ou receita."
    limpos, erro = _limpar(dados, tipo)
    if erro:
        return None, erro

    con = conectar()
    try:
        existente = _nome_em_uso(con, limpos["nome"])
        if existente:
            # Nome de uma categoria arquivada do mesmo tipo: reativa ela
            if not existente["ativa"] and existente["tipo"] == tipo:
                con.execute(
                    "UPDATE categorias SET ativa = 1, nome = ?, cor = ?, fixa = ? WHERE id = ?",
                    (limpos["nome"], limpos["cor"], limpos["fixa"], existente["id"]),
                )
                con.commit()
                return buscar_categoria(existente["id"]), None
            situacao = "arquivada " if not existente["ativa"] else ""
            return None, f"Já existe uma categoria {situacao}chamada '{existente['nome']}'."

        cursor = con.execute(
            "INSERT INTO categorias (nome, tipo, cor, fixa) VALUES (?, ?, ?, ?)",
            (limpos["nome"], tipo, limpos["cor"], limpos["fixa"]),
        )
        con.commit()
        novo_id = cursor.lastrowid
    finally:
        con.close()
    return buscar_categoria(novo_id), None


def editar_categoria(categoria_id, dados):
    """
    Altera nome, cor e fixa (o tipo não muda: lançamentos dependem dele).
    Retorna (categoria, None) ou (None, erro).
    """
    categoria = buscar_categoria(categoria_id)
    if not categoria:
        return None, "Categoria não encontrada."
    # Campos não enviados ficam como estão
    dados = {"nome": categoria["nome"], "cor": categoria["cor"], "fixa": categoria["fixa"], **dados}
    limpos, erro = _limpar(dados, categoria["tipo"])
    if erro:
        return None, erro

    con = conectar()
    try:
        if _nome_em_uso(con, limpos["nome"], ignorar_id=categoria_id):
            return None, f"Já existe uma categoria chamada '{limpos['nome']}'."
        con.execute(
            "UPDATE categorias SET nome = ?, cor = ?, fixa = ? WHERE id = ?",
            (limpos["nome"], limpos["cor"], limpos["fixa"], categoria_id),
        )
        con.commit()
    finally:
        con.close()
    return buscar_categoria(categoria_id), None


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


def remover_categoria(categoria_id):
    """
    Arquiva (se já foi usada ou é padrão) ou apaga a categoria.
    Retorna (mensagem, None) ou (None, erro).
    """
    categoria = buscar_categoria(categoria_id)
    if not categoria:
        return None, "Categoria não encontrada."

    con = conectar()
    try:
        usada = con.execute(
            """SELECT EXISTS (SELECT 1 FROM transacoes WHERE categoria_id = :id)
                   OR EXISTS (SELECT 1 FROM orcamentos WHERE categoria_id = :id)
                   OR EXISTS (SELECT 1 FROM remanejamentos
                              WHERE categoria_origem_id = :id OR categoria_destino_id = :id)
                   OR EXISTS (SELECT 1 FROM recorrencias WHERE categoria_id = :id)""",
            {"id": categoria_id},
        ).fetchone()[0]

        if usada or categoria["nome"] in CATEGORIAS_PADRAO:
            con.execute("UPDATE categorias SET ativa = 0 WHERE id = ?", (categoria_id,))
            # Orçamentos de meses FUTUROS deixam de valer (o mês atual e os passados ficam no histórico)
            con.execute(
                "DELETE FROM orcamentos WHERE categoria_id = ? AND mes > strftime('%Y-%m', 'now', 'localtime')",
                (categoria_id,),
            )
            mensagem = (f"'{categoria['nome']}' foi arquivada: some das listas, mas o histórico continua. "
                        "Para trazer de volta, crie uma categoria com o mesmo nome.")
        else:
            con.execute("DELETE FROM categorias WHERE id = ?", (categoria_id,))
            mensagem = f"'{categoria['nome']}' foi apagada."
        con.commit()
    finally:
        con.close()
    return mensagem, None

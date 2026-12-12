"""
servicos/transacoes.py
Regras de negócio dos LANÇAMENTOS (despesas, receitas e transferências).
Usado por rotas/api_transacoes.py.

Regras principais:
  - valor é sempre positivo; o "tipo" diz se o dinheiro entra ou sai.
  - despesa/receita precisam de categoria do mesmo tipo.
  - transferência move dinheiro entre duas contas e não tem categoria
    (ex.: pagar a fatura do cartão = transferência da conta corrente para o cartão).
  - despesa parcelada: o valor informado é o TOTAL; são criados N lançamentos,
    um por mês, ligados pelo mesmo "grupo_parcela".
"""

import calendar
import uuid
from datetime import date

from banco.conexao import conectar, linhas_para_dicts
from servicos.categorias import buscar_categoria
from servicos.validacao import data_valida, para_numero, texto_grande_demais

TIPOS_VALIDOS = ("despesa", "receita", "transferencia")
MAX_PARCELAS = 120


# ---------------------------------------------------------------------
# SQL base da listagem: traz o lançamento já com os NOMES da categoria
# e das contas (LEFT JOIN porque transferência não tem categoria).
# ---------------------------------------------------------------------
SQL_LISTAGEM = """
SELECT
    t.*,
    cat.nome AS categoria_nome,
    cat.cor  AS categoria_cor,
    c1.nome  AS conta_nome,
    c2.nome  AS conta_destino_nome
FROM transacoes t
LEFT JOIN categorias cat ON cat.id = t.categoria_id
LEFT JOIN contas c1      ON c1.id  = t.conta_id
LEFT JOIN contas c2      ON c2.id  = t.conta_destino_id
"""


# =====================================================================
# Consultas
# =====================================================================

def listar_transacoes(filtros):
    """
    Lista lançamentos aplicando os filtros recebidos (todos opcionais):
      data_inicio, data_fim  -> 'AAAA-MM-DD' (inclusive)
      tipo                   -> despesa | receita | transferencia
      categoria_id, conta_id -> números (conta_id pega origem OU destino)
      busca                  -> texto contido na descrição

    Retorna {"transacoes": [...], "totais": {...}} com os totais do que foi filtrado.
    """
    # --- Monta o WHERE peça por peça, só com os filtros preenchidos ---
    condicoes, parametros = [], []
    if filtros.get("data_inicio"):
        condicoes.append("t.data >= ?")
        parametros.append(filtros["data_inicio"])
    if filtros.get("data_fim"):
        condicoes.append("t.data <= ?")
        parametros.append(filtros["data_fim"])
    if filtros.get("tipo") in TIPOS_VALIDOS:
        condicoes.append("t.tipo = ?")
        parametros.append(filtros["tipo"])
    if filtros.get("categoria_id"):
        condicoes.append("t.categoria_id = ?")
        parametros.append(filtros["categoria_id"])
    if filtros.get("conta_id"):
        condicoes.append("(t.conta_id = ? OR t.conta_destino_id = ?)")
        parametros += [filtros["conta_id"], filtros["conta_id"]]
    if filtros.get("busca"):
        condicoes.append("t.descricao LIKE ?")
        parametros.append(f"%{filtros['busca']}%")   # % = qualquer texto antes/depois

    sql = SQL_LISTAGEM
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY t.data DESC, t.id DESC"       # mais recentes primeiro

    con = conectar()
    try:
        transacoes = linhas_para_dicts(con.execute(sql, parametros).fetchall())
    finally:
        con.close()

    # --- Totais do período filtrado (transferência não é ganho nem gasto) ---
    receitas = sum(t["valor"] for t in transacoes if t["tipo"] == "receita")
    despesas = sum(t["valor"] for t in transacoes if t["tipo"] == "despesa")
    return {
        "transacoes": transacoes,
        "totais": {
            "receitas": round(receitas, 2),
            "despesas": round(despesas, 2),
            "saldo": round(receitas - despesas, 2),
            "quantidade": len(transacoes),
        },
    }


def buscar_transacao(transacao_id):
    """Retorna um lançamento (com nomes de categoria/conta) ou None."""
    con = conectar()
    try:
        linha = con.execute(SQL_LISTAGEM + " WHERE t.id = ?", (transacao_id,)).fetchone()
    finally:
        con.close()
    return dict(linha) if linha else None


# =====================================================================
# Validação
# =====================================================================

def _conta_existe(con, conta_id):
    """True se a conta existe no banco."""
    return con.execute("SELECT 1 FROM contas WHERE id = ?", (conta_id,)).fetchone() is not None


def _validar(dados, permitir_parcelas):
    """
    Confere e limpa os dados do formulário.
    Retorna (dados_limpos, None) ou (None, "mensagem de erro").
    permitir_parcelas=False na edição (parcelas só são geradas na criação).
    """
    # --- Tipo ---
    tipo = dados.get("tipo")
    if tipo not in TIPOS_VALIDOS:
        return None, "Tipo de lançamento inválido."

    # --- Data: precisa ser uma data real no formato AAAA-MM-DD ---
    try:
        data_lanc = data_valida(dados.get("data"))
    except ValueError:
        return None, "Informe uma data válida (entre 1950 e 2100)."

    # --- Descrição ---
    descricao = (dados.get("descricao") or "").strip()
    if not descricao:
        return None, "Informe uma descrição."
    observacao = (dados.get("observacao") or "").strip() or None
    erro = texto_grande_demais(descricao, "descricao") or texto_grande_demais(observacao, "observacao")
    if erro:
        return None, erro

    # --- Valor: aceita "12,50", "12.50", "1.234,56"; precisa ser maior que zero ---
    try:
        valor = para_numero(dados.get("valor"))
    except ValueError:
        return None, "Valor precisa ser um número válido (ex.: 12,50)."
    if valor <= 0:
        return None, "Valor precisa ser maior que zero."

    # --- IDs numéricos (campos vazios viram None) ---
    def _id(campo):
        valor_campo = dados.get(campo)
        return int(valor_campo) if valor_campo not in (None, "") else None

    try:
        conta_id = _id("conta_id")
        destino_id = _id("conta_destino_id")
        categoria_id = _id("categoria_id")
        total_parcelas = _id("total_parcelas") or 1
    except ValueError:
        return None, "Conta, categoria ou parcelas inválidas."

    # --- Contas ---
    con = conectar()
    try:
        if not conta_id or not _conta_existe(con, conta_id):
            return None, "Escolha uma conta válida."

        if tipo == "transferencia":
            if not destino_id or not _conta_existe(con, destino_id):
                return None, "Escolha a conta de destino."
            if destino_id == conta_id:
                return None, "A conta de destino precisa ser diferente da de origem."
            categoria_id = None      # transferência não tem categoria
        else:
            destino_id = None        # só transferência usa conta de destino
    finally:
        con.close()

    # --- Categoria: obrigatória e do mesmo tipo (despesa com categoria de despesa) ---
    if tipo != "transferencia":
        categoria = buscar_categoria(categoria_id) if categoria_id else None
        if not categoria:
            return None, "Escolha uma categoria."
        if categoria["tipo"] != tipo:
            return None, f"A categoria '{categoria['nome']}' não é de {tipo}."

    # --- Parcelas: só despesa, só na criação ---
    if not permitir_parcelas or tipo != "despesa":
        total_parcelas = 1
    if not 1 <= total_parcelas <= MAX_PARCELAS:
        return None, f"Parcelas devem ser entre 1 e {MAX_PARCELAS}."

    return {
        "tipo": tipo,
        "data": data_lanc,
        "descricao": descricao,
        "valor": valor,
        "conta_id": conta_id,
        "conta_destino_id": destino_id,
        "categoria_id": categoria_id,
        "total_parcelas": total_parcelas,
        "observacao": observacao,
    }, None


# =====================================================================
# Parcelas
# =====================================================================

def _somar_meses(data_base, meses):
    """
    Avança 'meses' meses mantendo o dia. Se o dia não existir no mês
    de destino (ex.: 31 em fevereiro), usa o último dia daquele mês.
    Ex.: _somar_meses(date(2026, 1, 31), 1) -> 2026-02-28
    """
    mes_total = data_base.month - 1 + meses
    ano = data_base.year + mes_total // 12
    mes = mes_total % 12 + 1
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    return date(ano, mes, min(data_base.day, ultimo_dia))


def _dividir_valor(total, partes):
    """
    Divide um valor em N parcelas de centavos exatos.
    A diferença do arredondamento vai para a ÚLTIMA parcela.
    Ex.: _dividir_valor(100, 3) -> [33.33, 33.33, 33.34]
    """
    base = round(total / partes, 2)
    valores = [base] * partes
    valores[-1] = round(total - base * (partes - 1), 2)
    return valores


# =====================================================================
# Gravação
# =====================================================================

def criar_transacao(dados):
    """
    Cria um lançamento (ou N, se for despesa parcelada).
    Retorna (lista_de_lancamentos_criados, None) ou (None, erro).
    """
    limpos, erro = _validar(dados, permitir_parcelas=True)
    if erro:
        return None, erro

    total = limpos["total_parcelas"]

    # --- Monta uma linha por parcela (ou só uma, se for à vista) ---
    linhas = []
    if total == 1:
        linhas.append({**limpos, "data": limpos["data"].isoformat(),
                       "parcela_atual": None, "total_parcelas": None, "grupo_parcela": None})
    else:
        grupo = uuid.uuid4().hex   # código único que liga as parcelas
        for indice, valor_parcela in enumerate(_dividir_valor(limpos["valor"], total)):
            linhas.append({
                **limpos,
                "data": _somar_meses(limpos["data"], indice).isoformat(),
                "valor": valor_parcela,
                "parcela_atual": indice + 1,
                "total_parcelas": total,
                "grupo_parcela": grupo,
            })

    # --- Grava tudo numa única transação do banco (ou tudo, ou nada) ---
    con = conectar()
    ids = []
    try:
        for linha in linhas:
            cursor = con.execute(
                """INSERT INTO transacoes
                       (data, descricao, valor, tipo, categoria_id, conta_id, conta_destino_id,
                        parcela_atual, total_parcelas, grupo_parcela, observacao)
                   VALUES (:data, :descricao, :valor, :tipo, :categoria_id, :conta_id, :conta_destino_id,
                           :parcela_atual, :total_parcelas, :grupo_parcela, :observacao)""",
                linha,
            )
            ids.append(cursor.lastrowid)
        con.commit()
    finally:
        con.close()

    return [buscar_transacao(i) for i in ids], None


def atualizar_transacao(transacao_id, dados):
    """
    Edita UM lançamento. Se ele for parcela, só aquela parcela muda
    (número de parcelas não pode ser alterado na edição).
    Retorna (lancamento_atualizado, None) ou (None, erro).
    """
    if not buscar_transacao(transacao_id):
        return None, "Lançamento não encontrado."

    limpos, erro = _validar(dados, permitir_parcelas=False)
    if erro:
        return None, erro

    limpos["data"] = limpos["data"].isoformat()
    limpos["id"] = transacao_id
    con = conectar()
    try:
        con.execute(
            """UPDATE transacoes SET
                   data = :data, descricao = :descricao, valor = :valor, tipo = :tipo,
                   categoria_id = :categoria_id, conta_id = :conta_id,
                   conta_destino_id = :conta_destino_id, observacao = :observacao
               WHERE id = :id""",
            limpos,
        )
        con.commit()
    finally:
        con.close()
    return buscar_transacao(transacao_id), None


def excluir_transacao(transacao_id, todas_parcelas=False):
    """
    Exclui um lançamento.
    todas_parcelas=True apaga também as outras parcelas da mesma compra.
    Retorna (mensagem, None) ou (None, erro).
    """
    transacao = buscar_transacao(transacao_id)
    if not transacao:
        return None, "Lançamento não encontrado."

    con = conectar()
    try:
        if todas_parcelas and transacao["grupo_parcela"]:
            cursor = con.execute("DELETE FROM transacoes WHERE grupo_parcela = ?",
                                 (transacao["grupo_parcela"],))
            mensagem = f"{cursor.rowcount} parcela(s) excluída(s)."
        else:
            con.execute("DELETE FROM transacoes WHERE id = ?", (transacao_id,))
            mensagem = "Lançamento excluído."
        con.commit()
    finally:
        con.close()
    return mensagem, None

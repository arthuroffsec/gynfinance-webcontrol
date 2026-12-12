"""
servicos/analises.py
Análises extras da página ANÁLISES. Usado por rotas/api_analises.py
e por servicos/exportar.py. Só LÊ o banco, nunca grava.

Blocos:
  1. comparar_meses       -> mês A x mês B, por categoria (com "até o mesmo dia")
  2. medias_por_categoria -> total, média por mês/dia, ticket médio, x orçamento
  3. historico_categorias -> tabela categoria x mês
  4. maiores_lancamentos / gastos_por_descricao -> top gastos

Só DESPESAS entram nas análises por categoria (transferência não é gasto).
"""

import calendar
from collections import defaultdict
from datetime import date

from banco.conexao import conectar, linhas_para_dicts
from servicos.orcamento import calcular_orcamento, mes_anterior


def _consultar(sql, parametros):
    """Executa uma consulta e devolve a lista de dicionários."""
    con = conectar()
    try:
        return linhas_para_dicts(con.execute(sql, parametros).fetchall())
    finally:
        con.close()


def _meses_entre(inicio, fim):
    """Lista 'AAAA-MM' de todos os meses entre duas datas 'AAAA-MM-DD' (inclusive)."""
    meses = []
    ano, mes = int(inicio[:4]), int(inicio[5:7])
    while f"{ano}-{mes:02d}" <= fim[:7]:
        meses.append(f"{ano}-{mes:02d}")
        mes += 1
        if mes == 13:
            ano, mes = ano + 1, 1
    return meses


def _dias_no_mes(mes):
    """'2026-02' -> 28"""
    return calendar.monthrange(int(mes[:4]), int(mes[5:]))[1]


def _despesas_por_categoria(inicio, fim):
    """
    Total, quantidade de despesas por categoria entre duas datas (inclusive).
    Retorna {categoria_id: {"total", "qtd"}}.
    """
    linhas = _consultar(
        """SELECT categoria_id, SUM(valor) AS total, COUNT(*) AS qtd
           FROM transacoes
           WHERE tipo = 'despesa' AND data BETWEEN ? AND ?
           GROUP BY categoria_id""",
        (inicio, fim),
    )
    return {l["categoria_id"]: l for l in linhas}


def _categorias_despesa():
    """Todas as categorias de despesa: {id: {nome, cor, fixa}}."""
    linhas = _consultar(
        "SELECT id, nome, cor, fixa FROM categorias WHERE tipo = 'despesa' ORDER BY nome", ()
    )
    return {l["id"]: l for l in linhas}


# =====================================================================
# 1. Comparação mês a mês
# =====================================================================

def comparar_meses(mes_a, mes_b=None, ate_dia=None):
    """
    Compara dois meses ('AAAA-MM'). mes_b padrão = mês anterior ao mes_a.

    ate_dia: se informado, os DOIS meses são cortados nesse dia
    (ex.: hoje é dia 12 -> compara 1 a 12/dez com 1 a 12/nov). Assim a comparação
    é justa no mês atual, que ainda não acabou. Em mês mais curto (fevereiro),
    o corte é o último dia dele.

    Retorna:
      {mes_a, mes_b, ate_dia,
       totais: {receitas: {a, b, diferenca, variacao}, despesas: {...}, saldo: {...}},
       categorias: [{categoria_id, nome, cor, fixa, a, b, diferenca, variacao}, ...]}
    variacao = % de mudança de B para A (None quando B é zero: não dá para dividir).
    """
    mes_b = mes_b or mes_anterior(mes_a)

    # --- Intervalo de datas de cada mês (cortado no ate_dia, se houver) ---
    def intervalo(mes):
        ultimo = _dias_no_mes(mes)
        if ate_dia:
            ultimo = min(ate_dia, ultimo)
        return f"{mes}-01", f"{mes}-{ultimo:02d}"

    ini_a, fim_a = intervalo(mes_a)
    ini_b, fim_b = intervalo(mes_b)

    def comparar(a, b):
        """Monta {a, b, diferenca, variacao} para um par de valores."""
        return {
            "a": round(a, 2),
            "b": round(b, 2),
            "diferenca": round(a - b, 2),
            "variacao": round((a - b) / b * 100, 1) if b else None,
        }

    # --- Totais de receitas e despesas dos dois meses ---
    def totais(inicio, fim):
        return _consultar(
            """SELECT COALESCE(SUM(CASE WHEN tipo = 'receita' THEN valor END), 0) AS receitas,
                      COALESCE(SUM(CASE WHEN tipo = 'despesa' THEN valor END), 0) AS despesas
               FROM transacoes WHERE data BETWEEN ? AND ?""",
            (inicio, fim),
        )[0]

    ta, tb = totais(ini_a, fim_a), totais(ini_b, fim_b)

    # --- Por categoria: só as que tiveram gasto em pelo menos um dos meses ---
    cats = _categorias_despesa()
    gastos_a = _despesas_por_categoria(ini_a, fim_a)
    gastos_b = _despesas_por_categoria(ini_b, fim_b)
    categorias = []
    for cid in set(gastos_a) | set(gastos_b):
        info = cats.get(cid, {"nome": "Sem categoria", "cor": None, "fixa": 0})
        a = gastos_a.get(cid, {}).get("total", 0)
        b = gastos_b.get(cid, {}).get("total", 0)
        categorias.append({
            "categoria_id": cid,
            "nome": info["nome"],
            "cor": info["cor"],
            "fixa": bool(info["fixa"]),
            **comparar(a, b),
        })
    # Maiores primeiro (pelo maior valor entre os dois meses)
    categorias.sort(key=lambda c: max(c["a"], c["b"]), reverse=True)

    return {
        "mes_a": mes_a,
        "mes_b": mes_b,
        "ate_dia": ate_dia,
        "periodo_a": [ini_a, fim_a],
        "periodo_b": [ini_b, fim_b],
        "totais": {
            "receitas": comparar(ta["receitas"], tb["receitas"]),
            "despesas": comparar(ta["despesas"], tb["despesas"]),
            "saldo": comparar(ta["receitas"] - ta["despesas"], tb["receitas"] - tb["despesas"]),
        },
        "categorias": categorias,
    }


# =====================================================================
# 2. Média por categoria
# =====================================================================

def _meses_equivalentes(inicio, fim):
    """
    Quantos "meses" o período representa, contando cada mês pela fração
    de dias cobertos. Ex.: 01/10 a 12/12 = out (1) + nov (1) + dez (12/31) = 2,39.
    Assim a média por mês não fica puxada para baixo pelo mês atual pela metade.
    """
    total = 0.0
    for mes in _meses_entre(inicio, fim):
        dias = _dias_no_mes(mes)
        primeiro = max(date.fromisoformat(inicio), date.fromisoformat(f"{mes}-01"))
        ultimo = min(date.fromisoformat(fim), date.fromisoformat(f"{mes}-{dias:02d}"))
        total += ((ultimo - primeiro).days + 1) / dias
    return total


def medias_por_categoria(inicio, fim, hoje=None):
    """
    Para cada categoria de despesa com gasto no período:
      total, lancamentos, ticket_medio (valor médio de cada lançamento),
      media_mes, media_dia, orcamento (planejado no mês atual) e
      situacao: 'acima' | 'dentro' | None (sem orçamento) comparando média x orçamento.

    Só conta lançamentos ATÉ HOJE (parcelas futuras ainda não aconteceram),
    para a média não ficar inflada.
    """
    hoje = hoje or date.today()
    fim_real = min(fim, hoje.isoformat())
    if fim_real < inicio:     # período todo no futuro: nada para medir
        return {"inicio": inicio, "fim": fim_real, "dias": 0, "meses": 0, "categorias": []}

    dias = (date.fromisoformat(fim_real) - date.fromisoformat(inicio)).days + 1
    meses = _meses_equivalentes(inicio, fim_real)
    # Categorias FIXAS (aluguel...) são pagas uma vez por mês: o mês atual já
    # tem o aluguel inteiro mesmo no dia 12. Por isso dividem por meses INTEIROS
    # (ex.: jul a dez = 6), senão a média passaria do valor do aluguel.
    meses_inteiros = len(_meses_entre(inicio, fim_real))

    # --- Orçamento planejado de cada categoria no mês atual (para comparar) ---
    orc = calcular_orcamento(hoje.strftime("%Y-%m"), hoje=hoje)
    orcamento = {c["categoria_id"]: c["efetivo"] for c in orc["categorias"] if c["tem_orcamento"]}

    cats = _categorias_despesa()
    resultado = []
    for cid, g in _despesas_por_categoria(inicio, fim_real).items():
        info = cats.get(cid, {"nome": "Sem categoria", "cor": None, "fixa": 0})
        media_mes = g["total"] / (meses_inteiros if info["fixa"] else meses)
        limite = orcamento.get(cid)
        resultado.append({
            "categoria_id": cid,
            "nome": info["nome"],
            "cor": info["cor"],
            "fixa": bool(info["fixa"]),
            "total": round(g["total"], 2),
            "lancamentos": g["qtd"],
            "ticket_medio": round(g["total"] / g["qtd"], 2),
            "media_mes": round(media_mes, 2),
            "media_dia": round(g["total"] / dias, 2),
            "orcamento": limite,
            # tolerância de meio centavo, igual ao resto do sistema
            "situacao": None if not limite else ("acima" if media_mes > limite + 0.005 else "dentro"),
        })
    resultado.sort(key=lambda c: c["total"], reverse=True)

    return {
        "inicio": inicio,
        "fim": fim_real,
        "dias": dias,
        "meses": round(meses, 2),
        "categorias": resultado,
    }


# =====================================================================
# 3. Histórico: categoria x mês
# =====================================================================

def historico_categorias(inicio, fim, hoje=None):
    """
    Tabela com uma linha por categoria e uma coluna por mês do período.
    Retorna:
      {meses: [{mes, situacao: 'passado'|'atual'|'futuro'}],
       categorias: [{categoria_id, nome, cor, fixa, valores: [..por mês..], total, maximo}],
       totais: [..total de cada mês..]}
    Parcelas já lançadas para meses futuros aparecem (são compromissos assumidos).
    """
    hoje = hoje or date.today()
    mes_hoje = hoje.strftime("%Y-%m")
    meses = _meses_entre(inicio, fim)
    posicao = {m: i for i, m in enumerate(meses)}

    linhas = _consultar(
        """SELECT categoria_id, substr(data, 1, 7) AS mes, SUM(valor) AS total
           FROM transacoes
           WHERE tipo = 'despesa' AND data BETWEEN ? AND ?
           GROUP BY categoria_id, mes""",
        (inicio, fim),
    )

    # --- Espalha cada soma na coluna do mês certo ---
    valores = defaultdict(lambda: [0.0] * len(meses))
    for l in linhas:
        valores[l["categoria_id"]][posicao[l["mes"]]] += l["total"]

    cats = _categorias_despesa()
    categorias = []
    for cid, lista in valores.items():
        info = cats.get(cid, {"nome": "Sem categoria", "cor": None, "fixa": 0})
        categorias.append({
            "categoria_id": cid,
            "nome": info["nome"],
            "cor": info["cor"],
            "fixa": bool(info["fixa"]),
            "valores": [round(v, 2) for v in lista],
            "total": round(sum(lista), 2),
            "maximo": round(max(lista), 2),   # usado para a intensidade da cor da linha
        })
    categorias.sort(key=lambda c: c["total"], reverse=True)

    return {
        "meses": [
            {"mes": m, "situacao": "atual" if m == mes_hoje else ("passado" if m < mes_hoje else "futuro")}
            for m in meses
        ],
        "categorias": categorias,
        "totais": [round(sum(c["valores"][i] for c in categorias), 2) for i in range(len(meses))],
    }


# =====================================================================
# 4. Top gastos
# =====================================================================

def maiores_lancamentos(inicio, fim, limite=10):
    """As 'limite' maiores despesas do período, da maior para a menor."""
    return _consultar(
        """SELECT t.id, t.data, t.descricao, t.valor, t.parcela_atual, t.total_parcelas,
                  cat.nome AS categoria_nome, cat.cor AS categoria_cor, c.nome AS conta_nome
           FROM transacoes t
           LEFT JOIN categorias cat ON cat.id = t.categoria_id
           LEFT JOIN contas c ON c.id = t.conta_id
           WHERE t.tipo = 'despesa' AND t.data BETWEEN ? AND ?
           ORDER BY t.valor DESC, t.data DESC
           LIMIT ?""",
        (inicio, fim, limite),
    )


def gastos_por_descricao(inicio, fim, limite=10):
    """
    "Onde mais gasto": junta despesas com a MESMA descrição (ignorando
    maiúsculas/minúsculas e espaços nas pontas) e soma.
    Ex.: 23x "Mercado" = R$ 312,40 (média R$ 13,58 por vez).

    Retorna [{descricao, vezes, total, media, categoria, ultima_data}, ...] do maior total para o menor.
    O agrupamento é feito em Python (casefold) porque o lower() do SQLite
    não entende acentos ("AÇAÍ" e "açaí" ficariam separados).
    """
    linhas = _consultar(
        """SELECT t.data, t.descricao, t.valor, cat.nome AS categoria
           FROM transacoes t
           LEFT JOIN categorias cat ON cat.id = t.categoria_id
           WHERE t.tipo = 'despesa' AND t.data BETWEEN ? AND ?
           ORDER BY t.data DESC""",
        (inicio, fim),
    )

    grupos = {}
    for l in linhas:
        chave = " ".join(l["descricao"].split()).casefold()   # normaliza espaços e caixa
        g = grupos.setdefault(chave, {
            "descricao": l["descricao"].strip(),    # nome do lançamento mais recente
            "vezes": 0, "total": 0.0, "categorias": set(), "ultima_data": l["data"],
        })
        g["vezes"] += 1
        g["total"] += l["valor"]
        g["categorias"].add(l["categoria"] or "Sem categoria")

    resultado = []
    for g in grupos.values():
        resultado.append({
            "descricao": g["descricao"],
            "vezes": g["vezes"],
            "total": round(g["total"], 2),
            "media": round(g["total"] / g["vezes"], 2),
            # Se a mesma descrição foi usada em categorias diferentes, mostra "várias"
            "categoria": next(iter(g["categorias"])) if len(g["categorias"]) == 1 else "várias",
            "ultima_data": g["ultima_data"],
        })
    resultado.sort(key=lambda g: g["total"], reverse=True)
    return resultado[:limite]


# =====================================================================
# Página inteira (uma chamada da API)
# =====================================================================

def analises(inicio, fim, limite=10):
    """Junta os blocos 2, 3 e 4 para o período (a comparação tem filtro próprio)."""
    return {
        "inicio": inicio,
        "fim": fim,
        "medias": medias_por_categoria(inicio, fim),
        "historico": historico_categorias(inicio, fim),
        "maiores": maiores_lancamentos(inicio, fim, limite),
        "por_descricao": gastos_por_descricao(inicio, fim, limite),
    }

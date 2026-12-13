"""
servicos/relatorios.py
Agregações (somas, agrupamentos) para o PAINEL e o CALENDÁRIO.
Usado por rotas/api_relatorios.py. Só LÊ o banco, nunca grava.

As funções do painel recebem um período: inicio e fim 'AAAA-MM-DD' (inclusive).
Transferências não entram em receitas nem despesas (é dinheiro mudando de conta).

"Hoje" é SEMPRE a data real do momento da consulta (date.today()):
amanhã o sistema já sabe que é outro dia, sem precisar configurar nada.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from banco.conexao import conectar, linhas_para_dicts
from servicos.orcamento import _info_mes, calcular_orcamento, orcado_no_dia


def _consultar(sql, parametros):
    """Executa uma consulta e devolve a lista de dicionários."""
    con = conectar()
    try:
        return linhas_para_dicts(con.execute(sql, parametros).fetchall())
    finally:
        con.close()


# =====================================================================
# Blocos do painel
# =====================================================================

def resumo(inicio, fim):
    """
    Totais do período: receitas, despesas, saldo, quantidade de lançamentos
    e média de gasto por dia (dividindo só pelos dias já vividos, até hoje).
    """
    linha = _consultar(
        """SELECT
               COALESCE(SUM(CASE WHEN tipo = 'receita' THEN valor END), 0) AS receitas,
               COALESCE(SUM(CASE WHEN tipo = 'despesa' THEN valor END), 0) AS despesas,
               COUNT(*) AS quantidade
           FROM transacoes
           WHERE data BETWEEN ? AND ?""",
        (inicio, fim),
    )[0]

    # --- Dias considerados para a média: do início até hoje (ou até o fim, se já passou) ---
    d_inicio = date.fromisoformat(inicio)
    d_fim = min(date.fromisoformat(fim), date.today())
    dias = max((d_fim - d_inicio).days + 1, 1)

    return {
        "receitas": round(linha["receitas"], 2),
        "despesas": round(linha["despesas"], 2),
        "saldo": round(linha["receitas"] - linha["despesas"], 2),
        "quantidade": linha["quantidade"],
        "media_diaria": round(linha["despesas"] / dias, 2),
        "dias": dias,
    }


def _recuar_meses(dia, meses):
    """
    Mesma data 'meses' meses antes. Fim de mês vira fim de mês
    (30/11 recuado 1 -> 31/10) e dia que não existe encolhe (31/03 -> 28/02).
    """
    ultimo_dia = dia.day == monthrange(dia.year, dia.month)[1]
    ano, mes0 = divmod(dia.year * 12 + dia.month - 1 - meses, 12)
    dias_no_mes = monthrange(ano, mes0 + 1)[1]
    return date(ano, mes0 + 1, dias_no_mes if ultimo_dia else min(dia.day, dias_no_mes))


def _periodo_anterior(inicio, fim):
    """
    Período de comparação para o "▲ 12% vs período anterior" dos cards.
    Compara trechos JUSTOS: se o período ainda não acabou, conta só até hoje.
      - começa no dia 1 (este mês, últimos 3 meses, este ano...): recua o mesmo
        número de meses. Ex.: 01/12 a 13/12 (hoje)  ->  01/11 a 13/11
      - senão (últimos 30 dias, personalizado): o mesmo número de dias logo antes.
    Devolve (inicio, fim) em 'AAAA-MM-DD', ou None se o período é todo no futuro.
    """
    d_inicio, d_fim = date.fromisoformat(inicio), date.fromisoformat(fim)
    fim_real = min(d_fim, date.today())
    if fim_real < d_inicio:
        return None
    if d_inicio.day == 1:
        meses = (d_fim.year - d_inicio.year) * 12 + d_fim.month - d_inicio.month + 1
        ant_inicio, ant_fim = _recuar_meses(d_inicio, meses), _recuar_meses(fim_real, meses)
    else:
        dias = (fim_real - d_inicio).days + 1
        ant_fim = d_inicio - timedelta(days=1)
        ant_inicio = ant_fim - timedelta(days=dias - 1)
    return ant_inicio.isoformat(), ant_fim.isoformat()


def gastos_por_categoria(inicio, fim):
    """
    Total de despesas por categoria no período, do maior para o menor,
    com o percentual de cada uma sobre o total.
    """
    linhas = _consultar(
        """SELECT cat.id AS categoria_id, cat.nome, cat.cor, SUM(t.valor) AS total
           FROM transacoes t
           JOIN categorias cat ON cat.id = t.categoria_id
           WHERE t.tipo = 'despesa' AND t.data BETWEEN ? AND ?
           GROUP BY cat.id
           ORDER BY total DESC""",
        (inicio, fim),
    )
    soma = sum(l["total"] for l in linhas) or 1   # evita divisão por zero
    for l in linhas:
        l["total"] = round(l["total"], 2)
        l["percentual"] = round(l["total"] / soma * 100, 1)
    return linhas


def evolucao_diaria(inicio, fim):
    """
    Uma linha por DIA do período (inclusive dias sem lançamento, com zero):
      {data, receitas, despesas, despesas_acumuladas,
       despesas_variaveis, variaveis_acumuladas}
    "variáveis" = despesas de categorias que NÃO são fixas (sem aluguel, contas mensais).
    Usado no gráfico de linha quando o período cabe num mês.
    """
    # --- Somas por dia que têm lançamento ---
    por_dia = {
        l["data"]: l for l in _consultar(
            """SELECT t.data,
                      COALESCE(SUM(CASE WHEN t.tipo = 'receita' THEN t.valor END), 0) AS receitas,
                      COALESCE(SUM(CASE WHEN t.tipo = 'despesa' THEN t.valor END), 0) AS despesas,
                      COALESCE(SUM(CASE WHEN t.tipo = 'despesa' AND cat.fixa = 0 THEN t.valor END), 0)
                          AS despesas_variaveis
               FROM transacoes t
               LEFT JOIN categorias cat ON cat.id = t.categoria_id
               WHERE t.data BETWEEN ? AND ?
               GROUP BY t.data""",
            (inicio, fim),
        )
    }

    # --- Preenche todos os dias do período, acumulando as despesas ---
    resultado, acumulado, acumulado_var = [], 0.0, 0.0
    vazio = {"receitas": 0, "despesas": 0, "despesas_variaveis": 0}
    dia, ultimo = date.fromisoformat(inicio), date.fromisoformat(fim)
    while dia <= ultimo:
        chave = dia.isoformat()
        linha = por_dia.get(chave, vazio)
        acumulado += linha["despesas"]
        acumulado_var += linha["despesas_variaveis"]
        resultado.append({
            "data": chave,
            "receitas": round(linha["receitas"], 2),
            "despesas": round(linha["despesas"], 2),
            "despesas_acumuladas": round(acumulado, 2),
            "despesas_variaveis": round(linha["despesas_variaveis"], 2),
            "variaveis_acumuladas": round(acumulado_var, 2),
        })
        dia += timedelta(days=1)
    return resultado


def evolucao_mensal(inicio, fim):
    """
    Uma linha por MÊS do período (meses sem lançamento aparecem com zero):
      {mes: 'AAAA-MM', receitas, despesas, saldo}
    Usado no gráfico de colunas quando o período tem mais de um mês.
    """
    # substr(data, 1, 7) pega o "AAAA-MM" de "AAAA-MM-DD"
    por_mes = {
        l["mes"]: l for l in _consultar(
            """SELECT substr(data, 1, 7) AS mes,
                      COALESCE(SUM(CASE WHEN tipo = 'receita' THEN valor END), 0) AS receitas,
                      COALESCE(SUM(CASE WHEN tipo = 'despesa' THEN valor END), 0) AS despesas
               FROM transacoes
               WHERE data BETWEEN ? AND ?
               GROUP BY mes""",
            (inicio, fim),
        )
    }

    # --- Percorre mês a mês, do início ao fim ---
    resultado = []
    ano, mes = int(inicio[:4]), int(inicio[5:7])
    while f"{ano}-{mes:02d}" <= fim[:7]:
        chave = f"{ano}-{mes:02d}"
        linha = por_mes.get(chave, {"receitas": 0, "despesas": 0})
        resultado.append({
            "mes": chave,
            "receitas": round(linha["receitas"], 2),
            "despesas": round(linha["despesas"], 2),
            "saldo": round(linha["receitas"] - linha["despesas"], 2),
        })
        mes += 1
        if mes == 13:
            ano, mes = ano + 1, 1
    return resultado


def maiores_gastos(inicio, fim, limite=5):
    """As 'limite' maiores despesas do período (para a lista "Maiores gastos")."""
    return _consultar(
        """SELECT t.data, t.descricao, t.valor, cat.nome AS categoria_nome, cat.cor AS categoria_cor
           FROM transacoes t
           LEFT JOIN categorias cat ON cat.id = t.categoria_id
           WHERE t.tipo = 'despesa' AND t.data BETWEEN ? AND ?
           ORDER BY t.valor DESC, t.data DESC
           LIMIT ?""",
        (inicio, fim, limite),
    )


# =====================================================================
# Painel completo (uma única chamada da API)
# =====================================================================

def painel(inicio, fim):
    """
    Junta todos os blocos do painel para o período.

    - mesmo_mes: True quando início e fim estão no mesmo mês. Nesse caso o
      gráfico de evolução é DIÁRIO (com a linha ideal do orçamento);
      senão, é MENSAL (receitas x despesas).
    - orcamento: orçamento do mês em que o período TERMINA.
    - hoje: orçado x gasto de hoje no mês atual, sempre (independe do filtro).
    - resumo_anterior: os mesmos totais no período de comparação
      (ver _periodo_anterior), para a variação "▲ 12%" dos cards. None se não há.
    """
    mesmo_mes = inicio[:7] == fim[:7]
    orc = calcular_orcamento(fim[:7])
    orc_hoje = calcular_orcamento(date.today().strftime("%Y-%m"))
    anterior = _periodo_anterior(inicio, fim)

    return {
        "inicio": inicio,
        "fim": fim,
        "mesmo_mes": mesmo_mes,
        "resumo": resumo(inicio, fim),
        "resumo_anterior": resumo(*anterior) if anterior else None,
        "categorias": gastos_por_categoria(inicio, fim),
        "evolucao_diaria": evolucao_diaria(inicio, fim) if mesmo_mes else None,
        "evolucao_mensal": None if mesmo_mes else evolucao_mensal(inicio, fim),
        "maiores_gastos": maiores_gastos(inicio, fim),
        # Do orçamento, só o que o painel usa
        "orcamento": {
            "mes": orc["mes"],
            "dias_no_mes": orc["dias_no_mes"],
            "total": orc["total"],
            "categorias": [c for c in orc["categorias"] if c["tem_orcamento"] or c["gasto"]],
            "avisos": orc["avisos"],
            "orcado_por_dia": orc["orcado_por_dia"],
        },
        # "Hoje" do mês atual: soma do que VOCÊ orçou para hoje x o que gastou
        # (só categorias diárias; não há cálculo automático de sobras)
        "hoje": {
            "mes": orc_hoje["mes"],
            "tem_orcamento_diario": orc_hoje["total"]["modo_diario"],
            "orcado_hoje": orc_hoje["total"]["orcado_hoje"],
            "gasto_hoje": orc_hoje["total"]["gasto_hoje"],
            "saldo_hoje": orc_hoje["total"]["saldo_hoje"],
            "restante_mes": orc_hoje["total"]["restante"],
        },
    }


# =====================================================================
# Calendário do mês
# =====================================================================

def calendario(mes, hoje=None):
    """
    Monta o calendário de um mês ('AAAA-MM'): uma entrada por dia, sem
    julgar o dia (não existe mais "sobrou"/"passou" automático). Cada dia traz:
      despesas, receitas   -> o que foi lançado naquele dia
      orcado_dia           -> soma do valor diário das categorias diárias que
                              valem naquele dia da semana (o que VOCÊ definiu)
      gasto_no_orcado      -> parte das despesas do dia feita nessas categorias diárias
      saldo_mes_no_dia     -> quanto restava do orçamento do mês ao fim daquele dia
                              (orçamento do mês - gasto acumulado até o dia,
                              só categorias com orçamento)
      categorias           -> o mesmo, por categoria (só as com orçamento ou gasto no dia)

    hoje = data de referência (padrão: a data real de agora).
    """
    hoje = hoje or date.today()
    orc = calcular_orcamento(mes, hoje=hoje)
    info = _info_mes(mes, hoje)
    n = info["dias_no_mes"]
    cats = orc["categorias"]
    por_id = {c["categoria_id"]: c for c in cats}

    # --- Lançamentos do mês somados por dia, tipo e categoria ---
    linhas = _consultar(
        """SELECT CAST(substr(data, 9, 2) AS INTEGER) AS dia, tipo, categoria_id,
                  SUM(valor) AS total, COUNT(*) AS qtd
           FROM transacoes
           WHERE data BETWEEN ? AND ? AND tipo IN ('despesa', 'receita')
           GROUP BY dia, tipo, categoria_id""",
        (info["inicio"], info["fim"]),
    )
    dias = defaultdict(lambda: {"despesas": 0.0, "receitas": 0.0, "qtd": 0, "por_cat": defaultdict(float)})
    for l in linhas:
        d = dias[l["dia"]]
        d["qtd"] += l["qtd"]
        if l["tipo"] == "receita":
            d["receitas"] += l["total"]
        else:
            d["despesas"] += l["total"]
            d["por_cat"][l["categoria_id"]] += l["total"]

    # --- Dia "de hoje" dentro deste mês ---
    if info["situacao"] == "atual":
        ultimo_dia_vivido = hoje.day
    elif info["situacao"] == "passado":
        ultimo_dia_vivido = n
    else:
        ultimo_dia_vivido = 0

    com_orc = [c for c in cats if c["tem_orcamento"]]
    efetivo_total = sum(c["efetivo"] for c in com_orc)
    acumulado = defaultdict(float)   # gasto acumulado por categoria até o dia
    resultado = []
    for dia in range(1, n + 1):
        d = dias[dia]
        data_dia = date(int(mes[:4]), int(mes[5:]), dia)
        for cid, valor in d["por_cat"].items():
            acumulado[cid] += valor

        # --- Detalhe por categoria ---
        detalhe = []
        for c in cats:
            cid = c["categoria_id"]
            gasto_dia = d["por_cat"].get(cid, 0.0)
            orcado = (orcado_no_dia(c["diario"], c["dias_semana"], info, dia)
                      if c["modo_diario"] else None)
            if not (c["tem_orcamento"] or gasto_dia):
                continue
            detalhe.append({
                "categoria_id": cid, "nome": c["nome"], "cor": c["cor"],
                "fixa": c["fixa"], "modo_diario": c["modo_diario"],
                "orcado_dia": round(orcado, 2) if orcado is not None else None,
                "gasto_dia": round(gasto_dia, 2),
                "restante_mes_no_dia": round(c["efetivo"] - acumulado[cid], 2) if c["tem_orcamento"] else None,
            })

        gasto_no_orcado = sum((d["por_cat"].get(c["categoria_id"], 0.0) for c in cats if c["modo_diario"]), 0.0)
        gasto_acumulado_orc = sum(acumulado[c["categoria_id"]] for c in com_orc)
        resultado.append({
            "dia": dia,
            "data": data_dia.isoformat(),
            "dia_semana": data_dia.weekday(),   # 0 = segunda ... 6 = domingo
            "despesas": round(d["despesas"], 2),
            "receitas": round(d["receitas"], 2),
            "lancamentos": d["qtd"],
            "orcado_dia": orc["orcado_por_dia"][dia - 1],
            "gasto_no_orcado": round(gasto_no_orcado, 2),
            "saldo_mes_no_dia": round(efetivo_total - gasto_acumulado_orc, 2) if com_orc else None,
            "futuro": dia > ultimo_dia_vivido,
            "eh_hoje": data_dia == hoje,
            "categorias": detalhe,
        })

    # --- Resumo do mês (até hoje) ---
    vividos = [r for r in resultado if not r["futuro"]]
    total_despesas = sum(r["despesas"] for r in vividos)
    mais_caro = max(vividos, key=lambda r: r["despesas"], default=None)
    ultimo = vividos[-1] if vividos else None

    return {
        "mes": mes,
        "hoje": hoje.isoformat(),
        "situacao": info["situacao"],
        "tem_orcamento": bool(com_orc),
        "tem_orcamento_diario": orc["total"]["modo_diario"],
        "dias": resultado,
        "resumo": {
            "despesas": round(total_despesas, 2),
            "dias_vividos": len(vividos),
            # Média por dia: divide só pelos dias que já passaram (incluindo hoje)
            "media_diaria": round(total_despesas / len(vividos), 2) if vividos else 0,
            "dia_mais_caro": mais_caro if mais_caro and mais_caro["despesas"] > 0 else None,
            "orcamento_mes": round(efetivo_total, 2),
            # Saldo do mês no último dia vivido (hoje, no mês atual)
            "saldo_mes": ultimo["saldo_mes_no_dia"] if ultimo else (round(efetivo_total, 2) if com_orc else None),
        },
    }

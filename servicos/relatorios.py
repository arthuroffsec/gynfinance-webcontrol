"""
servicos/relatorios.py
Agregações (somas, agrupamentos) para o PAINEL e o CALENDÁRIO.
Usado por rotas/api_relatorios.py. Só LÊ o banco, nunca grava.

As funções do painel recebem um período: inicio e fim 'AAAA-MM-DD' (inclusive).
Transferências não entram em receitas nem despesas (é dinheiro mudando de conta).

"Hoje" é SEMPRE a data real do momento da consulta (date.today()):
amanhã o sistema já sabe que é outro dia, sem precisar configurar nada.
"""

from collections import defaultdict
from datetime import date, timedelta

from banco.conexao import conectar, linhas_para_dicts
from servicos.orcamento import _info_mes, _limite_hoje, calcular_orcamento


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
    - hoje: o "pode gastar hoje" do mês atual, sempre (independe do filtro).
    """
    mesmo_mes = inicio[:7] == fim[:7]
    orc = calcular_orcamento(fim[:7])
    orc_hoje = calcular_orcamento(date.today().strftime("%Y-%m"))

    return {
        "inicio": inicio,
        "fim": fim,
        "mesmo_mes": mesmo_mes,
        "resumo": resumo(inicio, fim),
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
        },
        "hoje": {
            "mes": orc_hoje["mes"],
            "tem_orcamento": bool(orc_hoje["total"]["efetivo"]),
            "ainda_pode_hoje": orc_hoje["total"]["ainda_pode_hoje"],
            "limite_hoje": orc_hoje["total"]["limite_hoje"],
            "gasto_hoje": orc_hoje["total"]["gasto_hoje"],
            "modo": orc_hoje["modo"],
        },
    }


# =====================================================================
# Calendário do mês
# =====================================================================

def calendario(mes, hoje=None):
    """
    Monta o calendário de um mês ('AAAA-MM'): uma entrada por dia com o que
    foi gasto e se o dia ficou dentro do limite diário.

    Como cada dia é classificado (só gastos VARIÁVEIS com orçamento contam,
    igual ao "pode gastar hoje"; categorias fixas aparecem à parte):
      - dia que já passou: limite calculado com o que tinha sido gasto ATÉ
        aquele dia (o que se sabia naquele dia), no modo de redistribuição atual;
      - hoje: o mesmo limite mostrado na tela de Orçamento;
      - dias futuros: sem classificação (só mostram lançamentos já agendados).
      status: 'ok' (gastou e ficou dentro), 'sem_gasto', 'estourou',
              'futuro' ou None (mês sem orçamento variável).

    hoje = data de referência (padrão: a data real de agora).
    """
    hoje = hoje or date.today()
    orc = calcular_orcamento(mes, hoje=hoje)
    info = _info_mes(mes, hoje)
    n = info["dias_no_mes"]
    efetivo_var = orc["total"]["efetivo_variavel"]

    # --- Quais categorias entram no limite diário (variáveis com orçamento) e quais são fixas ---
    entram_no_limite = {c["categoria_id"] for c in orc["categorias"] if c["tem_orcamento"] and not c["fixa"]}
    fixas = {c["categoria_id"] for c in orc["categorias"] if c["fixa"]}

    # --- Lançamentos do mês somados por dia e categoria ---
    linhas = _consultar(
        """SELECT CAST(substr(data, 9, 2) AS INTEGER) AS dia, tipo, categoria_id,
                  SUM(valor) AS total, COUNT(*) AS qtd
           FROM transacoes
           WHERE data BETWEEN ? AND ? AND tipo IN ('despesa', 'receita')
           GROUP BY dia, tipo, categoria_id""",
        (info["inicio"], info["fim"]),
    )

    # Acumula por dia: total de despesas, parte fixa, parte que conta no limite, receitas
    dias = defaultdict(lambda: {"despesas": 0.0, "fixas": 0.0, "no_limite": 0.0, "receitas": 0.0, "qtd": 0})
    for l in linhas:
        d = dias[l["dia"]]
        d["qtd"] += l["qtd"]
        if l["tipo"] == "receita":
            d["receitas"] += l["total"]
            continue
        d["despesas"] += l["total"]
        if l["categoria_id"] in fixas:
            d["fixas"] += l["total"]
        if l["categoria_id"] in entram_no_limite:
            d["no_limite"] += l["total"]

    gastos_no_limite = {dia: v["no_limite"] for dia, v in dias.items() if v["no_limite"]}

    # --- Dia "de hoje" dentro deste mês (None se o mês é passado/futuro) ---
    if info["situacao"] == "atual":
        ultimo_dia_vivido = hoje.day
    elif info["situacao"] == "passado":
        ultimo_dia_vivido = n
    else:
        ultimo_dia_vivido = 0

    resultado = []
    for dia in range(1, n + 1):
        d = dias[dia]
        data_dia = date(int(mes[:4]), int(mes[5:]), dia)
        limite = None
        status = None

        if dia > ultimo_dia_vivido:
            status = "futuro"
        elif efetivo_var > 0:
            if info["situacao"] == "atual" and dia == hoje.day:
                # Hoje: exatamente o mesmo número da tela de Orçamento
                limite = orc["total"]["limite_hoje"]
            else:
                # Dia passado: recalcula "como se fosse aquele dia", só com gastos até ele
                info_dia = _info_mes(mes, data_dia)
                ate_o_dia = {k: v for k, v in gastos_no_limite.items() if k <= dia}
                limite = round(_limite_hoje(orc["modo"], efetivo_var, ate_o_dia, info_dia), 2)

            if d["no_limite"] > limite + 0.005:
                status = "estourou"
            elif d["no_limite"] > 0:
                status = "ok"
            else:
                status = "sem_gasto"

        resultado.append({
            "dia": dia,
            "data": data_dia.isoformat(),
            "dia_semana": data_dia.weekday(),   # 0 = segunda ... 6 = domingo
            "despesas": round(d["despesas"], 2),
            "despesas_fixas": round(d["fixas"], 2),
            "despesas_no_limite": round(d["no_limite"], 2),
            "receitas": round(d["receitas"], 2),
            "lancamentos": d["qtd"],
            "limite": limite,
            "saldo_do_dia": round(limite - d["no_limite"], 2) if limite is not None else None,
            "status": status,
            "eh_hoje": data_dia == hoje,
        })

    # --- Resumo do mês (até hoje) ---
    vividos = [r for r in resultado if r["dia"] <= ultimo_dia_vivido]
    total_despesas = sum(r["despesas"] for r in vividos)
    total_sem_fixas = sum(r["despesas"] - r["despesas_fixas"] for r in vividos)
    mais_caro = max(vividos, key=lambda r: r["despesas"], default=None)

    return {
        "mes": mes,
        "hoje": hoje.isoformat(),
        "situacao": info["situacao"],
        "modo": orc["modo"],
        "tem_orcamento_variavel": efetivo_var > 0,
        "dias": resultado,
        "resumo": {
            "despesas": round(total_despesas, 2),
            "dias_vividos": len(vividos),
            # Média por dia: divide só pelos dias que já passaram (incluindo hoje)
            "media_diaria": round(total_despesas / len(vividos), 2) if vividos else 0,
            # Média sem as categorias fixas (o "dia a dia" de verdade)
            "media_diaria_variavel": round(total_sem_fixas / len(vividos), 2) if vividos else 0,
            "dias_ok": sum(1 for r in vividos if r["status"] in ("ok", "sem_gasto")),
            "dias_estourados": sum(1 for r in vividos if r["status"] == "estourou"),
            "dia_mais_caro": mais_caro if mais_caro and mais_caro["despesas"] > 0 else None,
            "limite_hoje": orc["total"]["limite_hoje"],
            "ainda_pode_hoje": orc["total"]["ainda_pode_hoje"],
        },
    }

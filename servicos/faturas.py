"""
servicos/faturas.py
FATURAS DO CARTÃO DE CRÉDITO separadas pelo ciclo (dia de fechamento).
Usado por servicos/contas.py (resumo no card da conta) e rotas/api_contas.py
(lista de faturas com os lançamentos).

Regras:
  - Cada fatura FECHA no dia de fechamento. Ela tem as compras feitas desde o
    fechamento anterior (inclusive) até o dia ANTERIOR ao fechamento.
    Compra feita NO dia do fechamento já vai para a fatura seguinte
    (é por isso que o "melhor dia de compra" é o próprio dia de fechamento).
    Ex.: fecha dia 4 -> fatura que fecha em 04/01 = compras de 04/12 a 03/01.
  - Dia que não existe no mês (ex.: 31 em fevereiro) vira o último dia do mês.
  - Vencimento: se o dia de vencimento é depois do fechamento, vence no mesmo
    mês; se não, no mês seguinte. Ex.: fecha 4, vence 11 -> 04/01 e 11/01.
  - Parcelas: cada parcela tem a data de um mês depois da outra, então cai
    sozinha na fatura certa (1/3 nesta, 2/3 na próxima...).
  - Estorno (receita no cartão) desconta da fatura em que caiu.
  - PAGAMENTO = transferência de uma conta para o cartão. Os pagamentos quitam
    as faturas da mais antiga para a mais nova; o que sobrar vira crédito
    para as próximas.
  - O total devido e o limite disponível continuam como antes (tudo que foi
    comprado, inclusive parcelas futuras, menos tudo que foi pago), igual
    ao banco faz com o limite.

Situação de cada fatura:
  futura    -> ainda não começou (só tem parcelas futuras)
  aberta    -> é o ciclo de hoje: ainda recebe compras
  fechada   -> fechou, tem valor a pagar e ainda não venceu
  atrasada  -> passou do vencimento e ainda falta pagar
  paga      -> fechou e foi toda paga (ou ficou zerada)
"""

import calendar
from datetime import date, timedelta

from banco.conexao import conectar, linhas_para_dicts

NOMES_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


# =====================================================================
# Datas do ciclo
# =====================================================================

def _dia_no_mes(ano, mes, dia):
    """date(ano, mes, dia), usando o último dia do mês se 'dia' não existir nele."""
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1]))


def _mes_seguinte(ano, mes):
    return (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def _mes_anterior(ano, mes):
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def fechamento_da_compra(data_compra, dia_fechamento):
    """
    Data em que fecha a fatura onde a compra entra.
    Ex.: fecha dia 4: compra 03/12 -> 04/12 | compra 04/12 -> 04/01
    """
    neste_mes = _dia_no_mes(data_compra.year, data_compra.month, dia_fechamento)
    if data_compra < neste_mes:
        return neste_mes
    ano, mes = _mes_seguinte(data_compra.year, data_compra.month)
    return _dia_no_mes(ano, mes, dia_fechamento)


def fechamento_anterior(fechamento, dia_fechamento):
    """Fechamento da fatura anterior (= 1º dia de compras desta fatura)."""
    ano, mes = _mes_anterior(fechamento.year, fechamento.month)
    return _dia_no_mes(ano, mes, dia_fechamento)


def vencimento_da_fatura(fechamento, dia_vencimento):
    """Vencimento da fatura que fecha em 'fechamento' (None se o dia não foi informado)."""
    if not dia_vencimento:
        return None
    if dia_vencimento > fechamento.day:
        return _dia_no_mes(fechamento.year, fechamento.month, dia_vencimento)
    ano, mes = _mes_seguinte(fechamento.year, fechamento.month)
    return _dia_no_mes(ano, mes, dia_vencimento)


def nome_fatura(fechamento, vencimento):
    """Nome curto da fatura pelo mês do vencimento (ou do fechamento): 'jan/27'."""
    referencia = vencimento or fechamento
    return f"{NOMES_MESES[referencia.month - 1]}/{str(referencia.year)[2:]}"


# =====================================================================
# Montagem das faturas
# =====================================================================

def _movimentos(con, cartao_id):
    """Tudo que mexe no cartão, do mais antigo para o mais novo."""
    return linhas_para_dicts(con.execute(
        """SELECT t.id, t.data, t.descricao, t.valor, t.tipo, t.conta_id, t.conta_destino_id,
                  t.parcela_atual, t.total_parcelas,
                  cat.nome AS categoria_nome, cat.cor AS categoria_cor,
                  c1.nome AS conta_nome
           FROM transacoes t
           LEFT JOIN categorias cat ON cat.id = t.categoria_id
           LEFT JOIN contas c1      ON c1.id  = t.conta_id
           WHERE t.conta_id = ? OR t.conta_destino_id = ?
           ORDER BY t.data, t.id""",
        (cartao_id, cartao_id),
    ).fetchall())


def montar_faturas(cartao, hoje=None, con=None):
    """
    Lista de faturas do cartão (da mais antiga para a mais nova).
    cartao: dicionário da conta (precisa de id, tipo, dia_fechamento, dia_vencimento).
    Devolve (faturas, credito):
      faturas: [{fechamento, vencimento, inicio, nome, compras, estornos, total,
                 pago, restante, situacao, lancamentos, pagamentos}]
      credito: pagamento que sobrou depois de quitar tudo (saldo a seu favor)
    Cartão sem dia de fechamento devolve ([], 0).
    """
    hoje = hoje or date.today()
    dia_f = cartao.get("dia_fechamento")
    if cartao.get("tipo") != "credito" or not dia_f:
        return [], 0.0

    abriu_aqui = con is None
    con = con or conectar()
    try:
        movimentos = _movimentos(con, cartao["id"])
    finally:
        if abriu_aqui:
            con.close()

    # --- 1. Separa compras/estornos por fatura e junta os pagamentos ---
    por_fechamento = {}
    pagamentos = []
    for mov in movimentos:
        entra_no_cartao = mov["tipo"] == "transferencia" and mov["conta_destino_id"] == cartao["id"]
        if entra_no_cartao:
            pagamentos.append(mov)
            continue
        fech = fechamento_da_compra(date.fromisoformat(mov["data"]), dia_f)
        fatura = por_fechamento.setdefault(fech, {"compras": 0.0, "estornos": 0.0, "lancamentos": []})
        if mov["tipo"] == "receita":          # estorno / cashback no cartão
            fatura["estornos"] += mov["valor"]
        else:                                  # despesa (ou transferência saindo do cartão)
            fatura["compras"] += mov["valor"]
        fatura["lancamentos"].append(mov)

    # A fatura de hoje sempre aparece, mesmo vazia
    por_fechamento.setdefault(fechamento_da_compra(hoje, dia_f),
                              {"compras": 0.0, "estornos": 0.0, "lancamentos": []})

    # --- 2. Monta as faturas em ordem ---
    faturas = []
    for fech in sorted(por_fechamento):
        dados = por_fechamento[fech]
        venc = vencimento_da_fatura(fech, cartao.get("dia_vencimento"))
        faturas.append({
            "fechamento": fech,
            "vencimento": venc,
            "inicio": fechamento_anterior(fech, dia_f),
            "nome": nome_fatura(fech, venc),
            "compras": round(dados["compras"], 2),
            "estornos": round(dados["estornos"], 2),
            "total": round(dados["compras"] - dados["estornos"], 2),
            "pago": 0.0,
            "lancamentos": dados["lancamentos"],
            "pagamentos": [],
        })

    # --- 3. Pagamentos quitam da mais antiga para a mais nova ---
    # Fatura negativa (mais estorno que compra) também vira crédito.
    disponivel = sum(p["valor"] for p in pagamentos) + sum(-f["total"] for f in faturas if f["total"] < 0)
    for fatura in faturas:
        if fatura["total"] <= 0:
            continue
        usado = min(fatura["total"], disponivel)
        fatura["pago"] = round(usado, 2)
        disponivel -= usado
    credito = round(max(disponivel, 0.0), 2)

    # Cada pagamento aparece na fatura em cujo período ele foi feito (só para consulta)
    for pag in pagamentos:
        fech = fechamento_da_compra(date.fromisoformat(pag["data"]), dia_f)
        alvo = next((f for f in faturas if f["fechamento"] == fech), None)
        if alvo:
            alvo["pagamentos"].append(pag)

    # --- 4. Situação de cada uma ---
    for fatura in faturas:
        fatura["restante"] = round(max(fatura["total"] - fatura["pago"], 0.0), 2)
        if hoje < fatura["inicio"]:
            situacao = "futura"
        elif hoje < fatura["fechamento"]:
            situacao = "aberta"
        elif fatura["restante"] < 0.005:
            situacao = "paga"
        elif fatura["vencimento"] and hoje > fatura["vencimento"]:
            situacao = "atrasada"
        else:
            situacao = "fechada"
        fatura["situacao"] = situacao
    return faturas, credito


def _para_json(fatura, com_lancamentos=True):
    """Converte as datas em texto para o JSON."""
    saida = {**fatura}
    for campo in ("fechamento", "vencimento", "inicio"):
        saida[campo] = fatura[campo].isoformat() if fatura[campo] else None
    # Último dia de compras = véspera do fechamento
    saida["ultimo_dia_compras"] = (fatura["fechamento"] - timedelta(days=1)).isoformat()
    if not com_lancamentos:
        saida.pop("lancamentos")
        saida.pop("pagamentos")
    return saida


# =====================================================================
# Resumo para o card do cartão e lista completa
# =====================================================================

def resumo_cartao(cartao, hoje=None, con=None):
    """
    O que aparece no card da tela Contas:
      atual:     fatura aberta (ciclo de hoje)
      a_pagar:   fatura fechada mais antiga que ainda tem valor a pagar (ou None)
      atrasado:  soma do que falta pagar das faturas vencidas
      futuras:   soma das faturas futuras (parcelas que ainda vão cair)
      melhor_dia: dia de fechamento (compra nesse dia só é cobrada na fatura seguinte)
      credito:   pagamento a mais (saldo a favor)
    Cartão sem dia de fechamento devolve None.
    """
    hoje = hoje or date.today()
    faturas, credito = montar_faturas(cartao, hoje, con)
    if not faturas:
        return None

    atual = next(f for f in faturas if f["situacao"] == "aberta")
    pendentes = [f for f in faturas if f["situacao"] in ("fechada", "atrasada")]
    return {
        "atual": _para_json(atual, com_lancamentos=False),
        "a_pagar": _para_json(pendentes[0], com_lancamentos=False) if pendentes else None,
        "ultima_fechada": next((_para_json(f, com_lancamentos=False) for f in reversed(faturas)
                                if f["situacao"] in ("fechada", "atrasada", "paga")), None),
        "atrasado": round(sum(f["restante"] for f in faturas if f["situacao"] == "atrasada"), 2),
        "a_pagar_total": round(sum(f["restante"] for f in pendentes), 2),
        "futuras": round(sum(f["restante"] for f in faturas if f["situacao"] == "futura"), 2),
        "melhor_dia": cartao["dia_fechamento"],
        "credito": credito,
        "sem_vencimento": not cartao.get("dia_vencimento"),
    }


def listar_faturas(cartao, hoje=None):
    """Todas as faturas do cartão, da mais nova para a mais antiga, com os lançamentos."""
    faturas, credito = montar_faturas(cartao, hoje)
    return {
        "faturas": [_para_json(f) for f in reversed(faturas)],
        "credito": credito,
    }

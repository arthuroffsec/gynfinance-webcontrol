"""
servicos/orcamento.py
Regras do ORÇAMENTO mensal por categoria. Usado por rotas/api_orcamento.py
(e, nas próximas etapas, pelo painel e pelo calendário).

---------------------------------------------------------------------------
CONCEITOS
---------------------------------------------------------------------------
  planejado   = valor digitado na tela para a categoria no mês
  efetivo     = planejado + remanejamentos recebidos - remanejamentos enviados
  diário      = efetivo ÷ dias do mês                     (300 ÷ 30 = 10)
  semana      = segunda a domingo, cortada no início/fim do mês
  orç. semana = diário × dias daquela semana dentro do mês (cheia = 70)
  restante    = efetivo - gasto no mês

---------------------------------------------------------------------------
"QUANTO POSSO GASTAR HOJE" — depende do modo de redistribuição
(configuração 'modo_redistribuicao', escolhida na tela de orçamento)
---------------------------------------------------------------------------
  proximo_dia : a sobra/excesso dos dias anteriores vai TODA para hoje.
                limite_hoje = diário × (dia de hoje) - gasto antes de hoje
                Ex.: diário 10. Dia 1 gastou 5 -> dia 2 pode 15.
                     Dia 1 gastou 15 -> dia 2 pode 5.

  semana      : a sobra/excesso é dividida entre os dias que faltam NA SEMANA.
                O saldo das semanas anteriores entra na semana atual.

  mes         : a sobra/excesso é dividida entre os dias que faltam NO MÊS.
                limite_hoje = (efetivo - gasto dos outros dias) ÷ dias restantes
                (inclui lançamentos já agendados para depois no mês, como parcelas)

  Nos três modos: ainda_pode_hoje = limite_hoje - gasto de hoje
  Valor NEGATIVO = negativado (gastou mais do que devia).
  Os três modos fecham o mês no mesmo valor: só muda COMO a diferença é espalhada.

---------------------------------------------------------------------------
AVISOS (negativado)
---------------------------------------------------------------------------
  dia    -> ainda_pode_hoje < 0
  semana -> gasto da semana atual > orçamento da semana
  mes    -> gasto do mês > efetivo  (também vale para categoria sem orçamento com gasto)
  Para cobrir um aviso de mês, use um REMANEJAMENTO de outra categoria com saldo.

---------------------------------------------------------------------------
CATEGORIAS FIXAS (aluguel, contas mensais)
---------------------------------------------------------------------------
  Contam no orçamento do MÊS (gasto, restante, aviso de mês estourado),
  mas NÃO têm limite diário/semanal e ficam FORA do "pode gastar hoje" total.
  Motivo: pagar R$1.100 de aluguel num dia não é "gastar demais naquele dia".
"""

import calendar
from collections import defaultdict
from datetime import date

from banco.conexao import conectar, linhas_para_dicts
from servicos import configuracoes

# Barra de uso: abaixo de 80% = ok, até 100% = atenção, acima = estourou
LIMITE_ATENCAO = 0.80


# =====================================================================
# Datas do mês
# =====================================================================

def mes_valido(mes):
    """True se o texto está no formato 'AAAA-MM' com mês de 1 a 12."""
    try:
        ano, numero = mes.split("-")
        return len(ano) == 4 and 1 <= int(numero) <= 12 and int(ano) > 0
    except (ValueError, AttributeError):
        return False


def mes_anterior(mes):
    """'2026-01' -> '2025-12'"""
    ano, numero = (int(p) for p in mes.split("-"))
    return f"{ano - 1}-12" if numero == 1 else f"{ano}-{numero - 1:02d}"


def _info_mes(mes, hoje):
    """
    Recebe mes = 'AAAA-MM' e a data de hoje. Retorna um dicionário com:
      inicio, fim       -> 'AAAA-MM-DD' do 1º e último dia
      dias_no_mes       -> 28 a 31
      situacao          -> 'atual' | 'passado' | 'futuro'
      dia_hoje          -> número do dia de hoje (só no mês atual)
      dias_restantes    -> contando hoje (atual); 0 (passado); todos (futuro)
      semana_inicio/fim -> dias (números) da semana seg-dom de hoje, cortada no mês
    """
    ano, numero_mes = (int(p) for p in mes.split("-"))
    dias_no_mes = calendar.monthrange(ano, numero_mes)[1]
    inicio = date(ano, numero_mes, 1)
    fim = date(ano, numero_mes, dias_no_mes)

    info = {
        "inicio": inicio.isoformat(),
        "fim": fim.isoformat(),
        "dias_no_mes": dias_no_mes,
        "dia_hoje": None,
        "semana_inicio": None,
        "semana_fim": None,
    }

    if hoje < inicio:
        info.update(situacao="futuro", dias_restantes=dias_no_mes)
    elif hoje > fim:
        info.update(situacao="passado", dias_restantes=0)
    else:
        # --- Semana de hoje: weekday() = 0 na segunda ... 6 no domingo ---
        segunda = hoje.day - hoje.weekday()
        info.update(
            situacao="atual",
            dia_hoje=hoje.day,
            dias_restantes=dias_no_mes - hoje.day + 1,
            semana_inicio=max(1, segunda),               # não começa antes do dia 1
            semana_fim=min(dias_no_mes, segunda + 6),    # não passa do fim do mês
        )
    return info


# =====================================================================
# Cálculo de UMA linha (uma categoria ou o total)
# =====================================================================

def _status(gasto, efetivo, fixa=False):
    """
    Classifica o uso do orçamento: 'ok', 'atencao', 'estourou' ou 'sem_orcamento'.
    Categoria fixa não tem 'atencao': pagar 100% do aluguel é o esperado.
    """
    if not efetivo:
        return "sem_orcamento" if gasto == 0 else "estourou"
    uso = gasto / efetivo
    if uso > 1.00005:   # tolerância de arredondamento
        return "estourou"
    if fixa:
        return "ok"
    return "atencao" if uso >= LIMITE_ATENCAO else "ok"


def _soma(gastos_por_dia, de=1, ate=31, exceto=None):
    """Soma os gastos dos dias entre 'de' e 'ate' (inclusive), pulando o dia 'exceto'."""
    return sum(v for dia, v in gastos_por_dia.items() if de <= dia <= ate and dia != exceto)


def _limite_hoje(modo, efetivo, gastos_por_dia, info):
    """
    Calcula o limite de gasto de HOJE conforme o modo de redistribuição.
    Ver a explicação de cada modo no topo deste arquivo.
    """
    n = info["dias_no_mes"]
    t = info["dia_hoje"]
    diario = efetivo / n

    if modo == "proximo_dia":
        # Tudo que sobrou/passou nos dias anteriores cai em hoje
        return diario * t - _soma(gastos_por_dia, ate=t - 1)

    if modo == "semana":
        ini, fim = info["semana_inicio"], info["semana_fim"]
        # Saldo das semanas anteriores (positivo = economizou) entra nesta semana
        saldo_anterior = diario * (ini - 1) - _soma(gastos_por_dia, ate=ini - 1)
        orcamento_semana = diario * (fim - ini + 1) + saldo_anterior
        gasto_outros_dias_semana = _soma(gastos_por_dia, de=ini, ate=fim, exceto=t)
        return (orcamento_semana - gasto_outros_dias_semana) / (fim - t + 1)

    # modo "mes": divide o que sobra entre os dias restantes do mês
    gasto_outros_dias = _soma(gastos_por_dia, ate=n, exceto=t)
    return (efetivo - gasto_outros_dias) / info["dias_restantes"]


def _calcular_linha(efetivo, gastos_por_dia, info, modo, fixa=False):
    """
    Faz todas as contas de uma categoria (ou do total).
      efetivo        -> orçamento do mês já com remanejamentos (pode ser 0)
      gastos_por_dia -> {dia_do_mes: valor gasto}
      fixa           -> True para categoria fixa: só as contas do MÊS
                        (sem diário, semana, "pode hoje" nem avisos de dia/semana)
    Retorna um dicionário com os valores calculados e a lista de avisos.
    """
    n = info["dias_no_mes"]
    diario = efetivo / n
    gasto = sum(gastos_por_dia.values())
    restante = efetivo - gasto

    linha = {
        "efetivo": round(efetivo, 2),
        "diario": round(diario, 2),
        "semanal": round(diario * 7, 2),        # semana cheia (7 dias)
        "gasto": round(gasto, 2),
        "restante": round(restante, 2),
        "percentual": round(gasto / efetivo * 100, 1) if efetivo else None,
        "status": _status(gasto, efetivo, fixa),
        "gasto_hoje": 0.0,
        "limite_hoje": None,
        "ainda_pode_hoje": None,
        "semana_orcamento": None,
        "semana_gasto": None,
        "semana_saldo": None,
        "avisos": [],
    }

    # --- Aviso de mês: vale para mês atual e passado ---
    # (guardado à parte e colocado no FIM da lista: a ordem fica dia, semana, mês)
    aviso_mes = None
    if info["situacao"] != "futuro" and restante < -0.005:   # meio centavo de tolerância
        aviso_mes = {"nivel": "mes", "excesso": round(-restante, 2)}

    # --- Categoria fixa: para aqui, só com as contas do mês ---
    if fixa:
        linha.update(diario=None, semanal=None)
        if aviso_mes:
            linha["avisos"].append(aviso_mes)
        return linha

    if info["situacao"] != "atual":
        if info["situacao"] == "futuro" and efetivo:
            linha["limite_hoje"] = linha["diario"]   # mês não começou: diário "cheio"
        if aviso_mes:
            linha["avisos"].append(aviso_mes)
        return linha

    # ===== Daqui para baixo: só no mês atual =====
    t = info["dia_hoje"]
    ini, fim = info["semana_inicio"], info["semana_fim"]
    gasto_hoje = gastos_por_dia.get(t, 0)

    # --- Semana atual: orçamento "puro" (sem sobras) x gasto ---
    semana_orc = diario * (fim - ini + 1)
    semana_gasto = _soma(gastos_por_dia, de=ini, ate=fim)
    linha.update(
        gasto_hoje=round(gasto_hoje, 2),
        semana_orcamento=round(semana_orc, 2),
        semana_gasto=round(semana_gasto, 2),
        semana_saldo=round(semana_orc - semana_gasto, 2),
    )

    if efetivo or gasto:
        limite = _limite_hoje(modo, efetivo, gastos_por_dia, info)
        ainda_pode = limite - gasto_hoje
        linha["limite_hoje"] = round(limite, 2)
        linha["ainda_pode_hoje"] = round(ainda_pode, 2)

        # --- Avisos de dia e semana ---
        if ainda_pode < -0.005:   # tolerância de meio centavo por causa de arredondamento
            linha["avisos"].append({"nivel": "dia", "excesso": round(-ainda_pode, 2)})
        if semana_gasto - semana_orc > 0.005:
            linha["avisos"].append({"nivel": "semana", "excesso": round(semana_gasto - semana_orc, 2)})

    if aviso_mes:
        linha["avisos"].append(aviso_mes)
    return linha


# =====================================================================
# Orçamento completo do mês
# =====================================================================

def calcular_orcamento(mes, hoje=None, modo=None):
    """
    Monta o orçamento do mês: uma linha por categoria de despesa + o total.
      hoje -> data de referência (padrão: hoje de verdade; os testes passam outra)
      modo -> modo de redistribuição (padrão: o salvo nas configurações)

    Retorna:
      {
        "mes", "hoje", "modo", ...info do mês...,
        "categorias": [ {categoria_id, nome, cor, planejado, recebido, enviado,
                         efetivo, diario, gasto, restante, limite_hoje,
                         ainda_pode_hoje, semana_*, avisos, ...}, ... ],
        "total": {...mesmos cálculos somando categorias com orçamento...},
        "gasto_sem_orcamento": despesas em categorias sem orçamento,
        "avisos": lista plana de todos os avisos (para mostrar no topo),
        "remanejamentos": histórico de remanejamentos do mês
      }
    """
    hoje = hoje or date.today()
    modo = modo or configuracoes.obter("modo_redistribuicao")
    info = _info_mes(mes, hoje)

    con = conectar()
    try:
        # --- Categorias de despesa + valor planejado do mês ---
        categorias = linhas_para_dicts(con.execute(
            """SELECT cat.id AS categoria_id, cat.nome, cat.cor, cat.fixa,
                      COALESCE(o.valor_mensal, 0) AS planejado
               FROM categorias cat
               LEFT JOIN orcamentos o ON o.categoria_id = cat.id AND o.mes = ?
               WHERE cat.tipo = 'despesa'
               ORDER BY cat.nome""",
            (mes,),
        ).fetchall())

        # --- Gasto por categoria e por dia do mês ---
        # substr(data, 9, 2) pega o "DD" de "AAAA-MM-DD"
        gastos = defaultdict(dict)   # {categoria_id: {dia: valor}}
        for l in con.execute(
            """SELECT categoria_id, CAST(substr(data, 9, 2) AS INTEGER) AS dia, SUM(valor) AS total
               FROM transacoes
               WHERE tipo = 'despesa' AND data BETWEEN ? AND ?
               GROUP BY categoria_id, dia""",
            (info["inicio"], info["fim"]),
        ):
            gastos[l["categoria_id"]][l["dia"]] = l["total"]

        remanejamentos = listar_remanejamentos(mes, con)
    finally:
        con.close()

    # --- Quanto cada categoria recebeu/enviou em remanejamentos ---
    recebido, enviado = defaultdict(float), defaultdict(float)
    for r in remanejamentos:
        recebido[r["categoria_destino_id"]] += r["valor"]
        enviado[r["categoria_origem_id"]] += r["valor"]

    # --- Calcula cada categoria ---
    resultado = []
    for c in categorias:
        cid = c["categoria_id"]
        efetivo = c["planejado"] + recebido[cid] - enviado[cid]
        linha = _calcular_linha(efetivo, gastos[cid], info, modo, fixa=bool(c["fixa"]))
        resultado.append({
            "categoria_id": cid, "nome": c["nome"], "cor": c["cor"],
            "fixa": bool(c["fixa"]),
            "planejado": round(c["planejado"], 2),
            "recebido": round(recebido[cid], 2),
            "enviado": round(enviado[cid], 2),
            "tem_orcamento": efetivo > 0 or c["planejado"] > 0,
            **linha,
        })

    # --- Total ---
    # Contas do MÊS: todas as categorias com orçamento (fixas e variáveis).
    # Contas do DIA/SEMANA ("pode hoje"): só as VARIÁVEIS, porque um aluguel
    # pago num dia não é "gasto a mais naquele dia".
    com_orc = [c for c in resultado if c["tem_orcamento"]]
    variaveis = [c for c in com_orc if not c["fixa"]]

    def _juntar_gastos(lista):
        """Soma, dia a dia, os gastos das categorias da lista."""
        soma = defaultdict(float)
        for c in lista:
            for dia, valor in gastos[c["categoria_id"]].items():
                soma[dia] += valor
        return soma

    total = _calcular_linha(sum(c["efetivo"] for c in com_orc), _juntar_gastos(com_orc), info, modo, fixa=True)
    total_variavel = _calcular_linha(sum(c["efetivo"] for c in variaveis), _juntar_gastos(variaveis), info, modo)
    # Copia para o total os campos diários/semanais calculados só com as variáveis
    for campo in ("diario", "semanal", "gasto_hoje", "limite_hoje", "ainda_pode_hoje",
                  "semana_orcamento", "semana_gasto", "semana_saldo"):
        total[campo] = total_variavel[campo]
    # (fixa=True acima só serviu para pular as contas diárias; o status do total segue a regra normal)
    total["status"] = _status(total["gasto"], total["efetivo"])
    total["efetivo_variavel"] = total_variavel["efetivo"]
    total["efetivo_fixo"] = round(total["efetivo"] - total_variavel["efetivo"], 2)
    total["planejado"] = round(sum(c["planejado"] for c in com_orc), 2)

    # --- Lista única de avisos, com o nome da categoria ---
    avisos = [
        {"categoria_id": c["categoria_id"], "categoria": c["nome"],
         "sem_orcamento": not c["tem_orcamento"], **aviso}
        for c in resultado for aviso in c["avisos"]
    ]

    return {
        "mes": mes,
        "hoje": hoje.isoformat(),
        "modo": modo,
        **info,
        "categorias": resultado,
        "total": total,
        "gasto_sem_orcamento": round(sum(c["gasto"] for c in resultado if not c["tem_orcamento"]), 2),
        "avisos": avisos,
        "remanejamentos": remanejamentos,
    }


def avisos_da_categoria(categoria_id, data_iso):
    """
    Avisos de UMA categoria no mês da data informada.
    Usado logo depois de lançar uma despesa, para avisar se estourou.
    """
    orc = calcular_orcamento(data_iso[:7])
    return [a for a in orc["avisos"] if a["categoria_id"] == categoria_id]


# =====================================================================
# Gravação do orçamento planejado
# =====================================================================

def salvar_orcamento(mes, valores):
    """
    Grava os valores PLANEJADOS de várias categorias de uma vez.
    valores = {categoria_id: valor}. Valor vazio ou 0 REMOVE o orçamento da categoria.
    Retorna (quantidade_salva, None) ou (None, erro).
    """
    if not mes_valido(mes):
        return None, "Mês inválido (use AAAA-MM)."
    if not isinstance(valores, dict):
        return None, "Formato de valores inválido."

    # --- Valida tudo ANTES de gravar qualquer coisa ---
    limpos = {}
    for categoria_id, valor in valores.items():
        try:
            cat_id = int(categoria_id)
            numero = 0.0 if valor in (None, "") else round(float(str(valor).replace(",", ".")), 2)
        except ValueError:
            return None, "Os valores do orçamento precisam ser números."
        if numero < 0:
            return None, "O orçamento não pode ser negativo."
        limpos[cat_id] = numero

    con = conectar()
    try:
        validas = {l[0] for l in con.execute("SELECT id FROM categorias WHERE tipo = 'despesa'")}
        if not set(limpos) <= validas:
            return None, "Categoria inválida no orçamento."

        salvos = 0
        for cat_id, numero in limpos.items():
            if numero == 0:
                con.execute("DELETE FROM orcamentos WHERE categoria_id = ? AND mes = ?", (cat_id, mes))
            else:
                # "UPSERT": insere; se já existir (categoria+mês), só atualiza o valor
                con.execute(
                    """INSERT INTO orcamentos (categoria_id, mes, valor_mensal) VALUES (?, ?, ?)
                       ON CONFLICT (categoria_id, mes) DO UPDATE SET valor_mensal = excluded.valor_mensal""",
                    (cat_id, mes, numero),
                )
                salvos += 1
        con.commit()
    finally:
        con.close()
    return salvos, None


def copiar_mes_anterior(mes):
    """
    Copia o orçamento PLANEJADO do mês anterior para 'mes'
    (remanejamentos não são copiados: valem só para o mês em que foram feitos).
    Só preenche categorias que ainda NÃO têm orçamento em 'mes'.
    Retorna (quantidade_copiada, None) ou (None, erro).
    """
    if not mes_valido(mes):
        return None, "Mês inválido (use AAAA-MM)."

    con = conectar()
    try:
        cursor = con.execute(
            """INSERT OR IGNORE INTO orcamentos (categoria_id, mes, valor_mensal)
               SELECT categoria_id, ?, valor_mensal FROM orcamentos WHERE mes = ?""",
            (mes, mes_anterior(mes)),
        )
        con.commit()
        copiados = cursor.rowcount
    finally:
        con.close()

    if copiados == 0:
        return None, "Nada para copiar: o mês anterior não tem orçamento (ou este mês já está preenchido)."
    return copiados, None


# =====================================================================
# Remanejamentos (mover orçamento entre categorias)
# =====================================================================

def listar_remanejamentos(mes, con=None):
    """Lista os remanejamentos do mês, com os nomes das categorias."""
    propria = con is None
    con = con or conectar()
    try:
        return linhas_para_dicts(con.execute(
            """SELECT r.*, o.nome AS origem_nome, d.nome AS destino_nome
               FROM remanejamentos r
               JOIN categorias o ON o.id = r.categoria_origem_id
               JOIN categorias d ON d.id = r.categoria_destino_id
               WHERE r.mes = ?
               ORDER BY r.id DESC""",
            (mes,),
        ).fetchall())
    finally:
        if propria:
            con.close()


def remanejar(dados):
    """
    Move 'valor' do orçamento da categoria de origem para a de destino, no mês.
    Regras:
      - origem e destino diferentes, ambas de despesa;
      - a origem precisa ter SALDO (restante) suficiente: não dá para
        tirar de uma categoria mais do que ela ainda tem.
    Retorna (mensagem, None) ou (None, erro).
    """
    mes = dados.get("mes")
    if not mes_valido(mes):
        return None, "Mês inválido (use AAAA-MM)."

    # --- Converte os campos ---
    try:
        origem = int(dados.get("categoria_origem_id"))
        destino = int(dados.get("categoria_destino_id"))
        valor = round(float(str(dados.get("valor")).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return None, "Escolha as duas categorias e informe um valor numérico."
    if valor <= 0:
        return None, "O valor precisa ser maior que zero."
    if origem == destino:
        return None, "Origem e destino precisam ser categorias diferentes."

    # --- Confere o saldo da origem usando o próprio cálculo do orçamento ---
    orc = calcular_orcamento(mes)
    por_id = {c["categoria_id"]: c for c in orc["categorias"]}
    if origem not in por_id or destino not in por_id:
        return None, "Categoria inválida (use categorias de despesa)."
    disponivel = max(por_id[origem]["restante"], 0)
    if valor > disponivel + 0.005:
        valor_br = f"{disponivel:.2f}".replace(".", ",")   # 20.5 -> "20,50"
        return None, f"'{por_id[origem]['nome']}' só tem R$ {valor_br} disponível para remanejar."

    con = conectar()
    try:
        con.execute(
            """INSERT INTO remanejamentos (mes, categoria_origem_id, categoria_destino_id, valor, observacao)
               VALUES (?, ?, ?, ?, ?)""",
            (mes, origem, destino, valor, (dados.get("observacao") or "").strip() or None),
        )
        con.commit()
    finally:
        con.close()
    return f"Remanejado de {por_id[origem]['nome']} para {por_id[destino]['nome']}.", None


def desfazer_remanejamento(remanejamento_id):
    """Apaga um remanejamento (o orçamento das duas categorias volta ao que era)."""
    con = conectar()
    try:
        cursor = con.execute("DELETE FROM remanejamentos WHERE id = ?", (remanejamento_id,))
        con.commit()
    finally:
        con.close()
    if cursor.rowcount == 0:
        return None, "Remanejamento não encontrado."
    return "Remanejamento desfeito.", None

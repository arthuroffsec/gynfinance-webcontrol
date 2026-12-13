"""
servicos/orcamento.py
Regras do ORÇAMENTO mensal por categoria. Usado por rotas/api_orcamento.py,
pelo painel e pelo calendário (servicos/relatorios.py).

---------------------------------------------------------------------------
DOIS JEITOS DE ORÇAR UMA CATEGORIA DE DESPESA
---------------------------------------------------------------------------
  FIXA (caixinha "fixa" marcada) — aluguel, internet, contas do mês:
      você digita o valor do MÊS. Não tem conta diária nem semanal.

  DIÁRIA (caixinha "fixa" desmarcada) — alimentação, transporte...:
      VOCÊ define o valor por dia e em quais dias da semana ele vale.
      Ex.: R$ 15 por dia, de segunda a sexta.
      O valor do mês sai disso: 15 × (quantas seg–sex o mês tem).
      Não existe redistribuição automática: o que sobra ou passa num dia
      NÃO muda o valor dos outros dias. Só o saldo do mês acompanha tudo.

---------------------------------------------------------------------------
CONCEITOS
---------------------------------------------------------------------------
  planejado   = fixa: valor digitado | diária: valor_diario × dias marcados no mês
  efetivo     = planejado + remanejamentos recebidos - remanejamentos enviados
  orçado do dia = valor_diario se o dia da semana está marcado, senão 0
  semana      = segunda a domingo, cortada no início/fim do mês
  orç. semana = soma do orçado de cada dia da semana
  restante    = efetivo - gasto no mês
  (Remanejamento mexe só no saldo do MÊS; o orçado de cada dia não muda.)

---------------------------------------------------------------------------
AVISOS
---------------------------------------------------------------------------
  dia    -> gasto de hoje > orçado de hoje        (só categoria diária)
  semana -> gasto da semana > orçado da semana    (só categoria diária)
  mes    -> gasto do mês > efetivo  (também vale para categoria sem orçamento com gasto)
  Para cobrir um aviso de mês, use um REMANEJAMENTO de outra categoria com saldo.

Categoria NÃO fixa que ainda não tem valor diário definido (ex.: orçamento
antigo, só com valor do mês) é tratada só pelo mês, até você definir o diário.
"""

import calendar
from collections import defaultdict
from datetime import date

from banco.conexao import conectar, linhas_para_dicts
from servicos.validacao import para_numero

# Barra de uso: abaixo de 80% = ok, até 100% = atenção, acima = estourou
LIMITE_ATENCAO = 0.80

# Nomes curtos dos dias da semana (índice = date.weekday(): 0 = segunda)
NOMES_DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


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
      dia_semana_1      -> dia da semana do dia 1 (0 = segunda)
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
        "dia_semana_1": inicio.weekday(),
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


def dia_da_semana(info, dia):
    """Dia da semana (0 = segunda) do 'dia' do mês descrito por info."""
    return (info["dia_semana_1"] + dia - 1) % 7


# =====================================================================
# Dias da semana de uma categoria diária
# =====================================================================

def ler_dias(texto):
    """'0,1,2,3,4' (como fica no banco) -> [0, 1, 2, 3, 4]. Vazio/None -> []."""
    if not texto:
        return []
    return sorted({int(p) for p in str(texto).split(",") if p.strip().isdigit() and int(p) <= 6})


def texto_dias(dias):
    """[0,1,2,3,4] -> 'seg–sex'; [5,6] -> 'sáb–dom'; [0,2,4] -> 'seg, qua, sex'; todos -> 'todos os dias'."""
    dias = sorted(dias)
    if len(dias) == 7:
        return "todos os dias"
    if len(dias) >= 3 and dias == list(range(dias[0], dias[-1] + 1)):
        return f"{NOMES_DIAS[dias[0]]}–{NOMES_DIAS[dias[-1]]}"
    return ", ".join(NOMES_DIAS[d] for d in dias)


def dias_ativos_no_mes(mes, dias):
    """Quantos dias do mês caem nos dias da semana marcados. Ex.: seg–sex em dez/2026 -> 23."""
    info = _info_mes(mes, date.min)
    marcados = set(dias)
    return sum(1 for d in range(1, info["dias_no_mes"] + 1) if dia_da_semana(info, d) in marcados)


def orcado_no_dia(diario, dias, info, dia):
    """Orçado da categoria diária no 'dia' do mês: o valor diário se o dia está marcado, senão 0."""
    if not diario:
        return 0.0
    return diario if dia_da_semana(info, dia) in dias else 0.0


# =====================================================================
# Cálculo de UMA linha (uma categoria)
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


def _soma(gastos_por_dia, de=1, ate=31):
    """Soma os gastos dos dias entre 'de' e 'ate' (inclusive)."""
    return sum(v for dia, v in gastos_por_dia.items() if de <= dia <= ate)


def _calcular_linha(efetivo, gastos_por_dia, info, diario=None, dias=(), fixa=False):
    """
    Faz as contas de uma categoria.
      efetivo        -> orçamento do mês já com remanejamentos (pode ser 0)
      gastos_por_dia -> {dia_do_mes: valor gasto}
      diario, dias   -> valor por dia e dias da semana (só categoria diária)
      fixa           -> True: só as contas do MÊS
    Retorna um dicionário com os valores calculados e a lista de avisos.
    """
    gasto = sum(gastos_por_dia.values())
    restante = efetivo - gasto
    modo_diario = not fixa and bool(diario) and bool(dias)

    linha = {
        "efetivo": round(efetivo, 2),
        "gasto": round(gasto, 2),
        "restante": round(restante, 2),
        "percentual": round(gasto / efetivo * 100, 1) if efetivo else None,
        "status": _status(gasto, efetivo, fixa),
        "modo_diario": modo_diario,
        "orcado_hoje": None,
        "gasto_hoje": 0.0,
        "saldo_hoje": None,
        "semana_orcamento": None,
        "semana_gasto": None,
        "semana_saldo": None,
        "avisos": [],
    }

    # --- Hoje e semana atual: só no mês atual e só para categoria diária ---
    if info["situacao"] == "atual":
        t, ini, fim = info["dia_hoje"], info["semana_inicio"], info["semana_fim"]
        gasto_hoje = gastos_por_dia.get(t, 0)
        linha["gasto_hoje"] = round(gasto_hoje, 2)

        if modo_diario:
            orcado_hoje = orcado_no_dia(diario, dias, info, t)
            semana_orc = sum(orcado_no_dia(diario, dias, info, d) for d in range(ini, fim + 1))
            semana_gasto = _soma(gastos_por_dia, de=ini, ate=fim)
            linha.update(
                orcado_hoje=round(orcado_hoje, 2),
                saldo_hoje=round(orcado_hoje - gasto_hoje, 2),
                semana_orcamento=round(semana_orc, 2),
                semana_gasto=round(semana_gasto, 2),
                semana_saldo=round(semana_orc - semana_gasto, 2),
            )
            if gasto_hoje - orcado_hoje > 0.005:   # meio centavo de tolerância
                linha["avisos"].append({"nivel": "dia", "excesso": round(gasto_hoje - orcado_hoje, 2)})
            if semana_gasto - semana_orc > 0.005:
                linha["avisos"].append({"nivel": "semana", "excesso": round(semana_gasto - semana_orc, 2)})

    # --- Mês: vale para mês atual e passado ---
    if info["situacao"] != "futuro" and restante < -0.005:
        linha["avisos"].append({"nivel": "mes", "excesso": round(-restante, 2)})
    return linha


# =====================================================================
# Orçamento completo do mês
# =====================================================================

def calcular_orcamento(mes, hoje=None):
    """
    Monta o orçamento do mês: uma linha por categoria de despesa + o total.
      hoje -> data de referência (padrão: hoje de verdade; os testes passam outra)

    Retorna:
      {
        "mes", "hoje", ...info do mês...,
        "categorias": [ {categoria_id, nome, cor, fixa, ativa, planejado, recebido,
                         enviado, efetivo, diario, dias_semana, texto_dias,
                         dias_ativos, gasto, restante, orcado_hoje, gasto_hoje,
                         saldo_hoje, semana_*, avisos, ...}, ... ],
        "total": {...somando as categorias com orçamento...},
        "orcado_por_dia": [orçado total das categorias diárias no dia 1, 2, ...],
        "gasto_sem_orcamento": despesas em categorias sem orçamento,
        "avisos": lista plana de todos os avisos (para mostrar no topo),
        "remanejamentos": histórico de remanejamentos do mês
      }
    """
    hoje = hoje or date.today()
    info = _info_mes(mes, hoje)
    n = info["dias_no_mes"]

    con = conectar()
    try:
        # --- Categorias de despesa + orçamento do mês ---
        # Arquivadas só aparecem no mês em que têm orçamento ou gasto (histórico)
        categorias = linhas_para_dicts(con.execute(
            """SELECT cat.id AS categoria_id, cat.nome, cat.cor, cat.fixa, cat.ativa,
                      COALESCE(o.valor_mensal, 0) AS valor_mensal,
                      o.valor_diario, o.dias_semana
               FROM categorias cat
               LEFT JOIN orcamentos o ON o.categoria_id = cat.id AND o.mes = :mes
               WHERE cat.tipo = 'despesa'
                 AND (cat.ativa = 1 OR o.id IS NOT NULL
                      OR EXISTS (SELECT 1 FROM transacoes t WHERE t.categoria_id = cat.id
                                 AND t.tipo = 'despesa' AND t.data BETWEEN :inicio AND :fim))
               ORDER BY cat.nome COLLATE NOCASE""",
            {"mes": mes, "inicio": info["inicio"], "fim": info["fim"]},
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
    orcado_por_dia = [0.0] * n
    for c in categorias:
        cid = c["categoria_id"]
        fixa = bool(c["fixa"])
        dias = ler_dias(c["dias_semana"])
        diario = c["valor_diario"] or 0

        # Diária com valor definido: o mês sai do diário × dias marcados
        if not fixa and diario and dias:
            dias_ativos = dias_ativos_no_mes(mes, dias)
            planejado = round(diario * dias_ativos, 2)
            for d in range(1, n + 1):
                orcado_por_dia[d - 1] += orcado_no_dia(diario, dias, info, d)
        else:
            dias_ativos = None
            planejado = c["valor_mensal"]

        efetivo = planejado + recebido[cid] - enviado[cid]
        linha = _calcular_linha(efetivo, gastos[cid], info, diario, dias, fixa)
        resultado.append({
            "categoria_id": cid, "nome": c["nome"], "cor": c["cor"],
            "fixa": fixa,
            "ativa": bool(c["ativa"]),
            "planejado": round(planejado, 2),
            "diario": round(diario, 2) if diario else None,
            "dias_semana": dias,
            "texto_dias": texto_dias(dias) if dias else "",
            "dias_ativos": dias_ativos,
            "recebido": round(recebido[cid], 2),
            "enviado": round(enviado[cid], 2),
            "tem_orcamento": efetivo > 0 or planejado > 0,
            **linha,
        })

    # --- Total ---
    com_orc = [c for c in resultado if c["tem_orcamento"]]
    diarias = [c for c in resultado if c["modo_diario"]]

    def _juntar_gastos(lista):
        """Soma, dia a dia, os gastos das categorias da lista."""
        soma = defaultdict(float)
        for c in lista:
            for dia, valor in gastos[c["categoria_id"]].items():
                soma[dia] += valor
        return soma

    total = _calcular_linha(sum(c["efetivo"] for c in com_orc), _juntar_gastos(com_orc), info)
    total["avisos"] = []   # avisos ficam por categoria

    def _somar(campo):
        """Soma o campo das categorias diárias (None se o campo não se aplica)."""
        valores = [c[campo] for c in diarias if c[campo] is not None]
        return round(sum(valores), 2) if valores else None

    total.update(
        modo_diario=bool(diarias),
        planejado=round(sum(c["planejado"] for c in com_orc), 2),
        efetivo_diario=round(sum(c["efetivo"] for c in diarias), 2),
        efetivo_fixo=round(sum(c["efetivo"] for c in com_orc if not c["modo_diario"]), 2),
        orcado_hoje=_somar("orcado_hoje"),
        gasto_hoje=round(sum(c["gasto_hoje"] for c in diarias), 2),
        saldo_hoje=_somar("saldo_hoje"),
        semana_orcamento=_somar("semana_orcamento"),
        semana_gasto=_somar("semana_gasto"),
        semana_saldo=_somar("semana_saldo"),
    )

    # --- Lista única de avisos, com o nome da categoria ---
    avisos = [
        {"categoria_id": c["categoria_id"], "categoria": c["nome"],
         "sem_orcamento": not c["tem_orcamento"], **aviso}
        for c in resultado for aviso in c["avisos"]
    ]

    return {
        "mes": mes,
        "hoje": hoje.isoformat(),
        **info,
        "categorias": resultado,
        "total": total,
        "orcado_por_dia": [round(v, 2) for v in orcado_por_dia],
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
# Gravação do orçamento
# =====================================================================

def salvar_orcamento(mes, valores):
    """
    Grava os valores MENSAIS (categorias fixas, ou diárias ainda sem valor diário).
    valores = {categoria_id: valor}. Valor vazio ou 0 REMOVE o orçamento da categoria.
    O valor diário das categorias diárias é gravado por definir_diario().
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
            numero = para_numero(valor)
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
                # "UPSERT": insere; se já existir (categoria+mês), só atualiza o valor do mês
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


def definir_diario(dados):
    """
    Grava o valor por dia e os dias da semana de uma categoria DIÁRIA (não fixa) no mês.
    dados = {"mes": "AAAA-MM", "categoria_id": 3, "diario": 15, "dias_semana": [0,1,2,3,4]}
    diario 0 (ou vazio) remove o orçamento da categoria no mês.
    O valor do mês é gravado já calculado (diário × dias marcados no mês).
    Retorna (mensagem, None) ou (None, erro).
    """
    mes = dados.get("mes")
    if not mes_valido(mes):
        return None, "Mês inválido (use AAAA-MM)."
    try:
        cat_id = int(dados.get("categoria_id"))
        diario = para_numero(dados.get("diario"))
        dias = sorted({int(d) for d in (dados.get("dias_semana") or [])})
    except (TypeError, ValueError):
        return None, "Informe o valor por dia (número) e os dias da semana."
    if diario < 0:
        return None, "O valor por dia não pode ser negativo."
    if any(d < 0 or d > 6 for d in dias):
        return None, "Dia da semana inválido."
    if diario > 0 and not dias:
        return None, "Marque pelo menos um dia da semana."

    con = conectar()
    try:
        categoria = con.execute("SELECT nome, tipo, fixa FROM categorias WHERE id = ?", (cat_id,)).fetchone()
        if not categoria or categoria["tipo"] != "despesa":
            return None, "Categoria inválida (use uma categoria de despesa)."
        if categoria["fixa"]:
            return None, f"'{categoria['nome']}' é fixa: desmarque 'fixa' para usar valor por dia."

        if diario == 0:
            con.execute("DELETE FROM orcamentos WHERE categoria_id = ? AND mes = ?", (cat_id, mes))
            mensagem = f"Orçamento de {categoria['nome']} removido deste mês."
        else:
            mensal = round(diario * dias_ativos_no_mes(mes, dias), 2)
            con.execute(
                """INSERT INTO orcamentos (categoria_id, mes, valor_mensal, valor_diario, dias_semana)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (categoria_id, mes) DO UPDATE SET
                       valor_mensal = excluded.valor_mensal,
                       valor_diario = excluded.valor_diario,
                       dias_semana  = excluded.dias_semana""",
                (cat_id, mes, mensal, diario, ",".join(map(str, dias))),
            )
            valor_br = f"{mensal:.2f}".replace(".", ",")
            mensagem = f"{categoria['nome']}: {texto_dias(dias)}, R$ {valor_br} no mês."
        con.commit()
    finally:
        con.close()
    return mensagem, None


def copiar_mes_anterior(mes):
    """
    Copia o orçamento do mês anterior para 'mes' (valor do mês, valor diário e dias)
    — remanejamentos não são copiados: valem só para o mês em que foram feitos.
    Nas categorias diárias, o valor do mês é RECALCULADO pelos dias do novo mês.
    Só preenche categorias ativas que ainda NÃO têm orçamento em 'mes'.
    Retorna (quantidade_copiada, None) ou (None, erro).
    """
    if not mes_valido(mes):
        return None, "Mês inválido (use AAAA-MM)."

    con = conectar()
    try:
        anteriores = con.execute(
            """SELECT o.categoria_id, o.valor_mensal, o.valor_diario, o.dias_semana
               FROM orcamentos o
               JOIN categorias cat ON cat.id = o.categoria_id AND cat.ativa = 1
               WHERE o.mes = ?""",
            (mes_anterior(mes),),
        ).fetchall()

        copiados = 0
        for o in anteriores:
            dias = ler_dias(o["dias_semana"])
            mensal = o["valor_mensal"]
            if o["valor_diario"] and dias:
                mensal = round(o["valor_diario"] * dias_ativos_no_mes(mes, dias), 2)
            cursor = con.execute(
                """INSERT OR IGNORE INTO orcamentos (categoria_id, mes, valor_mensal, valor_diario, dias_semana)
                   VALUES (?, ?, ?, ?, ?)""",
                (o["categoria_id"], mes, mensal, o["valor_diario"], o["dias_semana"]),
            )
            copiados += cursor.rowcount
        con.commit()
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
        valor = para_numero(dados.get("valor"))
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

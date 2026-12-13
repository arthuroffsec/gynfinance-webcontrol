"""
servicos/recorrencias.py
Regras dos LANÇAMENTOS RECORRENTES (aluguel, salário, Netflix, fatura...).
Usado por rotas/api_recorrencias.py e rotas/api_transacoes.py ("Repetir").

Como funciona:
  - Uma recorrência guarda o "molde" do lançamento (descrição, valor, tipo,
    categoria, conta) + a frequência (mensal, semanal ou anual) + a data de início.
  - Cada data em que ela cai é uma OCORRÊNCIA. Nada é lançado sozinho:
    a ocorrência fica PENDENTE ("Para lançar") até você clicar em Lançar
    (pode ajustar o valor, ex.: conta de luz) ou em Pular.
  - O que foi feito com cada ocorrência fica em recorrencia_baixas.
    Se você apagar o lançamento gerado, a baixa some junto (ON DELETE CASCADE)
    e a ocorrência volta a ficar pendente.

Pendentes = ocorrências de recorrências ATIVAS, sem baixa, entre
  hoje - DIAS_ATRAS  e  hoje + DIAS_A_FRENTE   (e dentro de data_inicio..data_fim).
"""

from datetime import date, timedelta

from banco.conexao import conectar, linhas_para_dicts
from servicos.transacoes import _somar_meses, _validar, criar_transacao
from servicos.validacao import data_valida

FREQUENCIAS = ("mensal", "semanal", "anual")
DIAS_ATRAS = 60       # ocorrências mais velhas que isso não aparecem mais como pendentes
DIAS_A_FRENTE = 7     # mostra também o que vence na próxima semana

NOMES_DIAS_LONGOS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

SQL_LISTAGEM = """
SELECT
    r.*,
    cat.nome AS categoria_nome,
    cat.cor  AS categoria_cor,
    c1.nome  AS conta_nome,
    c2.nome  AS conta_destino_nome
FROM recorrencias r
LEFT JOIN categorias cat ON cat.id = r.categoria_id
LEFT JOIN contas c1      ON c1.id  = r.conta_id
LEFT JOIN contas c2      ON c2.id  = r.conta_destino_id
"""


# =====================================================================
# Datas das ocorrências
# =====================================================================

def ocorrencias(rec, de, ate):
    """
    Datas (date) em que a recorrência cai, entre 'de' e 'ate' (inclusive),
    respeitando data_inicio e data_fim.
    Mensal: mesmo dia da data de início (31 vira 28/29/30 nos meses curtos,
    mas volta a ser 31 nos meses longos, porque a conta parte sempre do início).
    """
    inicio = date.fromisoformat(rec["data_inicio"])
    if rec.get("data_fim"):
        ate = min(ate, date.fromisoformat(rec["data_fim"]))
    de = max(de, inicio)
    if de > ate:
        return []

    datas = []
    if rec["frequencia"] == "semanal":
        # Pula direto para a primeira semana que interessa
        atual = inicio + timedelta(days=7 * ((de - inicio).days // 7))
        while atual <= ate:
            if atual >= de:
                datas.append(atual)
            atual += timedelta(days=7)
    else:
        passo = 12 if rec["frequencia"] == "anual" else 1
        meses_ate_de = (de.year - inicio.year) * 12 + de.month - inicio.month
        k = max(0, meses_ate_de // passo - 1)   # começa um pouco antes, por segurança
        while True:
            atual = _somar_meses(inicio, k * passo)
            if atual > ate:
                break
            if atual >= de:
                datas.append(atual)
            k += 1
    return datas


def texto_frequencia(rec):
    """Ex.: 'todo dia 10', 'toda segunda', 'todo ano em 05/03'."""
    inicio = date.fromisoformat(rec["data_inicio"])
    if rec["frequencia"] == "semanal":
        dia = inicio.weekday()
        artigo = "todo" if dia >= 5 else "toda"      # "todo sábado", "toda segunda"
        return f"{artigo} {NOMES_DIAS_LONGOS[dia]}"
    if rec["frequencia"] == "anual":
        return f"todo ano em {inicio.day:02d}/{inicio.month:02d}"
    extra = " (ou o último dia do mês)" if inicio.day > 28 else ""
    return f"todo dia {inicio.day}{extra}"


def _baixas(con, recorrencia_id=None):
    """{recorrencia_id: {data_prevista: acao}} das baixas gravadas."""
    sql = "SELECT recorrencia_id, data_prevista, acao FROM recorrencia_baixas"
    parametros = ()
    if recorrencia_id is not None:
        sql += " WHERE recorrencia_id = ?"
        parametros = (recorrencia_id,)
    resultado = {}
    for linha in con.execute(sql, parametros):
        resultado.setdefault(linha["recorrencia_id"], {})[linha["data_prevista"]] = linha["acao"]
    return resultado


def _proxima(rec, feitas, hoje):
    """Próxima ocorrência a partir de hoje que ainda não foi lançada/pulada (ou None)."""
    for data_prev in ocorrencias(rec, hoje, hoje + timedelta(days=800)):
        if data_prev.isoformat() not in feitas:
            return data_prev.isoformat()
    return None


# =====================================================================
# Consultas
# =====================================================================

def buscar_recorrencia(recorrencia_id):
    """Uma recorrência (com nomes de categoria/conta) ou None."""
    con = conectar()
    try:
        linha = con.execute(SQL_LISTAGEM + " WHERE r.id = ?", (recorrencia_id,)).fetchone()
    finally:
        con.close()
    return dict(linha) if linha else None


def listar_recorrencias(hoje=None):
    """Todas as recorrências, com a frequência em texto e a próxima data."""
    hoje = hoje or date.today()
    con = conectar()
    try:
        lista = linhas_para_dicts(con.execute(
            SQL_LISTAGEM + " ORDER BY r.ativa DESC, r.descricao COLLATE NOCASE").fetchall())
        baixas = _baixas(con)
    finally:
        con.close()

    for rec in lista:
        rec["texto_frequencia"] = texto_frequencia(rec)
        rec["proxima"] = _proxima(rec, baixas.get(rec["id"], {}), hoje) if rec["ativa"] else None
        rec["encerrada"] = bool(rec["data_fim"]) and rec["data_fim"] < hoje.isoformat()
    return lista


def pendentes(hoje=None):
    """
    Ocorrências para lançar, da mais antiga para a mais nova.
    Cada item: dados da recorrência + data_prevista, atrasada (antes de hoje), eh_hoje.
    """
    hoje = hoje or date.today()
    de, ate = hoje - timedelta(days=DIAS_ATRAS), hoje + timedelta(days=DIAS_A_FRENTE)

    con = conectar()
    try:
        ativas = linhas_para_dicts(con.execute(SQL_LISTAGEM + " WHERE r.ativa = 1").fetchall())
        baixas = _baixas(con)
    finally:
        con.close()

    lista = []
    for rec in ativas:
        feitas = baixas.get(rec["id"], {})
        for data_prev in ocorrencias(rec, de, ate):
            iso = data_prev.isoformat()
            if iso in feitas:
                continue
            lista.append({
                "recorrencia_id": rec["id"],
                "descricao": rec["descricao"],
                "valor": rec["valor"],
                "tipo": rec["tipo"],
                "categoria_nome": rec["categoria_nome"],
                "categoria_cor": rec["categoria_cor"],
                "conta_nome": rec["conta_nome"],
                "conta_destino_nome": rec["conta_destino_nome"],
                "texto_frequencia": texto_frequencia(rec),
                "data_prevista": iso,
                "atrasada": data_prev < hoje,
                "eh_hoje": data_prev == hoje,
            })
    lista.sort(key=lambda p: (p["data_prevista"], p["descricao"].lower()))
    return {
        "pendentes": lista,
        "vencidas": sum(1 for p in lista if p["data_prevista"] <= hoje.isoformat()),
        "dias_a_frente": DIAS_A_FRENTE,
    }


# =====================================================================
# Validação
# =====================================================================

def _limpar(dados):
    """
    Confere os dados de uma recorrência.
    Reaproveita a validação do lançamento (tipo, valor, conta, categoria),
    usando a data de início como "data".
    Retorna (dados_limpos, None) ou (None, erro).
    """
    frequencia = dados.get("frequencia")
    if frequencia not in FREQUENCIAS:
        return None, "Escolha a frequência: todo mês, toda semana ou todo ano."

    limpos, erro = _validar({**dados, "data": dados.get("data_inicio")}, permitir_parcelas=False)
    if erro:
        return None, erro.replace("Informe uma data válida", "Informe uma data de início válida")

    data_fim = None
    if dados.get("data_fim"):
        try:
            data_fim = data_valida(dados["data_fim"])
        except ValueError:
            return None, "A data final (\"até\") é inválida."
        if data_fim < limpos["data"]:
            return None, "A data final (\"até\") precisa ser depois da data de início."

    return {
        "descricao": limpos["descricao"],
        "valor": limpos["valor"],
        "tipo": limpos["tipo"],
        "categoria_id": limpos["categoria_id"],
        "conta_id": limpos["conta_id"],
        "conta_destino_id": limpos["conta_destino_id"],
        "observacao": limpos["observacao"],
        "frequencia": frequencia,
        "data_inicio": limpos["data"].isoformat(),
        "data_fim": data_fim.isoformat() if data_fim else None,
    }, None


# =====================================================================
# Gravação
# =====================================================================

def criar_recorrencia(dados, transacao_id=None):
    """
    Cria uma recorrência. Se transacao_id vier (caixinha "Repetir" do
    formulário), a 1ª ocorrência já fica marcada como lançada por ele.
    Retorna (recorrencia, None) ou (None, erro).
    """
    limpos, erro = _limpar(dados)
    if erro:
        return None, erro

    con = conectar()
    try:
        cursor = con.execute(
            """INSERT INTO recorrencias (descricao, valor, tipo, categoria_id, conta_id, conta_destino_id,
                                         observacao, frequencia, data_inicio, data_fim)
               VALUES (:descricao, :valor, :tipo, :categoria_id, :conta_id, :conta_destino_id,
                       :observacao, :frequencia, :data_inicio, :data_fim)""",
            limpos,
        )
        novo_id = cursor.lastrowid
        if transacao_id:
            con.execute(
                """INSERT INTO recorrencia_baixas (recorrencia_id, data_prevista, acao, transacao_id)
                   VALUES (?, ?, 'lancado', ?)""",
                (novo_id, limpos["data_inicio"], transacao_id),
            )
        con.commit()
    finally:
        con.close()
    return buscar_recorrencia(novo_id), None


def criar_lancamento_repetido(dados):
    """
    Caixinha "Repetir" do formulário de lançamentos: cria o lançamento de hoje
    E a recorrência, já ligados. Valida tudo ANTES de gravar qualquer coisa.
    Retorna ((lancamentos_criados, recorrencia), None) ou (None, erro).
    """
    dados_rec = {**dados, "frequencia": dados.get("repetir"),
                 "data_inicio": dados.get("data"), "data_fim": dados.get("repetir_ate")}
    _, erro = _limpar(dados_rec)
    if erro:
        return None, erro
    if str(dados.get("total_parcelas") or "1") not in ("", "1"):
        return None, "Um lançamento recorrente não pode ser parcelado."

    criados, erro = criar_transacao({**dados, "total_parcelas": 1})
    if erro:
        return None, erro
    recorrencia, erro = criar_recorrencia(dados_rec, transacao_id=criados[0]["id"])
    if erro:   # não deveria acontecer (já validado), mas não deixa o erro sumir
        return None, erro
    recorrencia["texto_frequencia"] = texto_frequencia(recorrencia)
    return (criados, recorrencia), None


def editar_recorrencia(recorrencia_id, dados):
    """
    Edita o molde e a frequência. O que já foi lançado não muda.
    Mudar a data de início muda as ocorrências dali para frente.
    """
    if not buscar_recorrencia(recorrencia_id):
        return None, "Recorrência não encontrada."
    limpos, erro = _limpar(dados)
    if erro:
        return None, erro

    limpos["id"] = recorrencia_id
    con = conectar()
    try:
        con.execute(
            """UPDATE recorrencias SET
                   descricao = :descricao, valor = :valor, tipo = :tipo, categoria_id = :categoria_id,
                   conta_id = :conta_id, conta_destino_id = :conta_destino_id, observacao = :observacao,
                   frequencia = :frequencia, data_inicio = :data_inicio, data_fim = :data_fim
               WHERE id = :id""",
            limpos,
        )
        con.commit()
    finally:
        con.close()
    return buscar_recorrencia(recorrencia_id), None


def definir_ativa(recorrencia_id, ativa):
    """Pausa (ativa=False) ou retoma (ativa=True) a recorrência."""
    if not buscar_recorrencia(recorrencia_id):
        return None, "Recorrência não encontrada."
    con = conectar()
    try:
        con.execute("UPDATE recorrencias SET ativa = ? WHERE id = ?", (1 if ativa else 0, recorrencia_id))
        con.commit()
    finally:
        con.close()
    return buscar_recorrencia(recorrencia_id), None


def remover_recorrencia(recorrencia_id):
    """Apaga a recorrência (e as baixas). Os lançamentos já feitos continuam."""
    rec = buscar_recorrencia(recorrencia_id)
    if not rec:
        return None, "Recorrência não encontrada."
    con = conectar()
    try:
        con.execute("DELETE FROM recorrencia_baixas WHERE recorrencia_id = ?", (recorrencia_id,))
        con.execute("DELETE FROM recorrencias WHERE id = ?", (recorrencia_id,))
        con.commit()
    finally:
        con.close()
    return f"Recorrência '{rec['descricao']}' removida. Os lançamentos já feitos continuam.", None


# =====================================================================
# Lançar / pular uma ocorrência
# =====================================================================

def _conferir_ocorrencia(recorrencia_id, data_prevista):
    """
    Confere se a data é mesmo uma ocorrência dessa recorrência e se ainda está livre.
    Retorna (recorrencia, data_iso, None) ou (None, None, erro).
    """
    rec = buscar_recorrencia(recorrencia_id)
    if not rec:
        return None, None, "Recorrência não encontrada."
    try:
        data_prev = data_valida(data_prevista)
    except ValueError:
        return None, None, "Data prevista inválida."
    if data_prev not in ocorrencias(rec, data_prev, data_prev):
        return None, None, "Essa data não é uma ocorrência dessa recorrência."

    con = conectar()
    try:
        feita = con.execute(
            "SELECT acao FROM recorrencia_baixas WHERE recorrencia_id = ? AND data_prevista = ?",
            (recorrencia_id, data_prev.isoformat()),
        ).fetchone()
    finally:
        con.close()
    if feita:
        acao = "lançada" if feita["acao"] == "lancado" else "pulada"
        return None, None, f"Essa ocorrência já foi {acao}."
    return rec, data_prev.isoformat(), None


def lancar(recorrencia_id, dados):
    """
    Cria o lançamento de uma ocorrência.
    dados: {"data_prevista", "valor" (opcional, ajusta só desta vez), "data" (opcional)}
    Retorna (lancamento_criado, None) ou (None, erro).
    """
    rec, data_prev, erro = _conferir_ocorrencia(recorrencia_id, dados.get("data_prevista"))
    if erro:
        return None, erro

    valor = dados.get("valor")
    criados, erro = criar_transacao({
        "tipo": rec["tipo"],
        "data": dados.get("data") or data_prev,
        "descricao": rec["descricao"],
        "valor": rec["valor"] if valor in (None, "") else valor,
        "categoria_id": rec["categoria_id"],
        "conta_id": rec["conta_id"],
        "conta_destino_id": rec["conta_destino_id"],
        "observacao": rec["observacao"],
        "total_parcelas": 1,
    })
    if erro:
        return None, erro

    con = conectar()
    try:
        con.execute(
            """INSERT INTO recorrencia_baixas (recorrencia_id, data_prevista, acao, transacao_id)
               VALUES (?, ?, 'lancado', ?)""",
            (recorrencia_id, data_prev, criados[0]["id"]),
        )
        con.commit()
    finally:
        con.close()
    return criados[0], None


def pular(recorrencia_id, dados):
    """Marca a ocorrência como pulada (não lança nada). Retorna (mensagem, None) ou (None, erro)."""
    rec, data_prev, erro = _conferir_ocorrencia(recorrencia_id, dados.get("data_prevista"))
    if erro:
        return None, erro
    con = conectar()
    try:
        con.execute(
            """INSERT INTO recorrencia_baixas (recorrencia_id, data_prevista, acao)
               VALUES (?, ?, 'pulado')""",
            (recorrencia_id, data_prev),
        )
        con.commit()
    finally:
        con.close()
    data_br = "/".join(reversed(data_prev.split("-")))
    return f"'{rec['descricao']}' de {data_br} foi pulada.", None

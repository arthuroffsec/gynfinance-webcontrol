"""
servicos/contas.py
Regras de negócio das CONTAS (conta corrente, cartão de crédito, dinheiro, investimento).
Usado por rotas/api_contas.py.

Como o saldo é calculado (nunca é gravado, sempre calculado na hora):
  - Conta comum:  saldo = saldo_inicial + receitas - despesas
                          - transferências que SAÍRAM + transferências que ENTRARAM
  - Cartão:       fatura_aberta = TOTAL DEVIDO = despesas no cartão - pagamentos
                  (transferências para o cartão), incluindo parcelas futuras
                  limite_disponivel = limite - fatura_aberta
                  Com dia de fechamento, o campo "ciclo" separa por fatura
                  (atual, a pagar, atrasado, futuras): ver servicos/faturas.py.
"""

from banco.conexao import conectar, linhas_para_dicts
from servicos.faturas import resumo_cartao
from servicos.validacao import para_numero, texto_grande_demais

# Tipos aceitos (precisa bater com o CHECK do schema.sql)
TIPOS_VALIDOS = ("corrente", "credito", "dinheiro", "investimento")


# ---------------------------------------------------------------------
# SQL que lista as contas já com os totais de movimentação.
# Cada subconsulta soma um tipo de movimento daquela conta.
# COALESCE(..., 0) troca "nenhum lançamento" (NULL) por 0.
# ---------------------------------------------------------------------
SQL_CONTAS_COM_TOTAIS = """
SELECT
    c.*,
    COALESCE((SELECT SUM(valor) FROM transacoes t
              WHERE t.conta_id = c.id AND t.tipo = 'receita'), 0)        AS total_receitas,
    COALESCE((SELECT SUM(valor) FROM transacoes t
              WHERE t.conta_id = c.id AND t.tipo = 'despesa'), 0)        AS total_despesas,
    COALESCE((SELECT SUM(valor) FROM transacoes t
              WHERE t.conta_id = c.id AND t.tipo = 'transferencia'), 0)  AS transf_saida,
    COALESCE((SELECT SUM(valor) FROM transacoes t
              WHERE t.conta_destino_id = c.id AND t.tipo = 'transferencia'), 0) AS transf_entrada
FROM contas c
"""


def _calcular_saldo(conta):
    """
    Recebe um dicionário de conta (com os totais do SQL acima)
    e acrescenta os campos calculados: saldo_atual, fatura_aberta, limite_disponivel.
    """
    if conta["tipo"] == "credito":
        # --- Cartão: gastos aumentam a fatura, pagamentos/estornos diminuem ---
        fatura = (conta["total_despesas"] + conta["transf_saida"]
                  - conta["total_receitas"] - conta["transf_entrada"])
        conta["fatura_aberta"] = round(fatura, 2)
        conta["limite_disponivel"] = round(conta["limite"] - fatura, 2)
        conta["saldo_atual"] = round(-fatura, 2)  # negativo = você deve isso
        # Faturas separadas pelo dia de fechamento (None se o dia não foi informado)
        conta["ciclo"] = resumo_cartao(conta)
    else:
        # --- Conta comum: entra receita, sai despesa ---
        saldo = (conta["saldo_inicial"] + conta["total_receitas"] - conta["total_despesas"]
                 - conta["transf_saida"] + conta["transf_entrada"])
        conta["saldo_atual"] = round(saldo, 2)
        conta["fatura_aberta"] = None
        conta["limite_disponivel"] = None
        conta["ciclo"] = None
    return conta


def listar_contas(incluir_inativas=False):
    """
    Retorna a lista de contas com saldo calculado.
    incluir_inativas=False esconde as contas arquivadas.
    """
    sql = SQL_CONTAS_COM_TOTAIS
    if not incluir_inativas:
        sql += " WHERE c.ativa = 1"
    sql += " ORDER BY c.tipo, c.nome"

    con = conectar()
    try:
        contas = linhas_para_dicts(con.execute(sql).fetchall())
    finally:
        con.close()
    return [_calcular_saldo(c) for c in contas]


def buscar_conta(conta_id):
    """Retorna uma conta (com saldo calculado) ou None se não existir."""
    con = conectar()
    try:
        linha = con.execute(SQL_CONTAS_COM_TOTAIS + " WHERE c.id = ?", (conta_id,)).fetchone()
    finally:
        con.close()
    return _calcular_saldo(dict(linha)) if linha else None


def resumo_patrimonio():
    """
    Totais gerais para os cards do topo da tela de contas:
      - total_em_contas: soma do saldo de tudo que não é cartão
      - total_faturas:   quanto deve nos cartões
      - limite_disponivel_total: soma do limite livre dos cartões
      - liquido:         total_em_contas - total_faturas
    """
    contas = listar_contas()
    em_contas = sum(c["saldo_atual"] for c in contas if c["tipo"] != "credito")
    faturas = sum(c["fatura_aberta"] for c in contas if c["tipo"] == "credito")
    limite_livre = sum(c["limite_disponivel"] for c in contas if c["tipo"] == "credito")
    return {
        "total_em_contas": round(em_contas, 2),
        "total_faturas": round(faturas, 2),
        "limite_disponivel_total": round(limite_livre, 2),
        "liquido": round(em_contas - faturas, 2),
    }


def _validar(dados):
    """
    Confere os dados vindos do formulário antes de gravar.
    Retorna (dados_limpos, None) se estiver tudo certo
    ou (None, "mensagem de erro") se tiver problema.
    """
    nome = (dados.get("nome") or "").strip()
    tipo = dados.get("tipo")

    # --- Campos obrigatórios ---
    if not nome:
        return None, "Informe o nome da conta."
    erro = texto_grande_demais(nome, "nome")
    if erro:
        return None, erro
    if tipo not in TIPOS_VALIDOS:
        return None, "Tipo de conta inválido."

    # --- Números: aceita "200,50", "1.234,56"... (regra em servicos/validacao.py) ---
    try:
        saldo = para_numero(dados.get("saldo_inicial"))
        limite = para_numero(dados.get("limite"))
    except ValueError:
        return None, "Saldo e limite precisam ser números válidos (ex.: 1.234,56)."

    # --- Dias de fechamento/vencimento só fazem sentido no cartão ---
    def _dia(valor):
        if valor in (None, ""):
            return None
        dia = int(str(valor))   # str() evita que 1.9 vire 1 sem reclamar
        if not 1 <= dia <= 31:
            raise ValueError
        return dia

    try:
        fechamento = _dia(dados.get("dia_fechamento")) if tipo == "credito" else None
        vencimento = _dia(dados.get("dia_vencimento")) if tipo == "credito" else None
    except ValueError:
        return None, "Dia de fechamento/vencimento deve ser entre 1 e 31."

    if tipo == "credito":
        if limite <= 0:
            return None, "Cartão de crédito precisa de um limite maior que zero."
        saldo = 0  # cartão não tem saldo inicial, só limite
    else:
        limite = 0  # conta comum não tem limite

    return {
        "nome": nome, "tipo": tipo, "saldo_inicial": saldo, "limite": limite,
        "dia_fechamento": fechamento, "dia_vencimento": vencimento,
    }, None


def criar_conta(dados):
    """
    Cadastra uma nova conta. Retorna (conta_criada, None) ou (None, erro).
    Ex.: criar_conta({"nome": "Nubank Cartão", "tipo": "credito", "limite": 3000})
    """
    limpos, erro = _validar(dados)
    if erro:
        return None, erro

    con = conectar()
    try:
        cursor = con.execute(
            """INSERT INTO contas (nome, tipo, saldo_inicial, limite, dia_fechamento, dia_vencimento)
               VALUES (:nome, :tipo, :saldo_inicial, :limite, :dia_fechamento, :dia_vencimento)""",
            limpos,
        )
        con.commit()
        novo_id = cursor.lastrowid
    finally:
        con.close()
    return buscar_conta(novo_id), None


def atualizar_conta(conta_id, dados):
    """Edita uma conta existente. Retorna (conta_atualizada, None) ou (None, erro)."""
    if not buscar_conta(conta_id):
        return None, "Conta não encontrada."
    limpos, erro = _validar(dados)
    if erro:
        return None, erro

    limpos["id"] = conta_id
    con = conectar()
    try:
        con.execute(
            """UPDATE contas SET nome = :nome, tipo = :tipo, saldo_inicial = :saldo_inicial,
                   limite = :limite, dia_fechamento = :dia_fechamento, dia_vencimento = :dia_vencimento
               WHERE id = :id""",
            limpos,
        )
        con.commit()
    finally:
        con.close()
    return buscar_conta(conta_id), None


def excluir_conta(conta_id):
    """
    Remove a conta.
      - Sem lançamentos: apaga de verdade.
      - Com lançamentos: só ARQUIVA (ativa = 0), para não perder o histórico.
    Retorna uma mensagem dizendo o que foi feito.
    """
    con = conectar()
    try:
        # --- Conta quantos lançamentos usam essa conta ---
        usos = con.execute(
            "SELECT COUNT(*) FROM transacoes WHERE conta_id = ? OR conta_destino_id = ?",
            (conta_id, conta_id),
        ).fetchone()[0]
        # Recorrências também prendem a conta (não dá para apagar uma conta que elas usam)
        usada_em_recorrencia = con.execute(
            "SELECT 1 FROM recorrencias WHERE conta_id = ? OR conta_destino_id = ?",
            (conta_id, conta_id),
        ).fetchone()

        if usos or usada_em_recorrencia:
            con.execute("UPDATE contas SET ativa = 0 WHERE id = ?", (conta_id,))
            mensagem = (f"Conta arquivada (tem {usos} lançamento(s) no histórico)." if usos
                        else "Conta arquivada (é usada por um lançamento recorrente).")
        else:
            con.execute("DELETE FROM contas WHERE id = ?", (conta_id,))
            mensagem = "Conta excluída."
        con.commit()
    finally:
        con.close()
    return mensagem

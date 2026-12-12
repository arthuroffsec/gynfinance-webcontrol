"""
servicos/configuracoes.py
Preferências do sistema guardadas na tabela "configuracoes" (chave -> valor).
Cada configuração conhecida fica em PADROES, com seu valor padrão e os valores aceitos.
"""

from banco.conexao import conectar

# chave: (valor padrão, valores aceitos)
PADROES = {
    # Para onde vai a sobra (ou o excesso) do orçamento diário:
    #   proximo_dia -> tudo vai para o dia seguinte (acumula)
    #   semana      -> é dividido entre os dias que faltam na semana (seg-dom)
    #   mes         -> é dividido entre os dias que faltam no mês
    "modo_redistribuicao": ("proximo_dia", ("proximo_dia", "semana", "mes")),
    # Tema visual (cores definidas em static/css/estilo.css)
    "tema": ("claro", ("claro", "verde", "roxo-escuro", "escuro")),
}

# Nomes amigáveis dos temas, na ordem do seletor do menu
NOMES_TEMAS = {
    "claro": "Claro (roxo)",
    "verde": "Verde",
    "roxo-escuro": "Roxo escuro",
    "escuro": "Escuro",
}


def obter(chave):
    """Retorna o valor salvo da configuração, ou o padrão se nunca foi salva."""
    con = conectar()
    try:
        linha = con.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
    finally:
        con.close()
    return linha["valor"] if linha else PADROES[chave][0]


def obter_todas():
    """Dicionário com todas as configurações conhecidas."""
    return {chave: obter(chave) for chave in PADROES}


def salvar(chave, valor):
    """
    Grava uma configuração. Retorna (valor, None) ou (None, erro).
    Só aceita chaves de PADROES e valores da lista permitida.
    """
    if chave not in PADROES:
        return None, "Configuração desconhecida."
    if valor not in PADROES[chave][1]:
        return None, "Valor não permitido para esta configuração."

    con = conectar()
    try:
        # Insere ou, se a chave já existir, atualiza
        con.execute(
            """INSERT INTO configuracoes (chave, valor) VALUES (?, ?)
               ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor""",
            (chave, valor),
        )
        con.commit()
    finally:
        con.close()
    return valor, None

"""
servicos/validacao.py
Funções pequenas de validação usadas por vários serviços
(contas, transacoes, orcamento). Ficam juntas para a regra ser a mesma em todo lugar.
"""

import math
from datetime import date

# Maior valor aceito em qualquer campo de dinheiro (evita erro de digitação tipo 10000000000)
VALOR_MAXIMO = 999_999_999.99

# Datas aceitas nos lançamentos (pega erros como o ano "0202" ou "20226")
ANO_MINIMO, ANO_MAXIMO = 1950, 2100

# Tamanho máximo dos textos
TAMANHOS = {"nome": 60, "descricao": 120, "observacao": 300}


def para_numero(valor):
    """
    Converte o que veio do formulário em número (float), do jeito brasileiro.
    Aceita: 12  |  "12,50"  |  "12.50"  |  "1.234,56"  |  "R$ 1.234,56"  |  "-30"
    Vazio (None ou "") vira 0.
    Lança ValueError para texto que não é número, "nan", "infinito"
    ou valor acima de VALOR_MAXIMO.
    """
    if valor is None or valor == "":
        return 0.0
    if isinstance(valor, bool):          # True/False não são valores em dinheiro
        raise ValueError("não é número")

    if isinstance(valor, (int, float)):
        numero = float(valor)
    else:
        texto = str(valor).replace("R$", "").replace(" ", "").strip()
        # "1.234,56": ponto é milhar e vírgula é decimal
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        numero = float(texto)

    # float("nan") e float("inf") são aceitos pelo Python, mas não são dinheiro
    if not math.isfinite(numero) or abs(numero) > VALOR_MAXIMO:
        raise ValueError("número fora do limite")
    return round(numero, 2)


def data_valida(texto):
    """
    'AAAA-MM-DD' -> date. Lança ValueError se a data não existe
    ou se o ano está fora de ANO_MINIMO..ANO_MAXIMO.
    """
    data = date.fromisoformat(str(texto or ""))
    if not ANO_MINIMO <= data.year <= ANO_MAXIMO:
        raise ValueError("ano fora do limite")
    return data


def texto_grande_demais(texto, campo):
    """
    Devolve a mensagem de erro se o texto passar do tamanho do campo, senão None.
    Ex.: texto_grande_demais("Mercado", "descricao") -> None
    """
    maximo = TAMANHOS[campo]
    if texto and len(texto) > maximo:
        nomes = {"nome": "O nome", "descricao": "A descrição", "observacao": "A observação"}
        return f"{nomes[campo]} pode ter no máximo {maximo} caracteres."
    return None

"""
servicos/exportar.py
Gera arquivos CSV para abrir no Excel / Google Planilhas / LibreOffice.
Usado por rotas/api_exportar.py.

Formato escolhido para o Excel em português abrir certo com dois cliques:
  - separador ";"            (o Excel brasileiro usa ";" e não ",")
  - número com vírgula       (1234,56)
  - data dd/mm/aaaa
  - UTF-8 com BOM            (sem o BOM, o Excel mostra "AlimentaÃ§Ã£o")
"""

import csv
import io

from servicos.analises import historico_categorias
from servicos.transacoes import listar_transacoes

NOMES_TIPO = {"despesa": "Despesa", "receita": "Receita", "transferencia": "Transferência"}


def _numero(valor):
    """1234.5 -> '1234,50' (sem separador de milhar, para a planilha entender como número)."""
    return f"{valor:.2f}".replace(".", ",")


def _data_br(texto_iso):
    """'2026-12-05' -> '05/12/2026'"""
    ano, mes, dia = texto_iso.split("-")
    return f"{dia}/{mes}/{ano}"


def _texto(valor):
    """
    Protege textos digitados pelo usuário: se começam com = + - @, a planilha
    poderia tratá-los como FÓRMULA. Um apóstrofo na frente faz virar texto comum.
    """
    texto = (valor or "").strip()
    return "'" + texto if texto[:1] in ("=", "+", "-", "@") else texto


def _gerar_csv(cabecalho, linhas):
    """Monta o texto do CSV (com BOM) a partir do cabeçalho e das linhas."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return "﻿" + saida.getvalue()   # ﻿ = BOM: avisa o Excel que é UTF-8


def csv_lancamentos(filtros):
    """
    Lançamentos com os MESMOS filtros da tela de Lançamentos
    (data_inicio, data_fim, tipo, categoria_id, conta_id, busca).
    "Valor com sinal": despesa negativa, receita positiva, transferência zero:
    somando essa coluna na planilha dá o saldo do período.
    """
    transacoes = listar_transacoes(filtros)["transacoes"]
    transacoes.reverse()   # na planilha, do mais antigo para o mais novo

    sinal = {"despesa": -1, "receita": 1, "transferencia": 0}
    linhas = []
    for t in transacoes:
        parcela = f"{t['parcela_atual']}/{t['total_parcelas']}" if t["total_parcelas"] else ""
        linhas.append([
            _data_br(t["data"]),
            NOMES_TIPO.get(t["tipo"], t["tipo"]),
            _texto(t["descricao"]),
            t["categoria_nome"] or "",
            t["conta_nome"] or "",
            t["conta_destino_nome"] or "",
            _numero(t["valor"]),
            _numero(t["valor"] * sinal.get(t["tipo"], 0)),
            parcela,
            _texto(t["observacao"]),
        ])

    return _gerar_csv(
        ["Data", "Tipo", "Descrição", "Categoria", "Conta", "Conta destino",
         "Valor", "Valor com sinal", "Parcela", "Observação"],
        linhas,
    )


def csv_categorias_por_mes(inicio, fim):
    """
    A tabela "categoria x mês" das Análises: uma linha por categoria,
    uma coluna por mês, mais Total e Média por mês. Última linha = total.
    """
    hist = historico_categorias(inicio, fim)
    meses = [m["mes"] for m in hist["meses"]]
    qtd = len(meses) or 1

    linhas = []
    for c in hist["categorias"]:
        linhas.append([c["nome"], *(_numero(v) for v in c["valores"]),
                       _numero(c["total"]), _numero(c["total"] / qtd)])
    total_geral = sum(hist["totais"])
    linhas.append(["Total", *(_numero(v) for v in hist["totais"]),
                   _numero(total_geral), _numero(total_geral / qtd)])

    # Cabeçalho dos meses no formato mm/aaaa
    return _gerar_csv(
        ["Categoria", *(f"{m[5:]}/{m[:4]}" for m in meses), "Total", "Média por mês"],
        linhas,
    )

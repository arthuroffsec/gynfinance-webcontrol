"""
rotas/api_relatorios.py
Endpoints de relatórios. Só repassam para servicos/relatorios.py.

URLs:
  GET /api/relatorios/painel?data_inicio=AAAA-MM-DD&data_fim=AAAA-MM-DD
      -> tudo que o painel precisa (padrão: mês atual)
  GET /api/relatorios/calendario?mes=AAAA-MM
      -> gasto e situação de cada dia do mês (padrão: mês atual)
"""

import calendar
from datetime import date

from flask import Blueprint, jsonify, request

from servicos import relatorios as servico
from servicos.orcamento import mes_valido

bp = Blueprint("api_relatorios", __name__, url_prefix="/api/relatorios")


def ler_periodo():
    """
    Lê data_inicio/data_fim da URL. Sem datas, usa o mês atual inteiro.
    Também usada por api_analises.py e api_exportar.py.
    Retorna (inicio, fim, None) ou (None, None, "mensagem de erro").
    """
    hoje = date.today()
    padrao_inicio = hoje.replace(day=1)
    padrao_fim = hoje.replace(day=calendar.monthrange(hoje.year, hoje.month)[1])

    try:
        inicio = date.fromisoformat(request.args.get("data_inicio") or padrao_inicio.isoformat())
        fim = date.fromisoformat(request.args.get("data_fim") or padrao_fim.isoformat())
    except ValueError:
        return None, None, "Datas inválidas (use AAAA-MM-DD)."
    if inicio > fim:
        return None, None, "A data inicial é depois da final."
    if (fim - inicio).days > 366 * 5:
        return None, None, "Período muito longo (máximo 5 anos)."
    return inicio.isoformat(), fim.isoformat(), None


@bp.get("/calendario")
def calendario():
    """Calendário de um mês (?mes=AAAA-MM; padrão: mês atual de verdade)."""
    mes = request.args.get("mes") or date.today().strftime("%Y-%m")
    if not mes_valido(mes):
        return jsonify({"erro": "Mês inválido (use AAAA-MM)."}), 400
    return jsonify(servico.calendario(mes))


@bp.get("/painel")
def painel():
    """Dados completos do painel para o período pedido."""
    inicio, fim, erro = ler_periodo()
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(servico.painel(inicio, fim))

"""
rotas/api_analises.py
Endpoints da página Análises. Só repassam para servicos/analises.py.

URLs:
  GET /api/analises?data_inicio=AAAA-MM-DD&data_fim=AAAA-MM-DD&limite=10
      -> médias por categoria, histórico categoria x mês e top gastos
  GET /api/analises/comparar?mes=AAAA-MM&com=AAAA-MM&ate_dia=12
      -> comparação entre dois meses (com = mês anterior se vazio;
         ate_dia vazio = meses inteiros)
"""

from datetime import date

from flask import Blueprint, jsonify, request

from rotas.api_relatorios import ler_periodo
from servicos import analises as servico
from servicos.orcamento import mes_valido

bp = Blueprint("api_analises", __name__, url_prefix="/api/analises")

LIMITES_PERMITIDOS = (5, 10, 20, 50)


@bp.get("")
def analises():
    """Blocos de análise do período pedido."""
    inicio, fim, erro = ler_periodo()
    if erro:
        return jsonify({"erro": erro}), 400
    limite = request.args.get("limite", type=int, default=10)
    if limite not in LIMITES_PERMITIDOS:
        return jsonify({"erro": "Quantidade inválida (use 5, 10, 20 ou 50)."}), 400
    return jsonify(servico.analises(inicio, fim, limite))


@bp.get("/comparar")
def comparar():
    """Compara dois meses, opcionalmente só até o mesmo dia."""
    mes = request.args.get("mes") or date.today().strftime("%Y-%m")
    com = request.args.get("com") or None
    if not mes_valido(mes) or (com and not mes_valido(com)):
        return jsonify({"erro": "Mês inválido (use AAAA-MM)."}), 400

    ate_dia = request.args.get("ate_dia") or None
    if ate_dia is not None:
        try:
            ate_dia = int(ate_dia)
        except ValueError:
            ate_dia = 0
        if not 1 <= ate_dia <= 31:
            return jsonify({"erro": "O dia de corte precisa ser de 1 a 31."}), 400

    return jsonify(servico.comparar_meses(mes, com, ate_dia))

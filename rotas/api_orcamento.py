"""
rotas/api_orcamento.py
Endpoints do orçamento. Só repassam para servicos/orcamento.py.

URLs:
  GET    /api/orcamento?mes=AAAA-MM        -> orçamento calculado do mês (padrão: mês atual)
  PUT    /api/orcamento                    -> salva {"mes": "AAAA-MM", "valores": {"1": 300, ...}}
  POST   /api/orcamento/copiar             -> copia do mês anterior {"mes": "AAAA-MM"}
  POST   /api/orcamento/remanejar          -> {"mes", "categoria_origem_id", "categoria_destino_id", "valor"}
  DELETE /api/orcamento/remanejar/<id>     -> desfaz um remanejamento
  PUT    /api/orcamento/modo               -> {"modo": "proximo_dia" | "semana" | "mes"}
"""

from datetime import date

from flask import Blueprint, jsonify, request

from servicos import configuracoes
from servicos import orcamento as servico

bp = Blueprint("api_orcamento", __name__, url_prefix="/api/orcamento")


@bp.get("")
def consultar():
    """Devolve o orçamento do mês pedido, com todos os cálculos."""
    mes = request.args.get("mes") or date.today().strftime("%Y-%m")
    if not servico.mes_valido(mes):
        return jsonify({"erro": "Mês inválido (use AAAA-MM)."}), 400
    return jsonify(servico.calcular_orcamento(mes))


@bp.put("")
def salvar():
    """Salva os valores mensais de todas as categorias enviadas."""
    dados = request.get_json(silent=True) or {}
    salvos, erro = servico.salvar_orcamento(dados.get("mes"), dados.get("valores"))
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"mensagem": f"Orçamento salvo ({salvos} categoria(s) com valor)."})


@bp.post("/copiar")
def copiar():
    """Copia o orçamento do mês anterior para o mês informado."""
    dados = request.get_json(silent=True) or {}
    copiados, erro = servico.copiar_mes_anterior(dados.get("mes"))
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"mensagem": f"{copiados} categoria(s) copiada(s) do mês anterior."})


@bp.post("/remanejar")
def remanejar():
    """Move parte do orçamento de uma categoria para outra."""
    mensagem, erro = servico.remanejar(request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"mensagem": mensagem}), 201


@bp.delete("/remanejar/<int:remanejamento_id>")
def desfazer_remanejamento(remanejamento_id):
    """Apaga um remanejamento."""
    mensagem, erro = servico.desfazer_remanejamento(remanejamento_id)
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify({"mensagem": mensagem})


@bp.put("/modo")
def mudar_modo():
    """Salva para onde vão as sobras/excessos: próximo dia, semana ou mês."""
    dados = request.get_json(silent=True) or {}
    modo, erro = configuracoes.salvar("modo_redistribuicao", dados.get("modo"))
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"modo": modo})

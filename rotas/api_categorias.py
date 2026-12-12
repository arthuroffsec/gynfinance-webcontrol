"""
rotas/api_categorias.py
URLs:
  GET /api/categorias               -> todas as categorias
  GET /api/categorias?tipo=despesa  -> só as de despesa (ou receita)
  PUT /api/categorias/<id>/fixa     -> {"fixa": true|false} marca/desmarca categoria fixa
"""

from flask import Blueprint, jsonify, request

from servicos import categorias as servico

bp = Blueprint("api_categorias", __name__, url_prefix="/api/categorias")


@bp.get("")
def listar():
    """Lista categorias, com filtro opcional por tipo."""
    return jsonify(servico.listar_categorias(request.args.get("tipo")))


@bp.put("/<int:categoria_id>/fixa")
def definir_fixa(categoria_id):
    """Marca ou desmarca a categoria como fixa (fora do limite diário/semanal)."""
    dados = request.get_json(silent=True) or {}
    if not isinstance(dados.get("fixa"), bool):
        return jsonify({"erro": "Envie fixa: true ou false."}), 400
    categoria, erro = servico.definir_fixa(categoria_id, dados["fixa"])
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(categoria)

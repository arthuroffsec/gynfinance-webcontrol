"""
rotas/api_categorias.py
URLs:
  GET    /api/categorias                       -> categorias ativas
  GET    /api/categorias?tipo=despesa          -> só as de despesa (ou receita)
  GET    /api/categorias?incluir_arquivadas=1  -> inclui as arquivadas
  POST   /api/categorias                       -> cria {"nome", "tipo", "cor", "fixa"}
  PUT    /api/categorias/<id>                  -> edita {"nome", "cor", "fixa"}
  DELETE /api/categorias/<id>                  -> apaga ou arquiva (se já foi usada)
  PUT    /api/categorias/<id>/fixa             -> {"fixa": true|false} marca/desmarca categoria fixa
"""

from flask import Blueprint, jsonify, request

from servicos import categorias as servico

bp = Blueprint("api_categorias", __name__, url_prefix="/api/categorias")


@bp.get("")
def listar():
    """Lista categorias, com filtro opcional por tipo."""
    incluir = request.args.get("incluir_arquivadas") in ("1", "true")
    return jsonify(servico.listar_categorias(request.args.get("tipo"), incluir_arquivadas=incluir))


@bp.post("")
def criar():
    """Cria uma categoria nova."""
    categoria, erro = servico.criar_categoria(request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(categoria), 201


@bp.put("/<int:categoria_id>")
def editar(categoria_id):
    """Altera nome, cor e fixa."""
    categoria, erro = servico.editar_categoria(categoria_id, request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(categoria)


@bp.delete("/<int:categoria_id>")
def remover(categoria_id):
    """Apaga a categoria, ou arquiva se ela já tem histórico."""
    mensagem, erro = servico.remover_categoria(categoria_id)
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify({"mensagem": mensagem})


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

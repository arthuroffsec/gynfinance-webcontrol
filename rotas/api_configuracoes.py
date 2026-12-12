"""
rotas/api_configuracoes.py
Endpoints das preferências do sistema (servicos/configuracoes.py).

URLs:
  GET /api/configuracoes            -> todas as configurações atuais
  PUT /api/configuracoes/<chave>    -> {"valor": "..."} salva uma configuração
                                       ex.: PUT /api/configuracoes/tema  {"valor": "verde"}
"""

from flask import Blueprint, jsonify, request

from servicos import configuracoes as servico

bp = Blueprint("api_configuracoes", __name__, url_prefix="/api/configuracoes")


@bp.get("")
def listar():
    """Devolve todas as configurações."""
    return jsonify(servico.obter_todas())


@bp.put("/<chave>")
def salvar(chave):
    """Salva o valor de uma configuração (só valores permitidos)."""
    dados = request.get_json(silent=True) or {}
    valor, erro = servico.salvar(chave, dados.get("valor"))
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({chave: valor})

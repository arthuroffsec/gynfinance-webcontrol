"""
rotas/api_transacoes.py
Endpoints da API de lançamentos. Só repassam para servicos/transacoes.py.

URLs:
  GET    /api/transacoes?data_inicio=&data_fim=&tipo=&categoria_id=&conta_id=&busca=
  POST   /api/transacoes                         -> cria (ou várias parcelas); devolve {criados, avisos}
  PUT    /api/transacoes/<id>                    -> edita um lançamento; devolve o lançamento + avisos
  DELETE /api/transacoes/<id>?todas_parcelas=1   -> exclui (e opcionalmente as outras parcelas)
"""

from flask import Blueprint, jsonify, request

from servicos import transacoes as servico
from servicos.orcamento import avisos_da_categoria

bp = Blueprint("api_transacoes", __name__, url_prefix="/api/transacoes")


def _avisos(transacao):
    """
    Se o lançamento for uma despesa, devolve os avisos de orçamento
    (dia/semana/mês estourado) da categoria dele, no mês da data.
    """
    if transacao["tipo"] != "despesa":
        return []
    return avisos_da_categoria(transacao["categoria_id"], transacao["data"])


@bp.get("")
def listar():
    """Lista lançamentos usando os filtros da URL (request.args)."""
    return jsonify(servico.listar_transacoes(request.args))


@bp.post("")
def criar():
    """Cria um lançamento a partir do JSON enviado pelo formulário."""
    criados, erro = servico.criar_transacao(request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    # Avisos olham a 1ª parcela (a do mês da compra)
    return jsonify({"criados": criados, "avisos": _avisos(criados[0])}), 201


@bp.put("/<int:transacao_id>")
def atualizar(transacao_id):
    """Edita o lançamento indicado na URL."""
    transacao, erro = servico.atualizar_transacao(transacao_id, request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({**transacao, "avisos": _avisos(transacao)})


@bp.delete("/<int:transacao_id>")
def excluir(transacao_id):
    """Exclui o lançamento; ?todas_parcelas=1 apaga a compra parcelada inteira."""
    todas = request.args.get("todas_parcelas") == "1"
    mensagem, erro = servico.excluir_transacao(transacao_id, todas)
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify({"mensagem": mensagem})

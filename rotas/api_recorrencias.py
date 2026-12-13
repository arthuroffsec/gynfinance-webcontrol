"""
rotas/api_recorrencias.py
Endpoints dos lançamentos recorrentes. Só repassam para servicos/recorrencias.py.

URLs:
  GET    /api/recorrencias                 -> todas, com frequência em texto e próxima data
  GET    /api/recorrencias/pendentes       -> ocorrências "Para lançar" (atrasadas, hoje e próximos dias)
  POST   /api/recorrencias                 -> cria {descricao, valor, tipo, categoria_id, conta_id,
                                              conta_destino_id, frequencia, data_inicio, data_fim, observacao}
  PUT    /api/recorrencias/<id>            -> edita (mesmos campos)
  PUT    /api/recorrencias/<id>/ativa      -> {"ativa": true|false} pausa ou retoma
  DELETE /api/recorrencias/<id>            -> remove (lançamentos já feitos ficam)
  POST   /api/recorrencias/<id>/lancar     -> {data_prevista, valor?, data?} -> {criado, avisos}
  POST   /api/recorrencias/<id>/pular      -> {data_prevista}
"""

from flask import Blueprint, jsonify, request

from servicos import recorrencias as servico
from servicos.orcamento import avisos_da_categoria

bp = Blueprint("api_recorrencias", __name__, url_prefix="/api/recorrencias")


def _corpo():
    """JSON enviado pela tela (ou {} se não veio nada)."""
    return request.get_json(silent=True) or {}


@bp.get("")
def listar():
    """Lista todas as recorrências."""
    return jsonify(servico.listar_recorrencias())


@bp.get("/pendentes")
def listar_pendentes():
    """O que está para lançar."""
    return jsonify(servico.pendentes())


@bp.post("")
def criar():
    """Cria uma recorrência."""
    recorrencia, erro = servico.criar_recorrencia(_corpo())
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(recorrencia), 201


@bp.put("/<int:recorrencia_id>")
def editar(recorrencia_id):
    """Edita a recorrência indicada na URL."""
    recorrencia, erro = servico.editar_recorrencia(recorrencia_id, _corpo())
    if erro:
        return jsonify({"erro": erro}), 404 if erro.endswith("não encontrada.") else 400
    return jsonify(recorrencia)


@bp.put("/<int:recorrencia_id>/ativa")
def ativar(recorrencia_id):
    """Pausa ou retoma."""
    recorrencia, erro = servico.definir_ativa(recorrencia_id, bool(_corpo().get("ativa")))
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify(recorrencia)


@bp.delete("/<int:recorrencia_id>")
def remover(recorrencia_id):
    """Remove a recorrência."""
    mensagem, erro = servico.remover_recorrencia(recorrencia_id)
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify({"mensagem": mensagem})


@bp.post("/<int:recorrencia_id>/lancar")
def lancar(recorrencia_id):
    """Lança uma ocorrência; devolve o lançamento e os avisos de orçamento (se for despesa)."""
    criado, erro = servico.lancar(recorrencia_id, _corpo())
    if erro:
        return jsonify({"erro": erro}), 404 if erro.endswith("não encontrada.") else 400
    avisos = avisos_da_categoria(criado["categoria_id"], criado["data"]) if criado["tipo"] == "despesa" else []
    return jsonify({"criado": criado, "avisos": avisos}), 201


@bp.post("/<int:recorrencia_id>/pular")
def pular(recorrencia_id):
    """Pula uma ocorrência."""
    mensagem, erro = servico.pular(recorrencia_id, _corpo())
    if erro:
        return jsonify({"erro": erro}), 404 if erro.endswith("não encontrada.") else 400
    return jsonify({"mensagem": mensagem})

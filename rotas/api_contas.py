"""
rotas/api_contas.py
Endpoints (URLs) da API de contas. Só recebem o pedido, chamam servicos/contas.py
e devolvem JSON. Toda a regra de negócio fica no serviço.

URLs:
  GET    /api/contas            -> lista contas + resumo
  POST   /api/contas            -> cria conta
  PUT    /api/contas/<id>       -> edita conta
  DELETE /api/contas/<id>       -> exclui (ou arquiva) conta
"""

from flask import Blueprint, jsonify, request

from servicos import contas as servico

# Blueprint = um "pedaço" do app que é registrado no app.py
bp = Blueprint("api_contas", __name__, url_prefix="/api/contas")


@bp.get("")
def listar():
    """Devolve todas as contas ativas e os totais gerais."""
    return jsonify({
        "contas": servico.listar_contas(),
        "resumo": servico.resumo_patrimonio(),
    })


@bp.post("")
def criar():
    """Cria uma conta com os dados enviados pelo formulário (JSON)."""
    conta, erro = servico.criar_conta(request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400   # 400 = dado inválido
    return jsonify(conta), 201                # 201 = criado com sucesso


@bp.put("/<int:conta_id>")
def atualizar(conta_id):
    """Edita a conta indicada na URL."""
    conta, erro = servico.atualizar_conta(conta_id, request.get_json(silent=True) or {})
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify(conta)


@bp.delete("/<int:conta_id>")
def excluir(conta_id):
    """Exclui a conta (ou arquiva, se tiver lançamentos)."""
    return jsonify({"mensagem": servico.excluir_conta(conta_id)})

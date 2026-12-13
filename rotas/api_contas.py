"""
rotas/api_contas.py
Endpoints (URLs) da API de contas. Só recebem o pedido, chamam servicos/contas.py
e devolvem JSON. Toda a regra de negócio fica no serviço.

URLs:
  GET    /api/contas            -> lista contas + resumo
  POST   /api/contas            -> cria conta
  PUT    /api/contas/<id>       -> edita conta
  DELETE /api/contas/<id>       -> exclui (ou arquiva) conta
  GET    /api/contas/<id>/faturas -> faturas do cartão separadas pelo ciclo, com os lançamentos
"""

from flask import Blueprint, jsonify, request

from servicos import contas as servico
from servicos import faturas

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


@bp.get("/<int:conta_id>/faturas")
def listar_faturas(conta_id):
    """Faturas do cartão (da mais nova para a mais antiga)."""
    conta = servico.buscar_conta(conta_id)
    if not conta or conta["tipo"] != "credito":
        return jsonify({"erro": "Cartão não encontrado."}), 404
    if not conta["dia_fechamento"]:
        return jsonify({"erro": "Informe o dia de fechamento do cartão (em Editar) para separar as faturas."}), 400
    return jsonify({"cartao": conta, **faturas.listar_faturas(conta)})

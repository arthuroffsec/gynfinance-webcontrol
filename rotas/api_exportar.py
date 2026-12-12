"""
rotas/api_exportar.py
Downloads em CSV. Só repassam para servicos/exportar.py.

URLs:
  GET /api/exportar/lancamentos.csv?data_inicio=&data_fim=&tipo=&categoria_id=&conta_id=&busca=
      -> lançamentos (mesmos filtros da tela de Lançamentos; sem datas = tudo)
  GET /api/exportar/categorias.csv?data_inicio=&data_fim=
      -> tabela categoria x mês das Análises (sem datas = mês atual)
"""

from datetime import date

from flask import Blueprint, Response, jsonify, request

from rotas.api_relatorios import ler_periodo
from servicos import exportar as servico

bp = Blueprint("api_exportar", __name__, url_prefix="/api/exportar")


def _arquivo(conteudo, nome):
    """Resposta que o navegador baixa como arquivo (em vez de abrir na tela)."""
    return Response(
        conteudo,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


@bp.get("/lancamentos.csv")
def lancamentos():
    """Lançamentos filtrados, em CSV."""
    # Valida as datas só se vieram (sem datas = exporta tudo)
    for campo in ("data_inicio", "data_fim"):
        valor = request.args.get(campo)
        if valor:
            try:
                date.fromisoformat(valor)
            except ValueError:
                return jsonify({"erro": "Datas inválidas (use AAAA-MM-DD)."}), 400

    inicio = request.args.get("data_inicio") or "inicio"
    fim = request.args.get("data_fim") or date.today().isoformat()
    return _arquivo(servico.csv_lancamentos(request.args), f"lancamentos_{inicio}_a_{fim}.csv")


@bp.get("/categorias.csv")
def categorias():
    """Gasto de cada categoria mês a mês, em CSV."""
    inicio, fim, erro = ler_periodo()
    if erro:
        return jsonify({"erro": erro}), 400
    return _arquivo(servico.csv_categorias_por_mes(inicio, fim), f"categorias_por_mes_{inicio}_a_{fim}.csv")

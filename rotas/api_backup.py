"""
rotas/api_backup.py
Endpoints de backup. Só repassam para servicos/backup.py.

URLs:
  GET    /api/backup                    -> lista os backups e a pasta onde ficam
  POST   /api/backup                    -> faz um backup agora (manual)
  GET    /api/backup/<nome>/baixar      -> baixa o arquivo do backup
  POST   /api/backup/<nome>/restaurar   -> troca os dados atuais pelos do backup
  DELETE /api/backup/<nome>             -> apaga o backup
  POST   /api/backup/importar           -> envia um arquivo .db (campo "arquivo")
"""

from flask import Blueprint, jsonify, request, send_file

from servicos import backup as servico

bp = Blueprint("api_backup", __name__, url_prefix="/api/backup")


@bp.get("")
def listar():
    """Lista de backups + caminho da pasta."""
    return jsonify(servico.listar_backups())


@bp.post("")
def criar():
    """Backup manual do banco atual."""
    return jsonify({"backup": servico.criar_backup("manual"), "mensagem": "Backup feito."}), 201


@bp.get("/<nome>/baixar")
def baixar(nome):
    """Download do arquivo (o navegador salva em Downloads)."""
    caminho = servico.caminho_backup(nome)
    if not caminho:
        return jsonify({"erro": "Backup não encontrado."}), 404
    return send_file(caminho, as_attachment=True, download_name=nome)


@bp.post("/<nome>/restaurar")
def restaurar(nome):
    """Restaura o backup (o estado atual é salvo antes)."""
    mensagem, erro = servico.restaurar_backup(nome)
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"mensagem": mensagem})


@bp.delete("/<nome>")
def excluir(nome):
    """Apaga o backup."""
    mensagem, erro = servico.excluir_backup(nome)
    if erro:
        return jsonify({"erro": erro}), 404
    return jsonify({"mensagem": mensagem})


@bp.post("/importar")
def importar():
    """Recebe um arquivo .db enviado pelo formulário da tela de Backup."""
    backup, erro = servico.importar_backup(request.files.get("arquivo"))
    if erro:
        return jsonify({"erro": erro}), 400
    return jsonify({"backup": backup,
                    "mensagem": "Arquivo importado. Para usar esses dados, clique em \"Restaurar\" na lista."}), 201

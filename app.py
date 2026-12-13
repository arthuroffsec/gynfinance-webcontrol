"""
app.py
Ponto de partida do sistema. Rode com:  python app.py
Depois abra no navegador:  http://localhost:5000

O que este arquivo faz:
  1. Cria o app Flask.
  2. Garante que o banco de dados existe (cria tabelas na 1ª vez)
     e faz o backup automático do dia.
  3. Registra as rotas da API (pasta rotas/).
  4. Define as rotas das PÁGINAS (templates/).
  5. Trata erros (página/endereço inexistente, arquivo grande demais...)
     com mensagens em português.
"""

from datetime import date

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from banco.conexao import inicializar_banco
from rotas import (api_analises, api_backup, api_categorias, api_configuracoes, api_contas,
                   api_exportar, api_orcamento, api_recorrencias, api_relatorios, api_transacoes)
from servicos import backup, configuracoes

# --- 1. Cria o app ---
app = Flask(__name__)
app.json.ensure_ascii = False  # JSON com acentos legíveis ("Alimentação" e não "Alimentação")
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024   # maior arquivo aceito no upload: 100 MB

# --- 2. Cria/atualiza o banco antes de qualquer coisa ---
inicializar_banco()
backup.backup_automatico()
_dia_do_ultimo_backup = date.today()


@app.before_request
def backup_do_dia():
    """
    Se o app ficou aberto de um dia para o outro, o primeiro uso do novo dia
    faz o backup automático desse dia (no máximo um por dia).
    """
    global _dia_do_ultimo_backup
    if date.today() != _dia_do_ultimo_backup:
        _dia_do_ultimo_backup = date.today()
        backup.backup_automatico()


# --- 3. Registra as APIs (cada arquivo em rotas/ é um Blueprint) ---
app.register_blueprint(api_contas.bp)
app.register_blueprint(api_categorias.bp)
app.register_blueprint(api_transacoes.bp)
app.register_blueprint(api_recorrencias.bp)
app.register_blueprint(api_orcamento.bp)
app.register_blueprint(api_relatorios.bp)
app.register_blueprint(api_configuracoes.bp)
app.register_blueprint(api_analises.bp)
app.register_blueprint(api_exportar.bp)
app.register_blueprint(api_backup.bp)


# --- Variáveis disponíveis em TODOS os templates (usadas no base.html) ---
@app.context_processor
def variaveis_globais():
    """
    O tema salvo vai direto no <html data-tema="...">, assim a página já
    abre com as cores certas (sem "piscar" no tema claro antes de trocar).
    """
    return {
        "tema": configuracoes.obter("tema"),
        "temas": configuracoes.NOMES_TEMAS,
    }


# --- 4. Páginas ---
# Cada página tem um "menu_ativo" para destacar o item certo no menu do base.html.
@app.get("/")
def pagina_painel():
    """Página inicial: painel com resumo, gráficos e filtro de período."""
    return render_template("painel.html", menu_ativo="painel")


@app.get("/contas")
def pagina_contas():
    """Cadastro de contas e cartões."""
    return render_template("contas.html", menu_ativo="contas")


@app.get("/lancamentos")
def pagina_lancamentos():
    """Registrar e consultar gastos, receitas e transferências."""
    return render_template("lancamentos.html", menu_ativo="lancamentos")


@app.get("/orcamento")
def pagina_orcamento():
    """Orçamento do mês por categoria (fixa ou diária) e o card "Hoje"."""
    return render_template("orcamento.html", menu_ativo="orcamento")


@app.get("/calendario")
def pagina_calendario():
    """Calendário do mês com o gasto de cada dia."""
    return render_template("calendario.html", menu_ativo="calendario")


@app.get("/analises")
def pagina_analises():
    """Comparação entre meses, médias por categoria, histórico e top gastos."""
    return render_template("analises.html", menu_ativo="analises")


@app.get("/backup")
def pagina_backup():
    """Fazer, baixar, importar e restaurar backups do banco."""
    return render_template("backup.html", menu_ativo="backup")


# --- 5. Erros com mensagem amigável ---
# Na API (/api/...) a resposta é JSON {"erro": "..."}, que as telas mostram;
# nas páginas, aparece a página templates/erro.html.
MENSAGENS_ERRO = {
    404: "Página ou endereço não encontrado.",
    405: "Essa operação não é permitida neste endereço.",
    413: "Arquivo grande demais (máximo 100 MB).",
    500: "Erro inesperado no servidor. Os detalhes aparecem no terminal onde o app está rodando.",
}


def _responder_erro(codigo):
    """Monta a resposta de erro certa para a API (JSON) ou para as páginas (HTML)."""
    mensagem = MENSAGENS_ERRO.get(codigo, "Não foi possível completar o pedido.")
    if request.path.startswith("/api/"):
        return jsonify({"erro": mensagem}), codigo
    return render_template("erro.html", codigo=codigo, mensagem=mensagem, menu_ativo=None), codigo


@app.errorhandler(HTTPException)
def erro_http(erro):
    """404, 405, 413...: erros "conhecidos" do Flask."""
    return _responder_erro(erro.code)


@app.errorhandler(Exception)
def erro_inesperado(erro):
    """Qualquer outro erro (bug). Mostra mensagem amigável e registra o detalhe no terminal."""
    app.logger.exception(erro)
    return _responder_erro(500)


# --- Inicia o servidor só quando o arquivo é executado diretamente ---
if __name__ == "__main__":
    # debug=True recarrega sozinho quando você salva um arquivo
    app.run(debug=True)

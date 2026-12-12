"""
app.py
Ponto de partida do sistema. Rode com:  python app.py
Depois abra no navegador:  http://localhost:5000

O que este arquivo faz:
  1. Cria o app Flask.
  2. Garante que o banco de dados existe (cria tabelas na 1ª vez).
  3. Registra as rotas da API (pasta rotas/).
  4. Define as rotas das PÁGINAS (templates/).
"""

from flask import Flask, render_template

from banco.conexao import inicializar_banco
from rotas import (api_analises, api_categorias, api_configuracoes, api_contas,
                   api_exportar, api_orcamento, api_relatorios, api_transacoes)
from servicos import configuracoes

# --- 1. Cria o app ---
app = Flask(__name__)
app.json.ensure_ascii = False  # JSON com acentos legíveis ("Alimentação" e não "Alimentação")

# --- 2. Cria/atualiza o banco antes de qualquer coisa ---
inicializar_banco()

# --- 3. Registra as APIs (cada arquivo em rotas/ é um Blueprint) ---
app.register_blueprint(api_contas.bp)
app.register_blueprint(api_categorias.bp)
app.register_blueprint(api_transacoes.bp)
app.register_blueprint(api_orcamento.bp)
app.register_blueprint(api_relatorios.bp)
app.register_blueprint(api_configuracoes.bp)
app.register_blueprint(api_analises.bp)
app.register_blueprint(api_exportar.bp)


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
    """Orçamento mensal por categoria e quanto pode gastar hoje."""
    return render_template("orcamento.html", menu_ativo="orcamento")


@app.get("/calendario")
def pagina_calendario():
    """Calendário do mês com o gasto de cada dia."""
    return render_template("calendario.html", menu_ativo="calendario")


@app.get("/analises")
def pagina_analises():
    """Comparação entre meses, médias por categoria, histórico e top gastos."""
    return render_template("analises.html", menu_ativo="analises")


# --- Inicia o servidor só quando o arquivo é executado diretamente ---
if __name__ == "__main__":
    # debug=True recarrega sozinho quando você salva um arquivo
    app.run(debug=True)

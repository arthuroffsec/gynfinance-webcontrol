"""
servicos/backup.py
Cópias de segurança do banco (financeiro.db). Usado por rotas/api_backup.py e app.py.

Onde ficam: banco/backups/  (fora do git, igual ao banco)
Nome do arquivo: financeiro_AAAA-MM-DD_HH-MM-SS_<tipo>.db
Tipos:
  manual           -> você clicou em "Fazer backup agora"
  automatico       -> feito sozinho, 1 por dia, ao usar o app (guarda os últimos 30)
  antes-restaurar  -> feito sozinho logo antes de restaurar outro backup (guarda os últimos 10),
                      para dar para voltar atrás se restaurou o arquivo errado
  importado        -> arquivo .db enviado por você (ex.: de outro computador)

A cópia usa a função de backup do próprio SQLite (con.backup), que gera um
arquivo consistente mesmo se o banco estiver em uso naquele momento.
"""

import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

import banco.conexao as conexao

TIPOS = ("manual", "automatico", "antes-restaurar", "importado")
NOMES_TIPO = {
    "manual": "Manual",
    "automatico": "Automático",
    "antes-restaurar": "Antes de restaurar",
    "importado": "Importado",
}
# Quantos backups de cada tipo automático são mantidos (os mais antigos são apagados).
# Backups manuais e importados nunca são apagados sozinhos.
MANTER = {"automatico": 30, "antes-restaurar": 10}

# Só aceita nomes neste formato: impede pedir arquivos fora da pasta (ex.: "../app.py")
PADRAO_NOME = re.compile(
    r"^financeiro_(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})_(" + "|".join(TIPOS) + r")(?:_(\d+))?\.db$"
)

# Tabelas que um backup deste sistema precisa ter
TABELAS_OBRIGATORIAS = {"contas", "categorias", "transacoes", "orcamentos"}


def pasta_backups():
    """
    Pasta dos backups: banco/backups/ ao lado do banco em uso.
    (Calculada na hora: nos testes o banco é temporário e os backups também.)
    """
    pasta = Path(conexao.ARQUIVO_BANCO).parent / "backups"
    pasta.mkdir(exist_ok=True)
    return pasta


def caminho_backup(nome):
    """Caminho do backup 'nome' se o nome for válido e o arquivo existir; senão None."""
    if not PADRAO_NOME.match(nome or ""):
        return None
    caminho = pasta_backups() / nome
    return caminho if caminho.is_file() else None


def _ordem(caminho):
    """
    Chave para ordenar backups do mais antigo para o mais novo: (dia, hora, contador).
    Não dá para ordenar pelo nome puro: "..._manual_2.db" (feito depois, no mesmo
    segundo) ficaria ANTES de "..._manual.db" na ordem alfabética.
    """
    dia, hora, _, contador = PADRAO_NOME.match(caminho.name).groups()
    # Último desempate: o momento exato em que o arquivo foi gravado
    return dia, hora, int(contador or 1), caminho.stat().st_mtime_ns


def _novo_nome(tipo):
    """financeiro_2026-12-12_15-30-00_manual.db (com _2, _3... se já existir no mesmo segundo)."""
    base = f"financeiro_{datetime.now():%Y-%m-%d_%H-%M-%S}_{tipo}"
    nome, contador = f"{base}.db", 2
    while (pasta_backups() / nome).exists():
        nome, contador = f"{base}_{contador}.db", contador + 1
    return nome


def _copiar_banco(origem, destino):
    """Copia um banco SQLite inteiro para outro (o destino é sobrescrito)."""
    con_origem = sqlite3.connect(origem)
    con_destino = sqlite3.connect(destino)
    try:
        con_origem.backup(con_destino)
    finally:
        con_destino.close()
        con_origem.close()


def _conferir_banco(caminho):
    """
    Confere se um arquivo é um banco deste sistema, sem estragos.
    Retorna (quantidade_de_lancamentos, None) ou (None, "mensagem de erro").
    """
    # Todo arquivo SQLite começa com estes 16 bytes
    with open(caminho, "rb") as arquivo:
        if arquivo.read(16) != b"SQLite format 3\x00":
            return None, "O arquivo não é um banco de dados SQLite."
    try:
        # mode=ro: abre só para leitura (não altera o arquivo conferido).
        # as_uri() monta "file:///B:/PROGRAMA%C3%87%C3%83O/..." (acentos e barras do Windows certos)
        con = sqlite3.connect(Path(caminho).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return None, "O arquivo está corrompido."
            tabelas = {l[0] for l in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            faltando = TABELAS_OBRIGATORIAS - tabelas
            if faltando:
                return None, "O arquivo não é um backup deste sistema (faltam tabelas: " + ", ".join(sorted(faltando)) + ")."
            return con.execute("SELECT COUNT(*) FROM transacoes").fetchone()[0], None
        finally:
            con.close()
    except sqlite3.DatabaseError:
        return None, "Não foi possível ler o arquivo (não é um banco válido)."


def _descrever(caminho):
    """Informações de um backup para a lista da tela."""
    achado = PADRAO_NOME.match(caminho.name)
    dia, hora, tipo, _ = achado.groups()
    lancamentos, erro = _conferir_banco(caminho)
    return {
        "nome": caminho.name,
        "tipo": tipo,
        "tipo_nome": NOMES_TIPO[tipo],
        "criado_em": f"{dia}T{hora.replace('-', ':')}",
        "tamanho": caminho.stat().st_size,
        "lancamentos": lancamentos,
        "erro": erro,      # backup estragado aparece na lista com o aviso
    }


# =====================================================================
# Operações
# =====================================================================

def listar_backups():
    """Backups da pasta, do mais novo para o mais antigo, + o caminho da pasta."""
    arquivos = [c for c in pasta_backups().iterdir() if c.is_file() and PADRAO_NOME.match(c.name)]
    backups = [_descrever(c) for c in sorted(arquivos, key=_ordem, reverse=True)]
    return {"pasta": str(pasta_backups().resolve()), "backups": backups}


def criar_backup(tipo="manual"):
    """Copia o banco atual para a pasta de backups. Retorna as informações do novo backup."""
    if tipo not in TIPOS:
        raise ValueError("tipo de backup inválido")
    destino = pasta_backups() / _novo_nome(tipo)
    _copiar_banco(conexao.ARQUIVO_BANCO, destino)
    descricao = _descrever(destino)
    _limpar_antigos(tipo)
    return descricao


def _limpar_antigos(tipo):
    """Apaga os backups mais antigos de um tipo automático, mantendo os últimos MANTER[tipo]."""
    if tipo not in MANTER:
        return
    do_tipo = sorted(
        (c for c in pasta_backups().iterdir() if (m := PADRAO_NOME.match(c.name)) and m.group(3) == tipo),
        key=_ordem,
        reverse=True,
    )
    for antigo in do_tipo[MANTER[tipo]:]:
        antigo.unlink()


def backup_automatico(hoje=None):
    """
    Faz o backup automático do dia, se ainda não existe um de hoje.
    Chamado pelo app.py ao iniciar e no primeiro uso de cada dia.
    Retorna o backup criado ou None (já tinha um hoje / banco ainda não existe).
    """
    hoje = (hoje or date.today()).isoformat()
    if not Path(conexao.ARQUIVO_BANCO).exists():
        return None
    for c in pasta_backups().iterdir():
        achado = PADRAO_NOME.match(c.name)
        if achado and achado.group(3) == "automatico" and achado.group(1) == hoje:
            return None
    return criar_backup("automatico")


def restaurar_backup(nome):
    """
    Troca TODOS os dados atuais pelos do backup 'nome'.
    Antes, salva o estado atual como 'antes-restaurar' (dá para desfazer).
    Retorna (mensagem, None) ou (None, erro).
    """
    caminho = caminho_backup(nome)
    if not caminho:
        return None, "Backup não encontrado."
    _, erro = _conferir_banco(caminho)
    if erro:
        return None, erro

    seguranca = criar_backup("antes-restaurar")
    _copiar_banco(caminho, conexao.ARQUIVO_BANCO)
    conexao.inicializar_banco()   # backup de versão antiga recebe as colunas novas
    return (f"Backup restaurado. Os dados de antes foram guardados em \"{seguranca['nome']}\" "
            "(dá para voltar restaurando esse arquivo)."), None


def excluir_backup(nome):
    """Apaga um backup. Retorna (mensagem, None) ou (None, erro)."""
    caminho = caminho_backup(nome)
    if not caminho:
        return None, "Backup não encontrado."
    caminho.unlink()
    return "Backup excluído.", None


def importar_backup(arquivo):
    """
    Recebe um arquivo .db enviado pela tela (ex.: backup de outro computador),
    confere e guarda na pasta como 'importado'. Ele NÃO substitui os dados
    sozinho: depois é só clicar em "Restaurar" na lista.
    Retorna (backup, None) ou (None, erro).
    """
    if not arquivo or not arquivo.filename:
        return None, "Escolha um arquivo .db."
    if not arquivo.filename.lower().endswith(".db"):
        return None, "O arquivo precisa ter a extensão .db."

    destino = pasta_backups() / _novo_nome("importado")
    arquivo.save(destino)
    _, erro = _conferir_banco(destino)
    if erro:
        destino.unlink()     # não deixa arquivo inválido na pasta
        return None, erro
    return _descrever(destino), None

-- =====================================================================
-- schema.sql
-- Cria todas as tabelas do banco financeiro.db.
-- É executado por banco/conexao.py na primeira vez que o app roda.
-- "IF NOT EXISTS" garante que rodar de novo não apaga nada.
-- =====================================================================

-- ---------------------------------------------------------------------
-- CONTAS: onde o dinheiro está (conta corrente, cartão, dinheiro vivo...)
-- Ex.: "Nubank Conta"   tipo=corrente  saldo_inicial=200
--      "Nubank Cartão"  tipo=credito   limite=3000
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS contas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nome            TEXT    NOT NULL,
    -- Só aceita estes 4 tipos
    tipo            TEXT    NOT NULL CHECK (tipo IN ('corrente', 'credito', 'dinheiro', 'investimento')),
    saldo_inicial   REAL    NOT NULL DEFAULT 0,   -- saldo no momento do cadastro
    limite          REAL    NOT NULL DEFAULT 0,   -- usado só em cartão de crédito
    dia_fechamento  INTEGER,                      -- dia que a fatura fecha (crédito)
    dia_vencimento  INTEGER,                      -- dia que a fatura vence (crédito)
    ativa           INTEGER NOT NULL DEFAULT 1,   -- 1 = ativa, 0 = arquivada (não apaga histórico)
    criada_em       TEXT    NOT NULL DEFAULT (date('now', 'localtime'))
);

-- ---------------------------------------------------------------------
-- CATEGORIAS: classificação dos lançamentos (Alimentação, Salário...)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categorias (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nome    TEXT NOT NULL UNIQUE,
    tipo    TEXT NOT NULL CHECK (tipo IN ('despesa', 'receita')),
    cor     TEXT NOT NULL DEFAULT '#888888'   -- cor usada nos gráficos
    -- + coluna "fixa" (0/1), criada em banco/conexao.py (COLUNAS_NOVAS)
);

-- ---------------------------------------------------------------------
-- TRANSACOES: cada gasto, receita ou transferência entre contas.
-- valor é sempre POSITIVO; o "tipo" diz se entra ou sai dinheiro.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transacoes (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    data              TEXT    NOT NULL,          -- formato AAAA-MM-DD
    descricao         TEXT    NOT NULL,
    valor             REAL    NOT NULL CHECK (valor > 0),
    tipo              TEXT    NOT NULL CHECK (tipo IN ('despesa', 'receita', 'transferencia')),
    categoria_id      INTEGER REFERENCES categorias(id),
    conta_id          INTEGER NOT NULL REFERENCES contas(id),   -- conta de onde sai/entra
    conta_destino_id  INTEGER REFERENCES contas(id),            -- só para transferência
    parcela_atual     INTEGER,                                  -- ex.: 2  (de 10)
    total_parcelas    INTEGER,                                  -- ex.: 10
    grupo_parcela     TEXT,     -- código igual em todas as parcelas da mesma compra
    observacao        TEXT
);

-- Índice para acelerar filtros por data (gráficos, calendário)
CREATE INDEX IF NOT EXISTS idx_transacoes_data ON transacoes(data);

-- ---------------------------------------------------------------------
-- ORCAMENTOS: limite mensal por categoria.
-- Ex.: categoria Alimentação, mes '2026-12', valor_mensal 300
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orcamentos (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    categoria_id  INTEGER NOT NULL REFERENCES categorias(id),
    mes           TEXT    NOT NULL,              -- formato AAAA-MM
    valor_mensal  REAL    NOT NULL CHECK (valor_mensal >= 0),
    UNIQUE (categoria_id, mes)                   -- um orçamento por categoria por mês
);

-- ---------------------------------------------------------------------
-- REMANEJAMENTOS: move parte do orçamento de uma categoria para outra
-- no mesmo mês (ex.: tirar R$20 de Lazer para cobrir Alimentação que estourou).
-- O valor planejado em "orcamentos" não muda: o efetivo é calculado
--   efetivo = planejado + recebido - enviado
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS remanejamentos (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    mes                   TEXT    NOT NULL,                       -- AAAA-MM
    categoria_origem_id   INTEGER NOT NULL REFERENCES categorias(id),
    categoria_destino_id  INTEGER NOT NULL REFERENCES categorias(id),
    valor                 REAL    NOT NULL CHECK (valor > 0),
    observacao            TEXT,
    criado_em             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ---------------------------------------------------------------------
-- CONFIGURACOES: preferências do sistema, no formato chave -> valor.
-- Ex.: 'tema' -> 'escuro'
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS configuracoes (
    chave  TEXT PRIMARY KEY,
    valor  TEXT NOT NULL
);

-- ---------------------------------------------------------------------
-- RECORRENCIAS: lançamentos que se repetem (aluguel, salário, Netflix...).
-- Nada é lançado sozinho: no dia, a ocorrência aparece em "Para lançar"
-- e você confirma (ou pula). A data_inicio define o dia:
--   mensal = mesmo dia todo mês (31 vira o último dia em meses curtos)
--   semanal = mesmo dia da semana; anual = mesmo dia e mês
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recorrencias (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    descricao         TEXT    NOT NULL,
    valor             REAL    NOT NULL CHECK (valor > 0),
    tipo              TEXT    NOT NULL CHECK (tipo IN ('despesa', 'receita', 'transferencia')),
    categoria_id      INTEGER REFERENCES categorias(id),
    conta_id          INTEGER NOT NULL REFERENCES contas(id),
    conta_destino_id  INTEGER REFERENCES contas(id),
    frequencia        TEXT    NOT NULL CHECK (frequencia IN ('mensal', 'semanal', 'anual')),
    data_inicio       TEXT    NOT NULL,          -- AAAA-MM-DD (1ª ocorrência)
    data_fim          TEXT,                      -- opcional: última data possível
    ativa             INTEGER NOT NULL DEFAULT 1, -- 0 = pausada
    observacao        TEXT
);

-- ---------------------------------------------------------------------
-- RECORRENCIA_BAIXAS: o que já foi feito com cada ocorrência.
--   acao 'lancado' -> virou o lançamento transacao_id
--   acao 'pulado'  -> você escolheu não lançar naquela data
-- Ocorrência sem baixa = pendente ("Para lançar").
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recorrencia_baixas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    recorrencia_id  INTEGER NOT NULL REFERENCES recorrencias(id) ON DELETE CASCADE,
    data_prevista   TEXT    NOT NULL,             -- AAAA-MM-DD
    acao            TEXT    NOT NULL CHECK (acao IN ('lancado', 'pulado')),
    transacao_id    INTEGER REFERENCES transacoes(id) ON DELETE CASCADE,
    UNIQUE (recorrencia_id, data_prevista)
);

-- ---------------------------------------------------------------------
-- CATEGORIAS PADRÃO: inseridas só se ainda não existirem.
-- ---------------------------------------------------------------------
INSERT OR IGNORE INTO categorias (nome, tipo, cor) VALUES
    ('Alimentação', 'despesa', '#e4572e'),
    ('Transporte',  'despesa', '#2e86ab'),
    ('Moradia',     'despesa', '#a23b72'),
    ('Saúde',       'despesa', '#3bb273'),
    ('Lazer',       'despesa', '#f18f01'),
    ('Educação',    'despesa', '#5c4d7d'),
    ('Compras',     'despesa', '#c73e1d'),
    ('Contas fixas','despesa', '#6c757d'),
    ('Outros',      'despesa', '#999999'),
    ('Salário',     'receita', '#2a9d8f'),
    ('Extra',       'receita', '#8ab17d');

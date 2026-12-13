# 💸 GYN Finances

**Controle de finanças pessoais que responde a pergunta que importa: _quanto eu ainda posso gastar hoje?_**

Você define um orçamento mensal por categoria (ex.: Alimentação R$ 300/mês → R$ 75/semana → R$ 10/dia), lança seus gastos e o sistema recalcula, todo dia, quanto sobra, quanto passou e quanto dá para gastar sem estourar o mês. Roda no seu computador, com os dados guardados num arquivo SQLite local.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-local-003B57?logo=sqlite&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-puro-F7DF1E?logo=javascript&logoColor=black)
![Chart.js](https://img.shields.io/badge/Chart.js-4-FF6384?logo=chartdotjs&logoColor=white)

![Painel](docs/imagens/painel.png)

> As imagens usam dados de exemplo.

---

## ✨ O que ele faz

| | |
|---|---|
| 🏦 **Contas e cartões** | Cadastre quantas contas quiser: conta corrente, cartão de crédito (com limite), dinheiro, investimento. Saldo e limite disponível são calculados sozinhos. |
| 💳 **Faturas com ciclo** | Com o dia de fechamento e de vencimento, cada compra cai na fatura certa (parcelas uma em cada fatura). O cartão mostra a fatura atual, a fatura a pagar ou atrasada, as parcelas futuras e o melhor dia de compra; pague a fatura com um clique. |
| 🧾 **Lançamentos** | Despesas, receitas e transferências. Compras parceladas são divididas mês a mês automaticamente. Filtros por período, tipo, categoria, conta e busca. |
| 🔁 **Recorrentes** | Aluguel, salário, assinaturas: marque "Repetir" (todo mês, semana ou ano). No dia, a conta aparece em **Para lançar** com o valor preenchido: ajuste se mudou e lance com um clique, ou pule aquela vez. Nada entra sozinho. |
| 🎯 **Orçamento por categoria** | Crie suas próprias categorias. Em cada uma, **você define quanto pode gastar por dia e em quais dias da semana** (ex.: R$ 15, seg–sex); o valor do mês é calculado disso. Avisa quando passa do orçado do dia, da semana ou do mês. |
| ↔️ **Remanejamento** | Estourou uma categoria? Cubra com a sobra de outra, com histórico e opção de desfazer. |
| 📌 **Categorias fixas** | Aluguel e contas mensais têm só valor do mês, sem conta diária. |
| 📊 **Painel** | Receitas, despesas, saldo, média diária, gasto acumulado contra o ritmo do orçamento, ranking por categoria e maiores gastos, com filtro de período. |
| 📅 **Calendário** | Cada dia com quanto você gastou e quanto estava orçado. Clique no dia para ver gasto × orçado por categoria, o saldo do mês naquele dia e os lançamentos. |
| 🔍 **Análises** | Comparação mês a mês (justa: até o mesmo dia), média por categoria contra o orçamento, histórico categoria × mês e "onde mais gasto". |
| ⬇️ **Exportar CSV** | Baixe os lançamentos (com os filtros da tela) ou o resumo por categoria, prontos para abrir no Excel. |
| 💾 **Backup** | Backup automático todo dia, backup manual com um clique, download do arquivo, importação de outro computador e restauração segura (o estado atual é guardado antes). |
| 📱 **Celular** | Layout próprio para tela pequena: menu em faixa no topo, cards em duas colunas e tabelas que rolam para o lado. |
| 🎨 **Temas** | Claro (roxo), Verde, Roxo escuro e Escuro. Os gráficos trocam de cor junto. |

---

## 📸 Telas

### Orçamento
A tabela mostra cada categoria com o valor por dia (botão **Definir**), o planejado no mês, hoje e a semana atual (gasto / orçado), o gasto no mês e o que resta.

![Orçamento](docs/imagens/orcamento.png)

### Calendário
Verde = dia dentro do limite, vermelho = passou do limite. O dia de hoje fica destacado, e ao lado aparecem os lançamentos do dia escolhido.

![Calendário](docs/imagens/calendario.png)

### Análises
Compare este mês com o anterior **até o mesmo dia**, veja a média mensal de cada categoria contra o orçamento, o histórico mês a mês (cor mais forte = mês mais caro) e onde o dinheiro mais vai.

![Análises](docs/imagens/analises.png)

### Lançamentos
Formulário rápido de despesa, receita ou transferência, com parcelas, e a lista filtrável logo abaixo. O botão **Exportar CSV** baixa exatamente o que está filtrado.

![Lançamentos](docs/imagens/lancamentos.png)

### Backup
Seus dados ficam num arquivo só (`banco/financeiro.db`), e esta tela cuida de não perdê-lo: um backup automático por dia (guarda os últimos 30), backup manual, **"Fazer e baixar uma cópia"** para guardar no Drive ou no pendrive, importação de backup vindo de outro computador e restauração com um clique.

![Backup](docs/imagens/backup.png)

### Contas e cartões
Saldo de cada conta, fatura e limite disponível dos cartões, e o patrimônio líquido no topo.

![Contas](docs/imagens/contas.png)

### Temas
Escolha no seletor no pé do menu. A escolha fica salva.

| Claro (roxo) | Verde |
|---|---|
| ![Tema claro](docs/imagens/tema-claro.png) | ![Tema verde](docs/imagens/tema-verde.png) |
| **Roxo escuro** | **Escuro** |
| ![Tema roxo escuro](docs/imagens/tema-roxo-escuro.png) | ![Tema escuro](docs/imagens/tema-escuro.png) |

---

## 🚀 Como rodar

Precisa do **Python 3.10 ou mais novo**.

```bash
git clone https://github.com/arthuroffsec/gynfinance-webcontrol.git
cd gynfinance-webcontrol
pip install -r requirements.txt
python app.py
```

Abra **http://localhost:5000** no navegador.

O banco `banco/financeiro.db` é criado sozinho na primeira vez, já com as categorias padrão. Ele guarda as suas finanças e **não vai para o git** (nem a pasta `banco/backups/`). Para não perder nada, use a tela **Backup**: o app já faz uma cópia por dia, e o botão "Fazer e baixar uma cópia" gera um arquivo para guardar fora do computador.

### Primeiros passos
1. **Contas** → cadastre sua conta (ex.: "Nubank Conta", saldo R$ 200) e seu cartão (ex.: "Nubank Cartão", limite R$ 3.000).
2. **Orçamento** → nas categorias fixas digite o valor do mês e clique em **Salvar orçamento**; nas outras clique em **Definir** e escolha o valor por dia e os dias da semana.
3. **Lançamentos** → registre os gastos do dia a dia.
4. **Orçamento**, **Painel** e **Calendário** passam a mostrar o gasto de cada dia contra o que você orçou.

---

## 🧮 Como as contas são feitas

**Saldo de conta**: saldo inicial + receitas − despesas ± transferências. Nada é gravado pronto: tudo é recalculado a partir dos lançamentos, então nunca fica desatualizado.

**Cartão de crédito**: fatura = gastos no cartão − pagamentos. Limite disponível = limite − fatura. Pagar a fatura é uma **transferência** da conta corrente para o cartão.

**Orçamento do dia**: é você quem define. Ex.: Alimentação com R$ 15 por dia, de segunda a sexta. Em dezembro/2026 (23 dias de seg a sex) o mês fica em R$ 345; ao copiar para janeiro (21 dias), vira R$ 315. Nos dias não marcados o orçado é R$ 0.

Não há redistribuição automática: o que sobra ou passa num dia não muda os outros dias. O saldo do mês (orçamento − gasto) mostra o resultado geral. A semana vai de segunda a domingo.

---

## 🗂️ Estrutura do projeto

```
financeiro/
├── app.py                 # Inicia o Flask, registra as rotas e as páginas
├── requirements.txt
├── banco/
│   ├── schema.sql         # Tabelas e categorias padrão
│   ├── conexao.py         # Conexão com o SQLite e migrações automáticas
│   ├── financeiro.db      # Seus dados (criado sozinho, fora do git)
│   └── backups/           # Cópias de segurança (fora do git)
├── servicos/              # Regras de negócio e cálculos (sem HTML)
│   ├── contas.py          # Saldos e limites
│   ├── faturas.py         # Faturas do cartão pelo ciclo de fechamento/vencimento
│   ├── transacoes.py      # Lançamentos e parcelas
│   ├── recorrencias.py    # Lançamentos recorrentes e o "Para lançar"
│   ├── orcamento.py       # Fixa (mês) ou diária (valor por dia + dias), avisos
│   ├── relatorios.py      # Dados do painel e do calendário
│   ├── analises.py        # Comparação de meses, médias, histórico, top gastos
│   ├── exportar.py        # Arquivos CSV (formato do Excel brasileiro)
│   ├── backup.py          # Backup automático/manual, importar e restaurar
│   ├── validacao.py       # Regras comuns: números, datas, tamanho dos textos
│   ├── categorias.py
│   └── configuracoes.py   # Tema
├── rotas/                 # API JSON (Flask Blueprints), chamam servicos/
├── templates/             # Páginas HTML (Jinja)
├── static/
│   ├── css/estilo.css     # Estilos e os 4 temas (variáveis CSS)
│   └── js/                # Um arquivo por página + comum.js
└── docs/imagens/          # Prints deste README
```

Todo o código é **comentado em português, bloco a bloco**, para ser fácil de ler e de alterar.

### API

| Método | Rota | O que faz |
|---|---|---|
| `GET/POST` | `/api/contas` | Lista ou cria contas |
| `PUT/DELETE` | `/api/contas/<id>` | Edita ou exclui (arquiva se tiver lançamentos) |
| `GET/POST` | `/api/transacoes` | Lista com filtros ou cria (com parcelas) |
| `PUT/DELETE` | `/api/transacoes/<id>` | Edita ou exclui (`?todas_parcelas=1`) |
| `GET` | `/api/contas/<id>/faturas` | Faturas do cartão (ciclo), com lançamentos e pagamentos |
| `GET/POST` | `/api/recorrencias` | Lista ou cria lançamentos recorrentes |
| `PUT/DELETE` | `/api/recorrencias/<id>` | Edita ou remove (os lançamentos feitos ficam) |
| `PUT` | `/api/recorrencias/<id>/ativa` | Pausa ou retoma |
| `GET` | `/api/recorrencias/pendentes` | O que está para lançar (atrasadas, hoje e próximos 7 dias) |
| `POST` | `/api/recorrencias/<id>/lancar` e `/pular` | Lança (com valor ajustável) ou pula uma ocorrência |
| `GET/PUT` | `/api/orcamento?mes=AAAA-MM` | Lê o orçamento do mês ou salva os valores mensais (fixas) |
| `PUT` | `/api/orcamento/diario` | Define valor por dia e dias da semana de uma categoria |
| `GET/POST` | `/api/categorias` | Lista (`?incluir_arquivadas=1`) ou cria categorias |
| `PUT/DELETE` | `/api/categorias/<id>` | Edita ou remove (arquiva se já foi usada) |
| `POST` | `/api/orcamento/copiar` | Copia o orçamento do mês anterior |
| `POST/DELETE` | `/api/orcamento/remanejar` | Remaneja entre categorias ou desfaz |
| `GET` | `/api/relatorios/painel` | Dados do painel (`data_inicio`, `data_fim`) |
| `GET` | `/api/relatorios/calendario?mes=` | Dados do calendário |
| `GET` | `/api/analises` | Médias, histórico e top gastos (`data_inicio`, `data_fim`, `limite`) |
| `GET` | `/api/analises/comparar?mes=&com=&ate_dia=` | Compara dois meses |
| `GET` | `/api/exportar/lancamentos.csv` | Lançamentos em CSV (mesmos filtros de `/api/transacoes`) |
| `GET` | `/api/exportar/categorias.csv` | Categoria × mês em CSV |
| `GET/POST` | `/api/backup` | Lista os backups ou faz um agora |
| `GET` | `/api/backup/<nome>/baixar` | Baixa um backup |
| `POST` | `/api/backup/<nome>/restaurar` | Restaura (guarda o estado atual antes) |
| `DELETE` | `/api/backup/<nome>` | Apaga um backup |
| `POST` | `/api/backup/importar` | Envia um arquivo `.db` (campo `arquivo`) |
| `GET/PUT` | `/api/configuracoes` | Tema e preferências |

---

## 🛣️ Próximos passos

- [x] Análises extras: comparação mês a mês, média por categoria, exportar CSV
- [x] Acabamento: mais validações, layout para celular, backup do banco pelo app
- [x] Lançamentos recorrentes com confirmação ("Para lançar")
- [x] Fatura do cartão com ciclo (fechamento/vencimento) e pagamento

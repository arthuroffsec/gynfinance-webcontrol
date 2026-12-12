/*
 * painel.js
 * Controla o Painel (templates/painel.html):
 *   - lê o filtro de período e busca /api/relatorios/painel
 *   - preenche os cards, avisos e a lista de maiores gastos
 *   - desenha o gráfico de evolução (Chart.js) e as barras em HTML
 *   - monta a "tabela" de cada gráfico (os mesmos números, sem depender do mouse)
 */

/* ===================================================================
 * CORES DOS GRÁFICOS
 * Vêm do TEMA atual (variáveis --serie-1, --grade... do estilo.css).
 * Cada tema tem as suas, validadas para daltonismo no próprio fundo.
 * Para mudar uma cor, mude no estilo.css (no bloco do tema).
 * =================================================================== */
const COR = {};

/** Lê as cores do tema atual para o objeto COR. Chamada ao abrir e ao trocar de tema. */
function atualizarCores() {
    Object.assign(COR, {
        serie1: corDoTema("--serie-1"),          // receitas / gasto acumulado / barras
        serie2: corDoTema("--serie-2"),          // despesas
        referencia: corDoTema("--referencia"),   // linha do ritmo ideal do orçamento
        grade: corDoTema("--grade"),             // linhas de grade (bem discretas)
        eixo: corDoTema("--eixo"),
        textoSecundario: corDoTema("--texto-suave"),
        // Cores de STATUS (só para estado bom/ruim, nunca para série)
        alerta: corDoTema("--status-alerta"),
        critico: corDoTema("--status-critico"),
    });
    Chart.defaults.color = COR.textoSecundario;   // cor dos textos dos eixos
}

// --- Referências aos elementos ---
const formPeriodo = document.getElementById("form-periodo");
const conteudo = document.getElementById("conteudo-painel");
let graficoEvolucao = null;   // guarda o gráfico para destruir antes de redesenhar
let ultimosDados = null;      // últimos dados recebidos (para redesenhar ao trocar o tema)

// Configuração visual padrão do Chart.js (fonte do sistema)
Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
atualizarCores();

// Trocou o tema no menu: relê as cores e redesenha os gráficos com os mesmos dados
document.addEventListener("tema-alterado", () => {
    atualizarCores();
    if (ultimosDados) {
        desenharEvolucao(ultimosDados);
        desenharOrcamento(ultimosDados.orcamento);
    }
});

const NOMES_MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "2026-12" -> "dez/26" */
function nomeMesCurto(aaaaMm) {
    const [ano, mes] = aaaaMm.split("-");
    return `${NOMES_MES[Number(mes) - 1]}/${ano.slice(2)}`;
}

/** Valor em reais, em vermelho se negativo (para usar em innerHTML). */
function reaisComSinal(valor) {
    return `<span class="${valor < 0 ? "negativo" : ""}">${formatarReais(valor)}</span>`;
}


/* ===================================================================
 * 1. PERÍODO: lê o filtro e busca os dados
 * =================================================================== */
function lerPeriodo() {
    const periodo = formPeriodo.elements["periodo"].value;
    const personalizado = periodo === "personalizado";
    formPeriodo.querySelectorAll(".so-personalizado").forEach(el => el.hidden = !personalizado);

    if (personalizado) {
        return [formPeriodo.elements["data_inicio"].value, formPeriodo.elements["data_fim"].value];
    }
    const [inicio, fim] = calcularPeriodo(periodo);
    // Ao trocar para "Personalizado", as datas já vêm preenchidas com o último período
    formPeriodo.elements["data_inicio"].value = dataISO(inicio);
    formPeriodo.elements["data_fim"].value = dataISO(fim);
    return [dataISO(inicio), dataISO(fim)];
}

async function carregarPainel() {
    const [inicio, fim] = lerPeriodo();
    if (!inicio || !fim) return;   // personalizado ainda incompleto

    document.getElementById("texto-periodo").textContent = `${formatarData(inicio)} a ${formatarData(fim)}`;
    conteudo.classList.add("carregando");   // mantém o painel antigo, meio apagado

    try {
        const dados = await chamarApi(`/api/relatorios/painel?data_inicio=${inicio}&data_fim=${fim}`);
        ultimosDados = dados;
        document.getElementById("msg").textContent = "";
        desenharCards(dados);
        desenharAvisos(dados.orcamento);
        desenharEvolucao(dados);
        desenharCategorias(dados.categorias);
        desenharOrcamento(dados.orcamento);
        desenharMaiores(dados.maiores_gastos);
    } catch (erro) {
        document.getElementById("msg").textContent = erro.message;
    } finally {
        conteudo.classList.remove("carregando");
    }
}
formPeriodo.addEventListener("change", carregarPainel);


/* ===================================================================
 * 2. CARDS
 * =================================================================== */
function desenharCards(dados) {
    const r = dados.resumo;
    document.getElementById("kpi-receitas").textContent = formatarReais(r.receitas);
    document.getElementById("kpi-despesas").textContent = formatarReais(r.despesas);
    document.getElementById("kpi-qtd").textContent = `${r.quantidade} lançamento(s) no período`;
    document.getElementById("kpi-saldo").innerHTML = reaisComSinal(r.saldo);
    document.getElementById("kpi-media").textContent = formatarReais(r.media_diaria);
    document.getElementById("kpi-media-dias").textContent = `em ${r.dias} dia(s)`;

    // --- "Pode gastar hoje": sempre do mês atual, independente do filtro ---
    const h = dados.hoje;
    const valor = document.getElementById("kpi-hoje");
    const titulo = document.getElementById("kpi-hoje-titulo");
    const detalhe = document.getElementById("kpi-hoje-detalhe");
    if (!h.tem_orcamento) {
        titulo.textContent = "Pode gastar hoje";
        valor.textContent = "–";
        detalhe.textContent = "defina um orçamento para este mês";
        return;
    }
    const negativado = h.ainda_pode_hoje < 0;
    titulo.textContent = negativado ? "⚠ Negativado hoje em" : "Pode gastar hoje";
    valor.innerHTML = `<span class="${negativado ? "negativo" : "positivo"}">${formatarReais(Math.abs(h.ainda_pode_hoje))}</span>`;
    detalhe.textContent = `limite ${formatarReais(h.limite_hoje)} · gastou ${formatarReais(h.gasto_hoje)}`;
}


/* ===================================================================
 * 3. AVISOS (resumidos; o detalhe e o remanejamento ficam na tela Orçamento)
 * =================================================================== */
function desenharAvisos(orcamento) {
    const caixa = document.getElementById("avisos-painel");
    // Só os avisos de MÊS (os de dia/semana aparecem na tela de Orçamento)
    const avisosMes = orcamento.avisos.filter(a => a.nivel === "mes");
    caixa.hidden = avisosMes.length === 0;
    caixa.innerHTML = avisosMes.map(a => `
        <div class="aviso-item">
            <span>⚠ <b>${escaparHtml(a.categoria)}</b> estourou o orçamento de ${nomeMesCurto(orcamento.mes)}
                  em <b>${formatarReais(a.excesso)}</b></span>
            <a href="/orcamento">Remanejar</a>
        </div>`).join("");
}


/* ===================================================================
 * 4. EVOLUÇÃO
 *    - período dentro de 1 mês: linha do gasto acumulado x ritmo ideal
 *    - vários meses: colunas de receitas x despesas por mês
 * =================================================================== */

/** Opções comuns de eixo: grade discreta e valores em reais. */
function eixosPadrao() {
    return {
        x: { grid: { display: false }, border: { color: COR.eixo } },
        y: {
            beginAtZero: true,
            grid: { color: COR.grade },
            border: { display: false },
            ticks: { callback: (v) => formatarReais(v).replace(",00", "") },
        },
    };
}

/** Legenda em HTML (quadradinho de cor + nome), acima do gráfico. */
function desenharLegenda(itens) {
    document.getElementById("legenda-evolucao").innerHTML = itens
        .map(i => `<span><i style="background:${i.cor}"></i>${i.nome}</span>`).join("");
}

function desenharEvolucao(dados) {
    if (graficoEvolucao) graficoEvolucao.destroy();   // remove o gráfico anterior
    const canvas = document.getElementById("grafico-evolucao");

    if (dados.mesmo_mes) {
        desenharEvolucaoDiaria(canvas, dados);
    } else {
        desenharEvolucaoMensal(canvas, dados);
    }
}

/**
 * Linha: gasto VARIÁVEL acumulado dia a dia, com a reta do orçamento variável
 * como referência. Categorias fixas (aluguel...) ficam fora para não criar
 * um "degrau" no dia do pagamento.
 */
function desenharEvolucaoDiaria(canvas, dados) {
    const dias = dados.evolucao_diaria;
    const hoje = hojeISO();
    const orc = dados.orcamento;

    // Gasto variável acumulado só até hoje (dias futuros ficam sem ponto)
    const acumulado = dias.map(d => d.data <= hoje ? d.variaveis_acumuladas : null);

    // Ritmo ideal: orçamento variável × (dia ÷ dias do mês) -> reta de 0 até o orçamento
    const orcVariavel = orc.total.efetivo_variavel || 0;
    const temOrcamento = orcVariavel > 0;
    const ideal = dias.map(d => +(orcVariavel * Number(d.data.slice(8)) / orc.dias_no_mes).toFixed(2));

    document.getElementById("titulo-evolucao").textContent = "Gasto variável acumulado no mês";
    document.getElementById("sub-evolucao").textContent = (temOrcamento
        ? "Se a linha azul está acima da cinza, você está gastando mais rápido do que o orçamento permite."
        : "Defina um orçamento para ver o ritmo ideal de gasto.") +
        " Categorias fixas (aluguel, contas mensais) não entram aqui.";

    const series = [{
        label: "Gasto variável acumulado",
        data: acumulado,
        borderColor: COR.serie1,
        backgroundColor: COR.serie1,
        borderWidth: 2,
        pointRadius: 0,          // sem bolinhas na linha...
        pointHoverRadius: 5,     // ...mas aparece uma ao passar o mouse
        tension: 0,
        spanGaps: false,
    }];
    const legenda = [{ nome: "Gasto variável acumulado", cor: COR.serie1 }];
    if (temOrcamento) {
        series.push({
            label: "Ritmo do orçamento",
            data: ideal,
            borderColor: COR.referencia,
            backgroundColor: COR.referencia,
            borderWidth: 1.5,
            pointRadius: 0,
            pointHoverRadius: 4,
        });
        legenda.push({ nome: "Ritmo do orçamento", cor: COR.referencia });
    }
    desenharLegenda(legenda);

    graficoEvolucao = new Chart(canvas, {
        type: "line",
        data: { labels: dias.map(d => d.data.slice(8)), datasets: series },   // rótulo = dia do mês
        options: {
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },   // tooltip mostra as duas linhas do dia
            plugins: {
                legend: { display: false },   // usamos a legenda HTML acima
                tooltip: {
                    callbacks: {
                        title: (itens) => formatarData(dias[itens[0].dataIndex].data),
                        label: (item) => ` ${item.dataset.label}: ${formatarReais(item.parsed.y)}`,
                    },
                },
            },
            scales: eixosPadrao(),
        },
    });

    // --- Tabela equivalente ---
    document.getElementById("tabela-evolucao").innerHTML = `
        <thead><tr><th>Dia</th><th class="num">Gasto variável no dia</th><th class="num">Acumulado</th>
            ${temOrcamento ? '<th class="num">Ritmo do orçamento</th>' : ""}</tr></thead>
        <tbody>${dias.map((d, i) => `
            <tr><td>${formatarData(d.data)}</td>
                <td class="num">${formatarReais(d.despesas_variaveis)}</td>
                <td class="num">${acumulado[i] === null ? "–" : formatarReais(acumulado[i])}</td>
                ${temOrcamento ? `<td class="num">${formatarReais(ideal[i])}</td>` : ""}</tr>`).join("")}
        </tbody>`;
}

/** Colunas agrupadas: receitas x despesas em cada mês. */
function desenharEvolucaoMensal(canvas, dados) {
    const meses = dados.evolucao_mensal;
    document.getElementById("titulo-evolucao").textContent = "Receitas e despesas por mês";
    document.getElementById("sub-evolucao").textContent = "Passe o mouse sobre uma coluna para ver o valor.";
    desenharLegenda([{ nome: "Receitas", cor: COR.serie1 }, { nome: "Despesas", cor: COR.serie2 }]);

    // Barras finas, cantos arredondados de 4px e um pequeno espaço entre elas
    const estiloBarra = { borderRadius: 4, borderSkipped: "start", barPercentage: 0.8, categoryPercentage: 0.6, maxBarThickness: 28 };

    graficoEvolucao = new Chart(canvas, {
        type: "bar",
        data: {
            labels: meses.map(m => nomeMesCurto(m.mes)),
            datasets: [
                { label: "Receitas", data: meses.map(m => m.receitas), backgroundColor: COR.serie1, ...estiloBarra },
                { label: "Despesas", data: meses.map(m => m.despesas), backgroundColor: COR.serie2, ...estiloBarra },
            ],
        },
        options: {
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (item) => ` ${item.dataset.label}: ${formatarReais(item.parsed.y)}`,
                        // Linha extra no tooltip com o saldo do mês
                        footer: (itens) => `Saldo: ${formatarReais(meses[itens[0].dataIndex].saldo)}`,
                    },
                },
            },
            scales: eixosPadrao(),
        },
    });

    // --- Tabela equivalente ---
    document.getElementById("tabela-evolucao").innerHTML = `
        <thead><tr><th>Mês</th><th class="num">Receitas</th><th class="num">Despesas</th><th class="num">Saldo</th></tr></thead>
        <tbody>${meses.map(m => `
            <tr><td>${nomeMesCurto(m.mes)}</td>
                <td class="num">${formatarReais(m.receitas)}</td>
                <td class="num">${formatarReais(m.despesas)}</td>
                <td class="num">${reaisComSinal(m.saldo)}</td></tr>`).join("")}
        </tbody>`;
}


/* ===================================================================
 * 5. GASTO POR CATEGORIA — barras horizontais ordenadas, uma cor só
 *    (o nome e o valor ficam escritos ao lado: não precisa de tabela extra)
 * =================================================================== */
function desenharCategorias(categorias) {
    const caixa = document.getElementById("barras-categorias");
    if (categorias.length === 0) {
        caixa.innerHTML = '<p class="aviso">Nenhuma despesa no período.</p>';
        return;
    }
    const maior = categorias[0].total;   // já vem ordenado do maior para o menor
    caixa.innerHTML = categorias.map(c => `
        <div class="ranking-linha" title="${escaparHtml(c.nome)}: ${formatarReais(c.total)} (${c.percentual}%)">
            <span class="ranking-nome">${escaparHtml(c.nome)}</span>
            <span class="ranking-trilho"><span style="width:${(c.total / maior) * 100}%"></span></span>
            <span class="ranking-valor">${formatarReais(c.total)} <small>${c.percentual}%</small></span>
        </div>`).join("");
}


/* ===================================================================
 * 6. ORÇAMENTO DO MÊS — um medidor por categoria (gasto x limite)
 *    Cor de status SEMPRE com ícone + texto, nunca só a cor.
 * =================================================================== */
function desenharOrcamento(orcamento) {
    document.getElementById("titulo-orcamento").textContent = `Orçamento de ${nomeMesCurto(orcamento.mes)}`;
    const caixa = document.getElementById("medidores-orcamento");

    if (orcamento.categorias.length === 0) {
        caixa.innerHTML = '<p class="aviso">Sem orçamento neste mês. <a href="/orcamento">Definir orçamento</a></p>';
        return;
    }

    caixa.innerHTML = orcamento.categorias.map(c => {
        const semOrc = !c.efetivo;
        const pct = semOrc ? 100 : Math.min((c.gasto / c.efetivo) * 100, 100);
        // Status -> cor da barra + texto (o texto garante a leitura sem depender da cor)
        let cor = COR.serie1, estado = "";
        if (c.status === "estourou") {
            cor = COR.critico;
            estado = semOrc ? "⚠ sem orçamento" : `⚠ passou ${formatarReais(-c.restante)}`;
        } else if (c.status === "atencao") {
            cor = COR.alerta;
            estado = `! ${c.percentual}% usado`;
        }
        return `
            <div class="medidor" title="${escaparHtml(c.nome)}: gastou ${formatarReais(c.gasto)} de ${formatarReais(c.efetivo)}">
                <div class="medidor-topo">
                    <span>${escaparHtml(c.nome)} ${estado ? `<small class="estado estado-${c.status}">${estado}</small>` : ""}</span>
                    <span class="medidor-valor">${formatarReais(c.gasto)} <small>/ ${formatarReais(c.efetivo)}</small></span>
                </div>
                <span class="ranking-trilho medidor-trilho"><span style="width:${pct}%; background:${cor}"></span></span>
            </div>`;
    }).join("");
}


/* ===================================================================
 * 7. MAIORES GASTOS
 * =================================================================== */
function desenharMaiores(lista) {
    document.getElementById("corpo-maiores").innerHTML = lista.length
        ? lista.map(l => `
            <tr>
                <td>${formatarData(l.data)}</td>
                <td>${escaparHtml(l.descricao)}</td>
                <td><span class="bolinha" style="background:${l.categoria_cor}"></span>${escaparHtml(l.categoria_nome)}</td>
                <td class="num">${formatarReais(l.valor)}</td>
            </tr>`).join("")
        : '<tr><td colspan="4" class="aviso">Nenhuma despesa no período.</td></tr>';
}


// --- Virada do dia com a página aberta: recalcula (períodos e "pode gastar hoje" mudam) ---
observarViradaDoDia(() => carregarPainel());

// --- Ao abrir a página ---
// Permite abrir já com um período: /?periodo=ultimos_6m
const periodoDaUrl = new URLSearchParams(location.search).get("periodo");
if (periodoDaUrl && formPeriodo.querySelector(`option[value="${CSS.escape(periodoDaUrl)}"]`)) {
    formPeriodo.elements["periodo"].value = periodoDaUrl;
}
carregarPainel();

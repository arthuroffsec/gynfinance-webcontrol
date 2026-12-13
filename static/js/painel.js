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
        superficie: corDoTema("--superficie"),
        texto: corDoTema("--texto"),
        borda: corDoTema("--borda"),
    });
    Chart.defaults.color = COR.textoSecundario;   // cor dos textos dos eixos

    // Tooltip com a cara do app: fundo da superfície, borda fina, cantos arredondados
    Object.assign(Chart.defaults.plugins.tooltip, {
        backgroundColor: COR.superficie,
        titleColor: COR.texto,
        bodyColor: COR.texto,
        footerColor: COR.textoSecundario,
        borderColor: COR.borda,
        borderWidth: 1,
        padding: 10,
        cornerRadius: 8,
        boxPadding: 4,
        usePointStyle: true,
        titleFont: { weight: "600" },
    });
}

/** Cor com transparência (alfa 0–1), aceita "#rrggbb". Ex.: comAlfa("#257de0", .3) */
function comAlfa(hex, alfa) {
    const n = parseInt(hex.replace("#", ""), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alfa})`;
}

// --- Referências aos elementos ---
const formPeriodo = document.getElementById("form-periodo");
const conteudo = document.getElementById("conteudo-painel");
let graficoEvolucao = null;   // guarda o gráfico para destruir antes de redesenhar
let graficoCategorias = null; // rosca de categorias
let ultimosDados = null;      // últimos dados recebidos (para redesenhar ao trocar o tema)

// Configuração visual padrão do Chart.js: mesma fonte do CSS e animação suave
Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.animation.duration = MENOS_MOVIMENTO ? 0 : 700;
Chart.defaults.animation.easing = "easeOutQuart";
atualizarCores();

// Trocou o tema no menu: relê as cores e redesenha os gráficos com os mesmos dados
document.addEventListener("tema-alterado", () => {
    atualizarCores();
    if (ultimosDados) {
        desenharEvolucao(ultimosDados);
        desenharCategorias(ultimosDados.categorias);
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
    const ant = dados.resumo_anterior;   // pode ser null (período todo no futuro)

    // Números "contando" até o valor (a partir do valor que estava na tela)
    animarNumero(document.getElementById("kpi-receitas"), r.receitas);
    animarNumero(document.getElementById("kpi-despesas"), r.despesas);
    const saldo = document.getElementById("kpi-saldo");
    saldo.classList.toggle("negativo", r.saldo < 0);
    animarNumero(saldo, r.saldo);
    animarNumero(document.getElementById("kpi-media"), r.media_diaria);
    document.getElementById("kpi-qtd").textContent = `${r.quantidade} lançamento(s) no período`;
    document.getElementById("kpi-media-dias").textContent = `em ${r.dias} dia(s)`;

    // Pílulas de variação. Despesa e média subindo = ruim; receita e saldo subindo = bom.
    desenharVariacao("var-receitas", r.receitas, ant?.receitas, true);
    desenharVariacao("var-despesas", r.despesas, ant?.despesas, false);
    desenharVariacao("var-media", r.media_diaria, ant?.media_diaria, false);
    desenharVariacao("var-saldo", r.saldo, ant?.saldo, true, true);

    // --- "Hoje": orçado x gasto do mês atual, independente do filtro ---
    // (soma dos valores por dia que você definiu; sem redistribuição automática)
    const h = dados.hoje;
    const valor = document.getElementById("kpi-hoje");
    const titulo = document.getElementById("kpi-hoje-titulo");
    const detalhe = document.getElementById("kpi-hoje-detalhe");
    if (!h.tem_orcamento_diario) {
        titulo.textContent = "Hoje";
        valor.textContent = "–";
        detalhe.textContent = "defina o valor por dia na tela Orçamento";
        return;
    }
    const passou = h.saldo_hoje < 0;
    if (h.orcado_hoje === 0 && !passou) {
        titulo.textContent = "Hoje";
        valor.textContent = "nada orçado";
        detalhe.textContent = `dia fora dos dias marcados · gastou ${formatarReais(h.gasto_hoje)} · mês: ${formatarReais(h.restante_mes)}`;
        return;
    }
    titulo.textContent = passou ? "⚠ Hoje passou do orçado em" : "Hoje ainda tem do orçado";
    valor.innerHTML = `<span class="${passou ? "negativo" : "positivo"}"></span>`;
    animarNumero(valor.firstElementChild, Math.abs(h.saldo_hoje));
    detalhe.textContent = `orçado ${formatarReais(h.orcado_hoje)} · gastou ${formatarReais(h.gasto_hoje)}` +
        ` · mês: ${formatarReais(h.restante_mes)}`;
}

/**
 * Pílula "▲ 12% vs anterior" embaixo de um card.
 *   subirEhBom: true se aumentar é bom (receita), false se é ruim (despesa)
 *   emReais:    mostra a diferença em R$ em vez de % (saldo, que pode trocar de sinal)
 * A seta e o texto dizem a direção; a cor (verde/vermelho) só reforça.
 */
function desenharVariacao(id, atual, anterior, subirEhBom, emReais = false) {
    const el = document.getElementById(id);
    el.className = "variacao";
    el.innerHTML = "";
    if (anterior == null || (!emReais && anterior === 0)) return;   // sem base para comparar

    const diferenca = atual - anterior;
    const pct = emReais ? 0 : (diferenca / Math.abs(anterior)) * 100;
    el.title = `Período anterior: ${formatarReais(anterior)}`;

    if (emReais ? Math.abs(diferenca) < 0.01 : Math.abs(pct) < 0.5) {
        el.innerHTML = "= igual <span>ao anterior</span>";
        return;
    }
    const subiu = diferenca > 0;
    el.classList.add(subiu === subirEhBom ? "boa" : "ruim");
    const quanto = emReais
        ? formatarReais(Math.abs(diferenca))
        : `${Math.abs(pct).toLocaleString("pt-BR", { maximumFractionDigits: pct > -10 && pct < 10 ? 1 : 0 })}%`;
    el.innerHTML = `${subiu ? "▲" : "▼"} ${quanto} <span>vs anterior</span>`;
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

    // Orçado acumulado: soma, dia a dia, do valor por dia das categorias diárias
    // (sobe só nos dias da semana marcados; fica reta nos outros)
    const porDia = orc.orcado_por_dia || [];
    const temOrcamento = porDia.some(v => v > 0);
    let soma = 0;
    const acumuladoOrcado = porDia.map(v => +(soma += v).toFixed(2));
    const ideal = dias.map(d => acumuladoOrcado[Number(d.data.slice(8)) - 1] ?? null);

    document.getElementById("titulo-evolucao").textContent = "Gasto variável acumulado no mês";
    document.getElementById("sub-evolucao").textContent = (temOrcamento
        ? "Linha cinza = soma do que você orçou por dia até cada data. Azul acima da cinza = gastou mais que o orçado."
        : "Defina o valor por dia das categorias (tela Orçamento) para ver o orçado acumulado.") +
        " Categorias fixas (aluguel, contas mensais) não entram aqui.";

    const series = [{
        label: "Gasto variável acumulado",
        data: acumulado,
        borderColor: COR.serie1,
        // Área embaixo da linha: degradê da cor da série até transparente.
        // É uma função porque o degradê depende do tamanho do gráfico (chartArea).
        backgroundColor: ({ chart }) => {
            const area = chart.chartArea;
            if (!area) return comAlfa(COR.serie1, .15);   // 1º desenho, ainda sem tamanho
            const degrade = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
            degrade.addColorStop(0, comAlfa(COR.serie1, .42));
            degrade.addColorStop(1, comAlfa(COR.serie1, 0));
            return degrade;
        },
        fill: "origin",
        borderWidth: 2.5,
        pointRadius: 0,          // sem bolinhas na linha...
        pointHoverRadius: 5,     // ...mas aparece uma ao passar o mouse
        pointHoverBorderWidth: 2,
        pointHoverBorderColor: COR.superficie,
        pointBackgroundColor: COR.serie1,
        tension: .3,
        cubicInterpolationMode: "monotone",   // curva suave que não "inventa" picos
        spanGaps: false,
    }];
    const legenda = [{ nome: "Gasto variável acumulado", cor: COR.serie1 }];
    if (temOrcamento) {
        series.push({
            label: "Orçado acumulado",
            data: ideal,
            borderColor: COR.referencia,
            backgroundColor: COR.referencia,
            borderWidth: 1.5,
            borderDash: [5, 4],       // tracejada: é referência, não gasto
            pointRadius: 0,
            pointHoverRadius: 4,
            fill: false,
        });
        legenda.push({ nome: "Orçado acumulado", cor: COR.referencia });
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
            ${temOrcamento ? '<th class="num">Orçado acumulado</th>' : ""}</tr></thead>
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

    // Barras finas, cantos arredondados de 6px e um pequeno espaço entre elas
    const estiloBarra = { borderRadius: 6, borderSkipped: "start", barPercentage: 0.8, categoryPercentage: 0.6, maxBarThickness: 28 };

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
    desenharRosca(categorias);
    if (categorias.length === 0) {
        caixa.innerHTML = estadoVazio("vazio", "Nenhuma despesa no período.");
        return;
    }
    const maior = categorias[0].total;   // já vem ordenado do maior para o menor
    caixa.innerHTML = categorias.map(c => `
        <div class="ranking-linha" title="${escaparHtml(c.nome)}: ${formatarReais(c.total)} (${c.percentual}%)">
            <span class="ranking-nome"><span class="bolinha" style="background:${c.cor}"></span>${escaparHtml(c.nome)}</span>
            <span class="ranking-trilho"><span style="width:${(c.total / maior) * 100}%"></span></span>
            <span class="ranking-valor">${formatarReais(c.total)} <small>${c.percentual}%</small></span>
        </div>`).join("");
}


/**
 * Rosca: as 5 maiores categorias (na cor de cada uma) + "Outras" juntas,
 * com o total escrito no meio (HTML por cima do canvas, sem plugin).
 * As barras logo abaixo trazem os nomes e valores exatos.
 */
function desenharRosca(categorias) {
    if (graficoCategorias) graficoCategorias.destroy();
    graficoCategorias = null;
    const area = document.getElementById("rosca-categorias");
    area.hidden = categorias.length === 0;
    if (categorias.length === 0) return;

    const principais = categorias.slice(0, 5);
    const resto = categorias.slice(5).reduce((soma, c) => soma + c.total, 0);
    const fatias = principais.map(c => ({ nome: c.nome, valor: c.total, cor: c.cor || COR.serie1 }));
    if (resto > 0) fatias.push({ nome: "Outras", valor: resto, cor: COR.referencia });

    const total = categorias.reduce((soma, c) => soma + c.total, 0);
    animarNumero(document.getElementById("rosca-total"), total);

    graficoCategorias = new Chart(document.getElementById("grafico-categorias"), {
        type: "doughnut",
        data: {
            labels: fatias.map(f => f.nome),
            datasets: [{
                data: fatias.map(f => f.valor),
                backgroundColor: fatias.map(f => f.cor),
                borderColor: COR.superficie,   // fresta entre as fatias, na cor do fundo
                borderWidth: 2,
                borderRadius: 4,
                hoverOffset: 6,
            }],
        },
        options: {
            maintainAspectRatio: false,
            cutout: "72%",
            animation: { animateRotate: true, animateScale: false },
            plugins: {
                legend: { display: false },   // nomes estão nas barras abaixo
                tooltip: {
                    callbacks: {
                        label: (item) => ` ${item.label}: ${formatarReais(item.parsed)} (${(item.parsed / total * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%)`,
                    },
                },
            },
        },
    });
}


/* ===================================================================
 * 6. ORÇAMENTO DO MÊS — um medidor por categoria (gasto x limite)
 *    Cor de status SEMPRE com ícone + texto, nunca só a cor.
 * =================================================================== */
function desenharOrcamento(orcamento) {
    document.getElementById("titulo-orcamento").textContent = `Orçamento de ${nomeMesCurto(orcamento.mes)}`;
    const caixa = document.getElementById("medidores-orcamento");

    if (orcamento.categorias.length === 0) {
        caixa.innerHTML = estadoVazio("orcamento", "Sem orçamento neste mês.", { href: "/orcamento", texto: "Definir orçamento" });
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
                <span class="ranking-trilho medidor-trilho"><span style="width:${pct}%; background:linear-gradient(90deg, ${comAlfa(cor, .65)}, ${cor})"></span></span>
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
        : linhaVazia(4, "vazio", "Nenhuma despesa no período.");
}


/* ===================================================================
 * 8. RECORRENTES PARA LANÇAR (desenharPendentes está no comum.js)
 * =================================================================== */
async function carregarPendentes() {
    const dados = await chamarApi("/api/recorrencias/pendentes");
    desenharPendentes(document.getElementById("pendentes-painel"), dados, (acao, resposta) => {
        if (acao === "lancar") {
            const aviso = resposta.avisos.length ? ` ⚠ ${resposta.avisos[0].categoria} passou do orçado.` : "";
            avisar(`"${resposta.criado.descricao}" lançado (${formatarReais(resposta.criado.valor)}).${aviso}`,
                   resposta.avisos.length ? "erro" : "ok");
        } else {
            avisar(resposta.mensagem);
        }
        carregarPendentes();
        carregarPainel();
    }, { link: true });
}


/* ===================================================================
 * 9. FATURAS DO CARTÃO: avisa a fatura atrasada ou que vence em até 5 dias
 * =================================================================== */
async function carregarAvisosFaturas() {
    const { contas } = await chamarApi("/api/contas");
    const caixa = document.getElementById("avisos-faturas");
    const avisos = [];
    for (const c of contas) {
        const f = c.ciclo?.a_pagar;
        if (!f) continue;
        if (f.situacao === "atrasada") {
            avisos.push(`⚠ Fatura <b>${f.nome}</b> do <b>${escaparHtml(c.nome)}</b> está atrasada:
                faltam <b>${formatarReais(f.restante)}</b>${f.vencimento ? ` (venceu ${formatarData(f.vencimento)})` : ""}`);
        } else if (f.vencimento) {
            const faltam = diasEntre(hojeISO(), f.vencimento);
            if (faltam <= 5) {
                const quando = faltam === 0 ? "vence hoje" : faltam === 1 ? "vence amanhã" : `vence em ${faltam} dias`;
                avisos.push(`📅 Fatura <b>${f.nome}</b> do <b>${escaparHtml(c.nome)}</b> ${quando}:
                    <b>${formatarReais(f.restante)}</b>`);
            }
        }
    }
    caixa.hidden = avisos.length === 0;
    caixa.innerHTML = avisos.map(t => `<div class="aviso-item"><span>${t}</span><a href="/contas">Pagar</a></div>`).join("");
}


// --- Virada do dia com a página aberta: recalcula (períodos e o card "Hoje" mudam) ---
observarViradaDoDia(() => { carregarPainel(); carregarPendentes(); carregarAvisosFaturas(); });

// --- Ao abrir a página ---
// Permite abrir já com um período: /?periodo=ultimos_6m
const periodoDaUrl = new URLSearchParams(location.search).get("periodo");
if (periodoDaUrl && formPeriodo.querySelector(`option[value="${CSS.escape(periodoDaUrl)}"]`)) {
    formPeriodo.elements["periodo"].value = periodoDaUrl;
}
carregarPainel();
carregarPendentes();
carregarAvisosFaturas();

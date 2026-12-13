/*
 * calendario.js
 * Controla a tela de Calendário (templates/calendario.html):
 *   - escolhe o mês e busca /api/relatorios/calendario
 *   - desenha a grade (segunda a domingo) com o gasto e o orçado de cada dia
 *     (sem julgar o dia: nada de "sobrou"/"passou" automático)
 *   - ao clicar num dia: gasto x orçado por categoria, saldo do mês naquele
 *     dia e os lançamentos dele
 *   - percebe sozinho quando o dia vira (meia-noite) e se atualiza
 */

// --- Referências aos elementos ---
const campoMes = document.getElementById("campo-mes");
const grade = document.getElementById("grade-calendario");
let calendarioAtual = null;   // último mês carregado
let diaSelecionado = null;    // 'AAAA-MM-DD' do dia clicado

/** Mês atual de verdade, 'AAAA-MM'. */
function mesDeHoje() {
    return hojeISO().slice(0, 7);
}

/** Valor em reais com classe vermelha quando negativo. */
function reaisComSinal(valor) {
    if (valor === null || valor === undefined) return "–";
    return `<span class="${valor < 0 ? "negativo" : ""}">${formatarReais(valor)}</span>`;
}


/* ===================================================================
 * 1. MÊS
 * =================================================================== */
campoMes.value = mesDeHoje();

function mudarMes(quantos) {
    const [ano, mes] = campoMes.value.split("-").map(Number);
    campoMes.value = dataISO(new Date(ano, mes - 1 + quantos, 1)).slice(0, 7);
    carregarCalendario();
}
document.getElementById("btn-mes-anterior").addEventListener("click", () => mudarMes(-1));
document.getElementById("btn-mes-seguinte").addEventListener("click", () => mudarMes(1));
campoMes.addEventListener("change", carregarCalendario);

// "Hoje": volta para o mês atual e abre o detalhe de hoje
document.getElementById("btn-hoje").addEventListener("click", () => {
    campoMes.value = mesDeHoje();
    diaSelecionado = hojeISO();
    carregarCalendario();
});

/** Texto "Hoje é sábado, 12/12/2026" ao lado dos botões. */
function mostrarTextoHoje() {
    const nomeDia = new Date().toLocaleDateString("pt-BR", { weekday: "long" });
    document.getElementById("texto-hoje").textContent = `Hoje é ${nomeDia}, ${formatarData(hojeISO())}`;
}


/* ===================================================================
 * 2. CARREGAR
 * =================================================================== */
async function carregarCalendario() {
    if (!campoMes.value) return;
    mostrarTextoHoje();
    try {
        const dados = await chamarApi(`/api/relatorios/calendario?mes=${campoMes.value}`);
        calendarioAtual = dados;
        document.getElementById("msg").textContent = "";
        desenharResumo(dados);
        desenharGrade(dados);

        // Mantém o detalhe aberto se o dia escolhido é deste mês
        if (diaSelecionado && diaSelecionado.startsWith(dados.mes)) {
            abrirDia(diaSelecionado);
        } else {
            limparDetalhe();
        }
    } catch (erro) {
        document.getElementById("msg").textContent = erro.message;
    }
}


/* ===================================================================
 * 3. RESUMO
 * =================================================================== */
function desenharResumo(dados) {
    const r = dados.resumo;
    animarNumero(document.getElementById("res-despesas"), r.despesas);   // "conta" até o valor (comum.js)
    document.getElementById("res-dias").textContent =
        dados.situacao === "futuro" ? "mês ainda não começou" : `em ${r.dias_vividos} dia(s)`;
    animarNumero(document.getElementById("res-media"), r.media_diaria);
    document.getElementById("res-media-detalhe").textContent = "só dias que já passaram";

    if (dados.tem_orcamento) {
        document.getElementById("res-saldo").innerHTML = reaisComSinal(r.saldo_mes);
        const quando = { atual: "até hoje", passado: "no fim do mês", futuro: "mês ainda não começou" };
        document.getElementById("res-saldo-detalhe").textContent =
            `de ${formatarReais(r.orcamento_mes)} orçados · ${quando[dados.situacao]}`;
    } else {
        document.getElementById("res-saldo").textContent = "–";
        document.getElementById("res-saldo-detalhe").textContent = "sem orçamento neste mês";
    }

    const caro = r.dia_mais_caro;
    document.getElementById("res-mais-caro").textContent = caro ? formatarReais(caro.despesas) : "–";
    document.getElementById("res-mais-caro-data").textContent = caro ? formatarData(caro.data) : "";
}


/* ===================================================================
 * 4. GRADE DO MÊS
 * =================================================================== */
function desenharGrade(dados) {
    // Remove os dias antigos, mantendo os 7 cabeçalhos (seg..dom)
    grade.querySelectorAll(".dia, .dia-vazio").forEach(el => el.remove());

    // Espaços vazios antes do dia 1 (ex.: mês começa na quarta -> 2 vazios)
    const vazios = dados.dias[0].dia_semana;
    let html = '<div class="dia-vazio"></div>'.repeat(vazios);
    // Heatmap: o dia (já vivido) que mais gastou é a referência de cor mais forte
    const maior = Math.max(0, ...dados.dias.filter(d => !d.futuro).map(d => d.despesas));
    html += dados.dias.map(d => desenharDia(d, maior)).join("");
    grade.insertAdjacentHTML("beforeend", html);
}

/** Valor completo + versão curta (sem "R$" e sem centavos) para tela estreita. */
function valorDuplo(valor) {
    const curto = Math.round(valor).toLocaleString("pt-BR");
    return `<span class="so-largo">${formatarReais(valor)}</span><span class="so-estreito">${curto}</span>`;
}

/**
 * HTML de um quadrado do calendário.
 * maior = maior gasto de um dia no mês: define a força da cor do heatmap
 * (de 8% a 45% da cor --serie-2 misturada ao fundo). O valor continua escrito no dia.
 */
function desenharDia(d, maior = 0) {
    const classes = ["dia"];
    let estilo = "";
    if (d.futuro) classes.push("st-futuro");
    else if (d.despesas > 0 && maior > 0) {
        classes.push("dia-calor");
        estilo = ` style="--forca: ${Math.round(8 + (d.despesas / maior) * 37)}%"`;
    }
    if (d.eh_hoje) classes.push("eh-hoje");
    if (d.data === diaSelecionado) classes.push("selecionado");

    // Cada valor sai em duas versões: completa ("R$ 1.105,05") e curta ("1.105"),
    // e o CSS mostra a curta no celular, onde o quadradinho do dia é estreito.
    const gasto = d.despesas > 0 ? `<span class="dia-valor">${valorDuplo(d.despesas)}</span>` : "";
    const receita = d.receitas > 0 ? `<span class="dia-receita">+${valorDuplo(d.receitas)}</span>` : "";
    const agendado = d.futuro && d.despesas > 0 ? '<span class="dia-fixa">agendado</span>' : "";
    const orcado = d.orcado_dia > 0 ? `<span class="dia-orcado">orç. ${formatarReais(d.orcado_dia)}</span>` : "";

    // Texto para leitores de tela / ao passar o mouse
    const descricao = `${formatarData(d.data)}: gastou ${formatarReais(d.despesas)}` +
        (d.orcado_dia > 0 ? `, orçado ${formatarReais(d.orcado_dia)}` : "");

    return `
        <button type="button" class="${classes.join(" ")}" data-data="${d.data}"${estilo}
                title="${descricao}" aria-label="${descricao}">
            <span class="dia-topo">
                <span class="dia-numero">${d.dia}</span>
                ${d.eh_hoje ? '<span class="etiqueta-hoje">hoje</span>' : ""}
            </span>
            ${gasto}${agendado}${receita}
            ${orcado}
        </button>`;
}

// Clique num dia (um único "ouvinte" na grade inteira)
grade.addEventListener("click", (evento) => {
    const botao = evento.target.closest(".dia");
    if (!botao) return;
    diaSelecionado = botao.dataset.data;
    grade.querySelectorAll(".dia.selecionado").forEach(el => el.classList.remove("selecionado"));
    botao.classList.add("selecionado");
    abrirDia(diaSelecionado);
});


/* ===================================================================
 * 5. DETALHE DO DIA
 * =================================================================== */
async function abrirDia(dataIso) {
    const d = calendarioAtual.dias.find(x => x.data === dataIso);
    if (!d) return;

    // --- Título ---
    const nomeDia = new Date(dataIso + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "long" });
    document.getElementById("detalhe-titulo").textContent =
        `${nomeDia}, ${formatarData(dataIso)}${d.eh_hoje ? " (hoje)" : ""}`;

    // --- Resumo: gasto do dia, orçado do dia, saldo do mês naquele momento ---
    const partes = [`Gastou <b>${formatarReais(d.despesas)}</b>`];
    if (d.orcado_dia > 0) {
        partes.push(`orçado para o dia <b>${formatarReais(d.orcado_dia)}</b>` +
                    ` (gasto nessas categorias: ${formatarReais(d.gasto_no_orcado)})`);
    }
    if (d.saldo_mes_no_dia !== null) {
        partes.push(`saldo do orçamento do mês ${d.futuro ? "previsto" : "ao fim do dia"}: <b>${reaisComSinal(d.saldo_mes_no_dia)}</b>`);
    }
    if (d.receitas) partes.push(`recebeu ${formatarReais(d.receitas)}`);
    if (d.futuro) partes.push("dia ainda não chegou");
    document.getElementById("detalhe-resumo").innerHTML = partes.join("<br>");

    // --- Tabela por categoria: gasto x orçado do dia e quanto restava no mês ---
    const tabela = document.getElementById("detalhe-categorias");
    const linhas = d.categorias.filter(c => c.gasto_dia > 0 || c.orcado_dia > 0 || c.restante_mes_no_dia !== null);
    tabela.hidden = linhas.length === 0;
    tabela.innerHTML = `
        <thead><tr><th>Categoria</th><th class="num" title="gasto no dia / orçado para o dia">Gasto / orç.</th><th class="num" title="quanto restava do orçamento do mês ao fim do dia">Restava</th></tr></thead>
        <tbody>${linhas.map(c => {
            const orcado = c.modo_diario
                ? ` <small class="aviso">/ ${formatarReais(c.orcado_dia)}</small>`
                : ` <small class="aviso">${c.fixa ? "fixa" : ""}</small>`;
            const passou = c.modo_diario && c.gasto_dia > c.orcado_dia + 0.005;
            return `<tr>
                <td><span class="bolinha" style="background:${c.cor}"></span>${escaparHtml(c.nome)}</td>
                <td class="num"><span class="${passou ? "negativo" : ""}">${formatarReais(c.gasto_dia)}</span>${orcado}</td>
                <td class="num">${reaisComSinal(c.restante_mes_no_dia)}</td>
            </tr>`;
        }).join("")}</tbody>`;

    // --- Link para lançar um gasto já com essa data ---
    const link = document.getElementById("detalhe-lancar");
    link.href = `/lancamentos?data=${dataIso}`;
    link.hidden = false;

    // --- Lançamentos do dia (busca na API de lançamentos) ---
    const lista = document.getElementById("detalhe-lista");
    const { transacoes } = await chamarApi(`/api/transacoes?data_inicio=${dataIso}&data_fim=${dataIso}`);
    const SINAL = { despesa: "−", receita: "+", transferencia: "⇄" };
    lista.innerHTML = transacoes.length
        ? transacoes.map(t => `
            <li>
                <span>
                    ${t.categoria_cor ? `<span class="bolinha" style="background:${t.categoria_cor}"></span>` : ""}
                    ${escaparHtml(t.descricao)}
                    <small class="aviso">${escaparHtml(t.categoria_nome || "Transferência")}</small>
                </span>
                <span class="valor-${t.tipo}">${SINAL[t.tipo]} ${formatarReais(t.valor)}</span>
            </li>`).join("")
        : `<li class="item-vazio">${estadoVazio("vazio", "Nenhum lançamento neste dia.")}</li>`;
}

function limparDetalhe() {
    document.getElementById("detalhe-titulo").textContent = "Escolha um dia";
    document.getElementById("detalhe-resumo").textContent = "Clique num dia do calendário para ver os lançamentos.";
    document.getElementById("detalhe-categorias").hidden = true;
    document.getElementById("detalhe-lista").innerHTML = "";
    document.getElementById("detalhe-lancar").hidden = true;
}


/* ===================================================================
 * 6. VIRADA DO DIA: com a página aberta, à meia-noite o calendário
 *    passa a marcar o novo "hoje" e recalcula tudo.
 * =================================================================== */
observarViradaDoDia((novoDia, diaAnterior) => {
    // Se estava olhando o mês de "ontem", acompanha o mês de hoje (ex.: 31/12 -> 01/01)
    if (campoMes.value === diaAnterior.slice(0, 7)) campoMes.value = novoDia.slice(0, 7);
    if (diaSelecionado === diaAnterior) diaSelecionado = novoDia;
    carregarCalendario();
});


// --- Ao abrir a página: mostra o mês atual com o dia de hoje aberto ---
diaSelecionado = hojeISO();
carregarCalendario();

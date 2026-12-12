/*
 * calendario.js
 * Controla a tela de Calendário (templates/calendario.html):
 *   - escolhe o mês e busca /api/relatorios/calendario
 *   - desenha a grade (segunda a domingo) com o gasto e a situação de cada dia
 *   - ao clicar num dia, lista os lançamentos dele
 *   - percebe sozinho quando o dia vira (meia-noite) e se atualiza
 */

// --- Referências aos elementos ---
const campoMes = document.getElementById("campo-mes");
const grade = document.getElementById("grade-calendario");
let calendarioAtual = null;   // último mês carregado
let diaSelecionado = null;    // 'AAAA-MM-DD' do dia clicado

// Explicação do modo (mesma regra da tela de Orçamento)
const TEXTO_MODO = {
    proximo_dia: "Limite de cada dia no modo próximo dia: a sobra (ou o excesso) do dia anterior passa para o seguinte.",
    semana: "Limite de cada dia no modo semana: sobras e excessos são divididos pelo resto da semana.",
    mes: "Limite de cada dia no modo mês: sobras e excessos são divididos pelo resto do mês.",
};

/** Mês atual de verdade, 'AAAA-MM'. */
function mesDeHoje() {
    return hojeISO().slice(0, 7);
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
        document.getElementById("legenda-modo").textContent =
            dados.tem_orcamento_variavel ? TEXTO_MODO[dados.modo]
                                         : "Sem orçamento variável neste mês: os dias não são comparados com um limite.";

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
    document.getElementById("res-despesas").textContent = formatarReais(r.despesas);
    document.getElementById("res-dias").textContent =
        dados.situacao === "futuro" ? "mês ainda não começou" : `em ${r.dias_vividos} dia(s)`;
    // Média principal sem as fixas (aluguel distorceria); com fixas fica embaixo
    document.getElementById("res-media").textContent = formatarReais(r.media_diaria_variavel);
    document.getElementById("res-media-detalhe").textContent =
        `sem fixas · com fixas: ${formatarReais(r.media_diaria)} · só dias que já passaram`;

    if (dados.tem_orcamento_variavel && r.dias_vividos) {
        document.getElementById("res-ok").textContent = `${r.dias_ok} de ${r.dias_vividos}`;
        document.getElementById("res-estourados").textContent =
            r.dias_estourados ? `⚠ ${r.dias_estourados} dia(s) passaram do limite` : "nenhum dia passou do limite";
    } else {
        document.getElementById("res-ok").textContent = "–";
        document.getElementById("res-estourados").textContent = dados.tem_orcamento_variavel ? "" : "sem orçamento";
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
    html += dados.dias.map(desenharDia).join("");
    grade.insertAdjacentHTML("beforeend", html);
}

/** HTML de um quadrado do calendário. */
/** Valor completo + versão curta (sem "R$" e sem centavos) para tela estreita. */
function valorDuplo(valor) {
    const curto = Math.round(valor).toLocaleString("pt-BR");
    return `<span class="so-largo">${formatarReais(valor)}</span><span class="so-estreito">${curto}</span>`;
}

function desenharDia(d) {
    const classes = ["dia", `st-${d.status || "neutro"}`];
    if (d.eh_hoje) classes.push("eh-hoje");
    if (d.data === diaSelecionado) classes.push("selecionado");

    // --- Linha da situação (ícone + texto: nunca só a cor) ---
    let situacao = "";
    if (d.status === "estourou") {
        situacao = `<span class="dia-status">⚠ passou ${formatarReais(-d.saldo_do_dia)}</span>`;
    } else if ((d.status === "ok" || d.status === "sem_gasto") && d.saldo_do_dia !== null) {
        const texto = d.saldo_do_dia >= 0 ? `sobrou ${formatarReais(d.saldo_do_dia)}` : "";
        situacao = `<span class="dia-status">✓ ${texto}</span>`;
    }

    // --- Valores do dia ---
    // Cada valor sai em duas versões: completa ("R$ 1.105,05") e curta ("1.105"),
    // e o CSS mostra a curta no celular, onde o quadradinho do dia é estreito.
    const gasto = d.despesas > 0 ? `<span class="dia-valor">${valorDuplo(d.despesas)}</span>` : "";
    const fixa = d.despesas_fixas > 0 ? `<span class="dia-fixa">fixa ${formatarReais(d.despesas_fixas)}</span>` : "";
    const receita = d.receitas > 0 ? `<span class="dia-receita">+${valorDuplo(d.receitas)}</span>` : "";
    const agendado = d.status === "futuro" && d.despesas > 0 ? '<span class="dia-fixa">agendado</span>' : "";

    // Texto para leitores de tela / ao passar o mouse
    const descricao = `${formatarData(d.data)}: gastou ${formatarReais(d.despesas)}` +
        (d.limite !== null ? `, limite ${formatarReais(d.limite)}` : "");

    return `
        <button type="button" class="${classes.join(" ")}" data-data="${d.data}"
                title="${descricao}" aria-label="${descricao}">
            <span class="dia-topo">
                <span class="dia-numero">${d.dia}</span>
                ${d.eh_hoje ? '<span class="etiqueta-hoje">hoje</span>' : ""}
            </span>
            ${gasto}${fixa}${agendado}${receita}
            ${situacao}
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

    // --- Título e resumo do dia ---
    const nomeDia = new Date(dataIso + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "long" });
    document.getElementById("detalhe-titulo").textContent =
        `${nomeDia}, ${formatarData(dataIso)}${d.eh_hoje ? " (hoje)" : ""}`;

    const partes = [`Gastou <b>${formatarReais(d.despesas)}</b>`];
    if (d.limite !== null) partes.push(`limite do dia ${formatarReais(d.limite)}`);
    if (d.despesas_fixas) partes.push(`${formatarReais(d.despesas_fixas)} em fixas`);
    if (d.receitas) partes.push(`recebeu ${formatarReais(d.receitas)}`);
    if (d.status === "futuro") partes.push("dia ainda não chegou");
    document.getElementById("detalhe-resumo").innerHTML = partes.join(" · ");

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
        : '<li class="aviso">Nenhum lançamento neste dia.</li>';
}

function limparDetalhe() {
    document.getElementById("detalhe-titulo").textContent = "Escolha um dia";
    document.getElementById("detalhe-resumo").textContent = "Clique num dia do calendário para ver os lançamentos.";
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

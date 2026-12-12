/*
 * orcamento.js
 * Controla a tela de Orçamento (templates/orcamento.html):
 *   - escolhe o mês (‹ ›) e o modo de redistribuição
 *   - mostra avisos de negativado, destaque do dia, cards e tabela
 *   - salva o planejado, copia do mês anterior
 *   - remaneja orçamento entre categorias (e desfaz)
 */

// --- Referências aos elementos ---
const campoMes = document.getElementById("campo-mes");
const campoModo = document.getElementById("campo-modo");
const corpoTabela = document.getElementById("corpo-tabela");
const rodapeTabela = document.getElementById("rodape-tabela");
const listaAvisos = document.getElementById("lista-avisos");
const formRemanejar = document.getElementById("form-remanejar");
const msg = document.getElementById("msg");
const msgRemanejar = document.getElementById("msg-remanejar");

// Último orçamento carregado (usado pelos botões "Cobrir")
let orcamentoAtual = null;

// Textos de cada nível de aviso
const TEXTO_NIVEL = {
    dia: "passou do limite de hoje",
    semana: "passou do orçamento da semana",
    mes: "estourou o orçamento do mês",
};

// Explicação do modo escolhido (aparece abaixo da tabela)
const TEXTO_MODO = {
    proximo_dia: "Modo próximo dia: o que sobra hoje vira saldo extra amanhã; o que passa, é descontado de amanhã.",
    semana: "Modo semana: sobras e excessos são divididos entre os dias que faltam na semana (seg–dom).",
    mes: "Modo mês: sobras e excessos são divididos entre todos os dias que faltam no mês.",
};

const NOME_STATUS = {
    ok: "Dentro do orçamento",
    atencao: "Atenção: passou de 80%",
    estourou: "Estourou o orçamento",
    sem_orcamento: "Sem orçamento",
};

/** Valor em reais com classe vermelha quando negativo. */
function reaisComSinal(valor) {
    if (valor === null || valor === undefined) return "–";
    return `<span class="${valor < 0 ? "negativo" : ""}">${formatarReais(valor)}</span>`;
}


/* ===================================================================
 * 1. MÊS E MODO
 * =================================================================== */
campoMes.value = hojeISO().slice(0, 7);   // "2026-12-12" -> "2026-12"

/** Soma 'quantos' meses ao campo e recarrega. */
function mudarMes(quantos) {
    const [ano, mes] = campoMes.value.split("-").map(Number);
    campoMes.value = dataISO(new Date(ano, mes - 1 + quantos, 1)).slice(0, 7);
    carregarOrcamento();
}
document.getElementById("btn-mes-anterior").addEventListener("click", () => mudarMes(-1));
document.getElementById("btn-mes-seguinte").addEventListener("click", () => mudarMes(1));
campoMes.addEventListener("change", carregarOrcamento);

// Trocar o modo salva na hora e recalcula
campoModo.addEventListener("change", async () => {
    try {
        await chamarApi("/api/orcamento/modo", "PUT", { modo: campoModo.value });
        carregarOrcamento();
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
});


/* ===================================================================
 * 2. CARREGAR E DESENHAR
 * =================================================================== */
async function carregarOrcamento() {
    if (!campoMes.value) return;
    const dados = await chamarApi(`/api/orcamento?mes=${campoMes.value}`);
    orcamentoAtual = dados;

    campoModo.value = dados.modo;
    document.getElementById("legenda-modo").textContent = TEXTO_MODO[dados.modo];

    desenharAvisos(dados);
    desenharDestaque(dados);
    desenharCards(dados);
    desenharTabela(dados);
    desenharRemanejamento(dados);
}

/** Lista vermelha de avisos, um por categoria, com botão "Cobrir". */
function desenharAvisos(dados) {
    listaAvisos.hidden = dados.avisos.length === 0;

    // Agrupa os avisos por categoria: "Alimentação: passou do limite de hoje (R$ 5), ..."
    const porCategoria = {};
    for (const a of dados.avisos) {
        (porCategoria[a.categoria_id] ??= { nome: a.categoria, semOrc: a.sem_orcamento, avisos: [] }).avisos.push(a);
    }

    listaAvisos.innerHTML = Object.entries(porCategoria).map(([id, grupo]) => {
        const partes = grupo.avisos
            .map(a => `${TEXTO_NIVEL[a.nivel]} em <b>${formatarReais(a.excesso)}</b>`)
            .join(" · ");
        // Valor sugerido para cobrir: o maior excesso (normalmente o do mês, se houver)
        const sugestao = Math.max(...grupo.avisos.map(a => a.excesso));
        const extra = grupo.semOrc ? " <small>(categoria sem orçamento)</small>" : "";
        return `
            <div class="aviso-item">
                <span>⚠ <b>${escaparHtml(grupo.nome)}</b>${extra}: ${partes}</span>
                <button class="secundario" onclick="prepararCobertura(${id}, ${sugestao})">Cobrir com outra categoria</button>
            </div>`;
    }).join("");
}

/** Bloco grande do dia: verde se ainda pode gastar, vermelho se negativado. */
function desenharDestaque(dados) {
    const caixa = document.getElementById("destaque-hoje");
    const t = dados.total;
    caixa.hidden = dados.situacao !== "atual" || !t.efetivo;
    if (caixa.hidden) return;

    const negativado = t.ainda_pode_hoje < 0;
    caixa.classList.toggle("zerado", negativado);
    document.getElementById("hoje-titulo").textContent =
        negativado ? "Hoje você está negativado em" : "Hoje você ainda pode gastar";
    document.getElementById("hoje-pode").textContent = formatarReais(Math.abs(t.ainda_pode_hoje));
    document.getElementById("hoje-detalhe").textContent =
        `Limite de hoje ${formatarReais(t.limite_hoje)} · já gastou ${formatarReais(t.gasto_hoje)}` +
        (negativado ? " · o excesso será descontado conforme o modo escolhido" : "");
}

/** Cards de resumo. */
function desenharCards(dados) {
    const t = dados.total;
    document.getElementById("tot-mensal").textContent = formatarReais(t.efetivo);
    // Diário/semanal só das variáveis; as fixas aparecem separadas
    document.getElementById("tot-divisao").textContent =
        `variáveis: ${formatarReais(t.diario)}/dia · ${formatarReais(t.semanal)}/semana` +
        (t.efetivo_fixo ? ` · fixas: ${formatarReais(t.efetivo_fixo)}` : "");

    document.getElementById("tot-gasto").textContent = formatarReais(t.gasto);
    document.getElementById("tot-percentual").textContent = t.percentual !== null ? `${t.percentual}% do orçamento` : "";

    document.getElementById("tot-restante").innerHTML = reaisComSinal(t.restante);
    const textoDias = {
        atual: `${dados.dias_restantes} dia(s) restante(s), contando hoje`,
        passado: "mês encerrado",
        futuro: "mês ainda não começou",
    };
    document.getElementById("tot-dias").textContent = textoDias[dados.situacao];

    // Semana atual (só faz sentido no mês atual)
    if (dados.situacao === "atual") {
        document.getElementById("tot-semana").innerHTML = reaisComSinal(t.semana_saldo);
        document.getElementById("tot-semana-detalhe").textContent =
            `gastou ${formatarReais(t.semana_gasto)} de ${formatarReais(t.semana_orcamento)} ` +
            `(dias ${dados.semana_inicio} a ${dados.semana_fim})`;
    } else {
        document.getElementById("tot-semana").textContent = "–";
        document.getElementById("tot-semana-detalhe").textContent = "";
    }

    document.getElementById("tot-sem-orc").textContent = formatarReais(dados.gasto_sem_orcamento);
}

/** Tabela: uma linha por categoria + rodapé com o total. */
function desenharTabela(dados) {
    corpoTabela.innerHTML = dados.categorias.map(c => desenharLinha(c, dados)).join("");

    const t = dados.total;
    rodapeTabela.innerHTML = `
        <tr>
            <th>Total</th>
            <th class="num">${formatarReais(t.planejado)}</th>
            <th class="num"></th>
            <th class="num">${formatarReais(t.diario)}</th>
            <th class="num">${textoSemana(t)}</th>
            <th class="num">${formatarReais(t.gasto)}</th>
            <th class="num">${reaisComSinal(t.restante)}</th>
            <th>${desenharBarra(t)}</th>
            <th class="num">${reaisComSinal(t.ainda_pode_hoje)}</th>
        </tr>`;
}

/** "R$ 37 / R$ 70" da semana atual (vermelho se passou). */
function textoSemana(linha) {
    if (linha.semana_orcamento === null) return "–";
    const passou = linha.semana_gasto > linha.semana_orcamento;
    return `<span class="${passou ? "negativo" : ""}">${formatarReais(linha.semana_gasto)}</span>
            <small class="aviso">/ ${formatarReais(linha.semana_orcamento)}</small>`;
}

/** Texto do remanejado: "+R$ 20" recebido, "−R$ 10" enviado. */
function textoRemanejado(c) {
    const partes = [];
    if (c.recebido) partes.push(`<span class="positivo">+${formatarReais(c.recebido)}</span>`);
    if (c.enviado) partes.push(`<span class="negativo">−${formatarReais(c.enviado)}</span>`);
    return partes.join("<br>") || "";
}

/** Uma linha <tr> da tabela. */
function desenharLinha(c, dados) {
    const comOrc = c.tem_orcamento;
    const negativada = c.avisos.length > 0;

    // Categoria fixa não tem diário/semana/pode hoje: mostra "fixa" nessas colunas
    const fixaTxt = '<small class="aviso">fixa</small>';
    const diario = c.fixa ? fixaTxt : (comOrc ? formatarReais(c.diario) : "–");
    const semana = c.fixa ? fixaTxt : (comOrc || c.semana_gasto ? textoSemana(c) : "–");
    const podeHoje = c.fixa ? fixaTxt : reaisComSinal(c.ainda_pode_hoje);

    return `
        <tr class="${comOrc ? "" : "sem-orc"} ${negativada ? "linha-negativada" : ""}">
            <td>
                <span class="bolinha" style="background:${c.cor}"></span>${escaparHtml(c.nome)}
                <!-- Caixinha "fixa": salva na hora ao marcar/desmarcar -->
                <label class="marca-fixa" title="Conta fixa (aluguel, contas mensais): fica fora do limite diário e semanal">
                    <input type="checkbox" ${c.fixa ? "checked" : ""}
                           onchange="mudarFixa(${c.categoria_id}, this.checked)"> fixa
                </label>
            </td>
            <td class="num">
                <input class="campo-valor" type="number" min="0" step="0.01"
                       data-categoria="${c.categoria_id}"
                       value="${c.planejado || ""}" placeholder="0,00">
            </td>
            <td class="num">${textoRemanejado(c)}</td>
            <td class="num">${diario}</td>
            <td class="num">${semana}</td>
            <td class="num">${formatarReais(c.gasto)}</td>
            <td class="num">${comOrc || c.gasto ? reaisComSinal(c.restante) : "–"}</td>
            <td>${desenharBarra(c)}</td>
            <td class="num pode-hoje">${podeHoje}</td>
        </tr>`;
}

/**
 * Marca/desmarca a categoria como fixa e recalcula a tela.
 * Antes de recarregar, guarda os valores digitados e ainda não salvos,
 * para não perdê-los quando a tabela for redesenhada.
 */
async function mudarFixa(categoriaId, fixa) {
    const naoSalvos = {};
    corpoTabela.querySelectorAll(".campo-valor").forEach(c => naoSalvos[c.dataset.categoria] = c.value);
    try {
        await chamarApi(`/api/categorias/${categoriaId}/fixa`, "PUT", { fixa });
        await carregarOrcamento();
        corpoTabela.querySelectorAll(".campo-valor").forEach(c => {
            if (c.dataset.categoria in naoSalvos) c.value = naoSalvos[c.dataset.categoria];
        });
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
}

/** Barra de progresso colorida conforme o status. */
function desenharBarra(linha) {
    if (linha.percentual === null) {
        return linha.status === "estourou" ? '<span class="negativo">gasto sem orçamento</span>' : "";
    }
    const largura = Math.min(linha.percentual, 100);
    return `
        <div class="uso" title="${NOME_STATUS[linha.status]}">
            <div class="barra barra-${linha.status}"><div style="width:${largura}%"></div></div>
            <small>${linha.percentual}%</small>
        </div>`;
}


/* ===================================================================
 * 3. SALVAR PLANEJADO / COPIAR MÊS ANTERIOR
 * =================================================================== */
document.getElementById("btn-salvar").addEventListener("click", async () => {
    const valores = {};
    corpoTabela.querySelectorAll(".campo-valor").forEach(campo => {
        valores[campo.dataset.categoria] = campo.value;
    });
    try {
        const resposta = await chamarApi("/api/orcamento", "PUT", { mes: campoMes.value, valores });
        mostrarMensagem(msg, resposta.mensagem);
        carregarOrcamento();
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
});

// Enter dentro de um campo de valor também salva
corpoTabela.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && evento.target.matches(".campo-valor")) {
        document.getElementById("btn-salvar").click();
    }
});

document.getElementById("btn-copiar").addEventListener("click", async () => {
    try {
        const resposta = await chamarApi("/api/orcamento/copiar", "POST", { mes: campoMes.value });
        mostrarMensagem(msg, resposta.mensagem);
        carregarOrcamento();
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
});


/* ===================================================================
 * 4. REMANEJAMENTO
 * =================================================================== */

/** Preenche os selects e o histórico de remanejamentos do mês. */
function desenharRemanejamento(dados) {
    // --- "Tirar de": só categorias com saldo positivo, mostrando quanto têm ---
    const origens = dados.categorias.filter(c => c.restante > 0);
    formRemanejar.elements["categoria_origem_id"].innerHTML = origens.length
        ? origens.map(c => `<option value="${c.categoria_id}">${escaparHtml(c.nome)} (sobra ${formatarReais(c.restante)})</option>`).join("")
        : '<option value="">nenhuma categoria com sobra</option>';

    // --- "Colocar em": todas, com as negativadas primeiro ---
    const destinos = [...dados.categorias].sort((a, b) => a.restante - b.restante);
    formRemanejar.elements["categoria_destino_id"].innerHTML = destinos
        .map(c => `<option value="${c.categoria_id}">${escaparHtml(c.nome)}${c.restante < 0 ? ` (negativo ${formatarReais(c.restante)})` : ""}</option>`)
        .join("");

    // --- Histórico ---
    document.getElementById("lista-remanejamentos").innerHTML = dados.remanejamentos.map(r => `
        <li>
            <span>${escaparHtml(r.origem_nome)} → ${escaparHtml(r.destino_nome)}: <b>${formatarReais(r.valor)}</b>
                ${r.observacao ? `<small class="aviso">· ${escaparHtml(r.observacao)}</small>` : ""}</span>
            <button class="link perigo" onclick="desfazerRemanejamento(${r.id})">Desfazer</button>
        </li>`).join("");
}

/**
 * Chamado pelo botão "Cobrir com outra categoria" de um aviso:
 * já escolhe o destino, sugere o valor e rola até o formulário.
 */
function prepararCobertura(categoriaId, valor) {
    formRemanejar.elements["categoria_destino_id"].value = categoriaId;
    formRemanejar.elements["valor"].value = valor.toFixed(2);
    document.getElementById("caixa-remanejar").scrollIntoView({ behavior: "smooth" });
    formRemanejar.elements["categoria_origem_id"].focus();
}

formRemanejar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const dados = { ...Object.fromEntries(new FormData(formRemanejar)), mes: campoMes.value };
    try {
        const resposta = await chamarApi("/api/orcamento/remanejar", "POST", dados);
        mostrarMensagem(msgRemanejar, resposta.mensagem);
        formRemanejar.reset();
        carregarOrcamento();
    } catch (erro) {
        mostrarMensagem(msgRemanejar, erro.message, true);
    }
});

async function desfazerRemanejamento(id) {
    if (!confirm("Desfazer este remanejamento?")) return;
    try {
        const resposta = await chamarApi(`/api/orcamento/remanejar/${id}`, "DELETE");
        mostrarMensagem(msgRemanejar, resposta.mensagem);
        carregarOrcamento();
    } catch (erro) {
        mostrarMensagem(msgRemanejar, erro.message, true);
    }
}


/** Mostra uma mensagem num elemento (vermelha se for erro). */
function mostrarMensagem(elemento, texto, ehErro = false) {
    elemento.textContent = texto;
    elemento.classList.toggle("erro", ehErro);
}

// --- Virada do dia com a página aberta: novo "pode gastar hoje" ---
observarViradaDoDia((novoDia, diaAnterior) => {
    // Se estava no mês de ontem, acompanha o mês de hoje (ex.: 31/12 -> 01/01)
    if (campoMes.value === diaAnterior.slice(0, 7)) campoMes.value = novoDia.slice(0, 7);
    carregarOrcamento();
});

// --- Ao abrir a página ---
carregarOrcamento();

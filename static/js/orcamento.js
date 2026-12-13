/*
 * orcamento.js
 * Controla a tela de Orçamento (templates/orcamento.html):
 *   - escolhe o mês (‹ ›)
 *   - mostra avisos, cards e tabela
 *   - categoria FIXA: valor do mês digitado na tabela ("Salvar orçamento")
 *   - categoria DIÁRIA: valor por dia + dias da semana, no editor "Definir"
 *     (salva na hora; o valor do mês é calculado pelo servidor)
 *   - copia do mês anterior, remaneja entre categorias, cadastra categorias
 */

// --- Referências aos elementos ---
const campoMes = document.getElementById("campo-mes");
const corpoTabela = document.getElementById("corpo-tabela");
const rodapeTabela = document.getElementById("rodape-tabela");
const listaAvisos = document.getElementById("lista-avisos");
const formRemanejar = document.getElementById("form-remanejar");
const msg = document.getElementById("msg");
const msgRemanejar = document.getElementById("msg-remanejar");

// Último orçamento carregado (usado pelos botões "Cobrir" e pelo editor diário)
let orcamentoAtual = null;

// Textos de cada nível de aviso
const TEXTO_NIVEL = {
    dia: "passou do orçado de hoje",
    semana: "passou do orçado da semana",
    mes: "estourou o orçamento do mês",
};

const NOME_STATUS = {
    ok: "Dentro do orçamento",
    atencao: "Atenção: passou de 80%",
    estourou: "Estourou o orçamento",
    sem_orcamento: "Sem orçamento",
};

// Dias da semana na ordem do date.weekday() do Python (0 = segunda)
const NOMES_DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];

/** Valor em reais com classe vermelha quando negativo. */
function reaisComSinal(valor) {
    if (valor === null || valor === undefined) return "–";
    return `<span class="${valor < 0 ? "negativo" : ""}">${formatarReais(valor)}</span>`;
}


/* ===================================================================
 * 1. MÊS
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


/* ===================================================================
 * 2. CARREGAR E DESENHAR
 * =================================================================== */
async function carregarOrcamento() {
    if (!campoMes.value) return;
    const dados = await chamarApi(`/api/orcamento?mes=${campoMes.value}`);
    orcamentoAtual = dados;

    desenharAvisos(dados);
    desenharCards(dados);
    desenharTabela(dados);
    desenharRemanejamento(dados);
}

/** Lista vermelha de avisos, um por categoria, com botão "Cobrir". */
function desenharAvisos(dados) {
    listaAvisos.hidden = dados.avisos.length === 0;

    // Agrupa os avisos por categoria: "Alimentação: passou do orçado de hoje (R$ 5), ..."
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

/** Cards de resumo. */
function desenharCards(dados) {
    const t = dados.total;
    animarNumero(document.getElementById("tot-mensal"), t.efetivo);   // "conta" até o valor (comum.js)
    const partes = [];
    if (t.efetivo_diario) partes.push(`diárias: ${formatarReais(t.efetivo_diario)}`);
    if (t.efetivo_fixo) partes.push(`fixas/mensais: ${formatarReais(t.efetivo_fixo)}`);
    document.getElementById("tot-divisao").textContent = partes.join(" · ");

    animarNumero(document.getElementById("tot-gasto"), t.gasto);
    document.getElementById("tot-percentual").textContent = t.percentual !== null ? `${t.percentual}% do orçamento` : "";

    document.getElementById("tot-restante").innerHTML = reaisComSinal(t.restante);
    const textoDias = {
        atual: `${dados.dias_restantes} dia(s) restante(s), contando hoje`,
        passado: "mês encerrado",
        futuro: "mês ainda não começou",
    };
    document.getElementById("tot-dias").textContent = textoDias[dados.situacao];

    // Hoje e semana: só no mês atual e só com categorias diárias
    const temHoje = dados.situacao === "atual" && t.modo_diario;
    document.getElementById("tot-hoje").innerHTML = temHoje ? reaisComSinal(t.saldo_hoje) : "–";
    let detalheHoje = "";
    if (temHoje && t.orcado_hoje === 0) {
        detalheHoje = `nada orçado para hoje (fora dos dias marcados) · gastou ${formatarReais(t.gasto_hoje)}`;
    } else if (temHoje) {
        detalheHoje = `orçado ${formatarReais(t.orcado_hoje)} · gastou ${formatarReais(t.gasto_hoje)}`;
    } else if (dados.situacao === "atual") {
        detalheHoje = "defina o valor por dia de uma categoria";
    }
    document.getElementById("tot-hoje-detalhe").textContent = detalheHoje;

    if (temHoje) {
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
    editorAberto = null;
    corpoTabela.innerHTML = dados.categorias.map(c => desenharLinha(c, dados)).join("");

    const t = dados.total;
    rodapeTabela.innerHTML = `
        <tr>
            <th>Total</th>
            <th class="num"></th>
            <th class="num">${formatarReais(t.planejado)}</th>
            <th class="num"></th>
            <th class="num">${dados.situacao === "atual" ? gastoDe(t.gasto_hoje, t.orcado_hoje) : "–"}</th>
            <th class="num">${gastoDe(t.semana_gasto, t.semana_orcamento)}</th>
            <th class="num">${formatarReais(t.gasto)}</th>
            <th class="num">${reaisComSinal(t.restante)}</th>
            <th>${desenharBarra(t)}</th>
        </tr>`;
}

/** "R$ 20 / R$ 15": gasto de quanto estava orçado (vermelho se passou). */
function gastoDe(gasto, orcado) {
    if (orcado === null || orcado === undefined) return "–";
    const passou = gasto > orcado + 0.005;
    return `<span class="${passou ? "negativo" : ""}">${formatarReais(gasto)}</span>
            <small class="aviso">/ ${formatarReais(orcado)}</small>`;
}

/** Texto do remanejado: "+R$ 20" recebido, "−R$ 10" enviado. */
function textoRemanejado(c) {
    const partes = [];
    if (c.recebido) partes.push(`<span class="positivo">+${formatarReais(c.recebido)}</span>`);
    if (c.enviado) partes.push(`<span class="negativo">−${formatarReais(c.enviado)}</span>`);
    return partes.join("<br>") || "";
}

/** Coluna "Valor por dia": fixa -> "fixa"; diária -> "R$ 15 · seg–sex" + botão para definir. */
function celulaDiario(c) {
    if (c.fixa) return '<small class="aviso">fixa (só mês)</small>';
    if (!c.ativa) return c.modo_diario ? `${formatarReais(c.diario)} <small class="aviso">${c.texto_dias}</small>` : "–";
    const rotulo = c.modo_diario
        ? `${formatarReais(c.diario)} <small>${c.texto_dias}</small> ✎`
        : "Definir";
    return `<button type="button" class="link botao-diario" onclick="abrirEditorDiario(${c.categoria_id})"
                    title="Definir quanto pode gastar por dia e em quais dias">${rotulo}</button>`;
}

/** Coluna "Planejado no mês": fixa -> campo editável; diária -> calculado (só leitura). */
function celulaPlanejado(c) {
    if (c.fixa) {
        return `<input class="campo-valor" type="number" min="0" step="0.01"
                       data-categoria="${c.categoria_id}"
                       value="${c.planejado || ""}" placeholder="0,00">`;
    }
    if (c.modo_diario) {
        return `${formatarReais(c.planejado)}<br><small class="aviso">${c.dias_ativos} dia(s) no mês</small>`;
    }
    // Diária com orçamento antigo só mensal: mostra e pede para definir o diário
    return c.planejado
        ? `${formatarReais(c.planejado)}<br><small class="aviso">só mensal: defina o valor por dia</small>`
        : "–";
}

/** Uma linha <tr> da tabela. */
function desenharLinha(c, dados) {
    const comOrc = c.tem_orcamento;
    const negativada = c.avisos.length > 0;
    const soMes = '<small class="aviso">–</small>';
    const hoje = c.modo_diario && dados.situacao === "atual" ? gastoDe(c.gasto_hoje, c.orcado_hoje) : soMes;
    const semana = c.modo_diario && dados.situacao === "atual" ? gastoDe(c.semana_gasto, c.semana_orcamento) : soMes;

    return `
        <tr class="${comOrc ? "" : "sem-orc"} ${negativada ? "linha-negativada" : ""}" data-linha="${c.categoria_id}">
            <td>
                <span class="bolinha" style="background:${c.cor}"></span>${escaparHtml(c.nome)}
                ${c.ativa ? `
                <!-- Caixinha "fixa": salva na hora ao marcar/desmarcar -->
                <label class="marca-fixa" title="Conta fixa (aluguel, contas mensais): valor do mês, sem conta diária">
                    <input type="checkbox" ${c.fixa ? "checked" : ""}
                           onchange="mudarFixa(${c.categoria_id}, this.checked)"> fixa
                </label>
                <button type="button" class="link icone" title="Editar categoria"
                        onclick="editarCategoria(${c.categoria_id})">✎</button>
                <button type="button" class="link perigo icone" title="Remover categoria"
                        onclick="removerCategoria(${c.categoria_id})">🗑</button>`
                : '<small class="aviso">(arquivada)</small>'}
            </td>
            <td class="num">${celulaDiario(c)}</td>
            <td class="num">${celulaPlanejado(c)}</td>
            <td class="num">${textoRemanejado(c)}</td>
            <td class="num">${hoje}</td>
            <td class="num">${semana}</td>
            <td class="num">${formatarReais(c.gasto)}</td>
            <td class="num">${comOrc || c.gasto ? reaisComSinal(c.restante) : "–"}</td>
            <td>${desenharBarra(c)}</td>
        </tr>`;
}


/* ===================================================================
 * 2b. EDITOR DO VALOR POR DIA (abre uma linha logo abaixo da categoria)
 * =================================================================== */
let editorAberto = null;   // id da categoria com o editor aberto

/** Quantos dias do mês do campo caem nos dias da semana marcados. */
function contarDias(dias) {
    const [ano, mes] = campoMes.value.split("-").map(Number);
    const total = new Date(ano, mes, 0).getDate();          // dia 0 do mês seguinte = último dia
    let n = 0;
    for (let d = 1; d <= total; d++) {
        const semana = (new Date(ano, mes - 1, d).getDay() + 6) % 7;   // JS: 0 = domingo -> 6
        if (dias.includes(semana)) n++;
    }
    return n;
}

function fecharEditorDiario() {
    corpoTabela.querySelector(".linha-editor")?.remove();
    editorAberto = null;
}

function abrirEditorDiario(categoriaId) {
    const jaAberto = editorAberto === categoriaId;
    fecharEditorDiario();
    if (jaAberto) return;   // clicar de novo fecha

    const c = orcamentoAtual.categorias.find(x => x.categoria_id === categoriaId);
    const linha = corpoTabela.querySelector(`tr[data-linha="${categoriaId}"]`);
    if (!c || !linha) return;
    editorAberto = categoriaId;

    // Começa com o que já está salvo; categoria nova sugere seg–sex
    const dias = c.dias_semana.length ? c.dias_semana : [0, 1, 2, 3, 4];
    const caixinhas = NOMES_DIAS.map((nome, i) => `
        <label class="dia-check"><input type="checkbox" value="${i}" ${dias.includes(i) ? "checked" : ""}> ${nome}</label>`).join("");

    linha.insertAdjacentHTML("afterend", `
        <tr class="linha-editor"><td colspan="9">
            <form class="editor-diario" id="editor-diario">
                <strong>${escaparHtml(c.nome)}: quanto posso gastar por dia?</strong>
                <label>Valor por dia (R$)
                    <input name="diario" type="number" min="0" step="0.01" value="${c.diario || ""}" placeholder="ex.: 15,00" required>
                </label>
                <fieldset class="dias-semana">
                    <legend>Vale nos dias</legend>
                    ${caixinhas}
                    <span class="atalhos">
                        <button type="button" class="link" data-dias="0,1,2,3,4">seg–sex</button>
                        <button type="button" class="link" data-dias="5,6">fim de semana</button>
                        <button type="button" class="link" data-dias="0,1,2,3,4,5,6">todos</button>
                    </span>
                </fieldset>
                <span class="previa" id="previa-diario"></span>
                <div class="acoes">
                    <button type="submit">Salvar</button>
                    <button type="button" class="secundario" onclick="fecharEditorDiario()">Cancelar</button>
                    ${c.modo_diario ? `<button type="button" class="link perigo" onclick="removerDiario(${categoriaId})">Tirar orçamento deste mês</button>` : ""}
                </div>
                <p class="mensagem" id="msg-diario"></p>
            </form>
        </td></tr>`);

    const form = document.getElementById("editor-diario");
    form.addEventListener("input", atualizarPrevia);
    form.querySelectorAll(".atalhos button").forEach(b => b.addEventListener("click", () => {
        const marcar = b.dataset.dias.split(",").map(Number);
        form.querySelectorAll(".dia-check input").forEach(cx => cx.checked = marcar.includes(Number(cx.value)));
        atualizarPrevia();
    }));
    form.addEventListener("submit", (evento) => { evento.preventDefault(); salvarDiario(categoriaId); });
    atualizarPrevia();
    form.elements["diario"].focus();
}

/** Lê o editor: {diario, dias_semana}. */
function lerEditor() {
    const form = document.getElementById("editor-diario");
    return {
        diario: form.elements["diario"].value,
        dias_semana: [...form.querySelectorAll(".dia-check input:checked")].map(cx => Number(cx.value)),
    };
}

/** "= R$ 345,00 no mês (23 dias)" enquanto digita. */
function atualizarPrevia() {
    const { diario, dias_semana } = lerEditor();
    const n = contarDias(dias_semana);
    const valor = Number(diario) || 0;
    document.getElementById("previa-diario").innerHTML = dias_semana.length
        ? `= <b>${formatarReais(valor * n)}</b> no mês (${n} dia(s))`
        : '<span class="negativo">marque pelo menos um dia</span>';
}

async function salvarDiario(categoriaId, valores = null) {
    const corpo = { mes: campoMes.value, categoria_id: categoriaId, ...(valores || lerEditor()) };
    try {
        const resposta = await chamarApi("/api/orcamento/diario", "PUT", corpo);
        mostrarMensagem(msg, resposta.mensagem);
        await recarregarMantendoDigitados();
    } catch (erro) {
        const alvo = document.getElementById("msg-diario") || msg;
        mostrarMensagem(alvo, erro.message, true);
    }
}

function removerDiario(categoriaId) {
    if (!confirm("Tirar o orçamento desta categoria neste mês?")) return;
    salvarDiario(categoriaId, { diario: 0, dias_semana: [] });
}

/**
 * Marca/desmarca a categoria como fixa e recalcula a tela.
 * Antes de recarregar, guarda os valores digitados e ainda não salvos,
 * para não perdê-los quando a tabela for redesenhada.
 */
async function mudarFixa(categoriaId, fixa) {
    try {
        await chamarApi(`/api/categorias/${categoriaId}/fixa`, "PUT", { fixa });
        await recarregarMantendoDigitados();
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
}

/**
 * Recarrega a tela sem perder os valores digitados e ainda não salvos
 * (a tabela é redesenhada do zero a cada carga).
 */
async function recarregarMantendoDigitados() {
    const naoSalvos = {};
    corpoTabela.querySelectorAll(".campo-valor").forEach(c => naoSalvos[c.dataset.categoria] = c.value);
    await carregarOrcamento();
    corpoTabela.querySelectorAll(".campo-valor").forEach(c => {
        if (c.dataset.categoria in naoSalvos) c.value = naoSalvos[c.dataset.categoria];
    });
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


/* ===================================================================
 * 5. CATEGORIAS: criar, editar, remover/arquivar
 * =================================================================== */
const caixaCategoria = document.getElementById("caixa-categoria");
const formCategoria = document.getElementById("form-categoria");
const msgCategoria = document.getElementById("msg-categoria");
let categoriasCadastradas = [];   // todas as ativas (despesa e receita), de /api/categorias

/** Busca as categorias e atualiza a lista de receitas da caixa. */
async function carregarCategorias() {
    categoriasCadastradas = await chamarApi("/api/categorias");
    const receitas = categoriasCadastradas.filter(c => c.tipo === "receita");
    document.getElementById("lista-receitas").innerHTML = receitas.length
        ? receitas.map(c => `
            <span class="chip-categoria">
                <span class="bolinha" style="background:${c.cor}"></span>${escaparHtml(c.nome)}
                <button type="button" class="link icone" title="Editar" onclick="editarCategoria(${c.id})">✎</button>
                <button type="button" class="link perigo icone" title="Remover" onclick="removerCategoria(${c.id})">🗑</button>
            </span>`).join("")
        : "nenhuma";
}

/** Abre a caixa vazia (nova) ou preenchida com a categoria (edição). */
function abrirFormCategoria(categoria = null) {
    formCategoria.reset();
    msgCategoria.textContent = "";
    const el = formCategoria.elements;
    el["id"].value = categoria ? categoria.id : "";
    el["nome"].value = categoria ? categoria.nome : "";
    el["tipo"].value = categoria ? categoria.tipo : "despesa";
    el["tipo"].disabled = !!categoria;                // o tipo não muda depois de criada
    el["cor"].value = categoria ? categoria.cor : corAleatoria();
    el["fixa"].checked = categoria ? !!categoria.fixa : false;
    atualizarCampoFixa();

    document.getElementById("titulo-categoria").textContent =
        categoria ? `Editar categoria: ${categoria.nome}` : "Nova categoria";
    document.getElementById("btn-salvar-categoria").textContent = categoria ? "Salvar alterações" : "Criar categoria";
    caixaCategoria.hidden = false;
    caixaCategoria.scrollIntoView({ behavior: "smooth", block: "nearest" });
    el["nome"].focus();
}

function fecharFormCategoria() {
    caixaCategoria.hidden = true;
}

/** "Fixa" só existe para despesa. */
function atualizarCampoFixa() {
    formCategoria.querySelector(".so-despesa").hidden = formCategoria.elements["tipo"].value !== "despesa";
}

/** Cor inicial sugerida para uma categoria nova (tons médios, legíveis nos temas). */
function corAleatoria() {
    const cores = ["#e4572e", "#2e86ab", "#a23b72", "#3bb273", "#f18f01", "#5c4d7d", "#c73e1d", "#17a398", "#d1495b", "#6a4c93"];
    return cores[Math.floor(Math.random() * cores.length)];
}

function editarCategoria(id) {
    const categoria = categoriasCadastradas.find(c => c.id === id);
    if (categoria) abrirFormCategoria(categoria);
}

async function removerCategoria(id) {
    const categoria = categoriasCadastradas.find(c => c.id === id);
    if (!categoria) return;
    if (!confirm(`Remover a categoria "${categoria.nome}"?\n\nSe ela já tiver lançamentos ou orçamento, ` +
                 "será só arquivada: some das listas, mas o histórico continua.")) return;
    try {
        const resposta = await chamarApi(`/api/categorias/${id}`, "DELETE");
        mostrarMensagem(msg, resposta.mensagem);
        if (formCategoria.elements["id"].value == id) fecharFormCategoria();
        await carregarCategorias();
        await recarregarMantendoDigitados();
    } catch (erro) {
        mostrarMensagem(msg, erro.message, true);
    }
}

document.getElementById("btn-nova-categoria").addEventListener("click", () => abrirFormCategoria());
document.getElementById("btn-cancelar-categoria").addEventListener("click", fecharFormCategoria);
formCategoria.elements["tipo"].addEventListener("change", atualizarCampoFixa);

formCategoria.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const el = formCategoria.elements;
    const dados = {
        nome: el["nome"].value,
        tipo: el["tipo"].value,
        cor: el["cor"].value,
        fixa: el["tipo"].value === "despesa" && el["fixa"].checked,
    };
    const id = el["id"].value;
    try {
        const categoria = id
            ? await chamarApi(`/api/categorias/${id}`, "PUT", dados)
            : await chamarApi("/api/categorias", "POST", dados);
        const proximoPasso = categoria.tipo === "receita" ? ""
            : categoria.fixa ? " Digite o valor do mês na tabela e clique em Salvar orçamento."
            : " Clique em Definir para escolher o valor por dia.";
        mostrarMensagem(msg, id ? `Categoria "${categoria.nome}" atualizada.`
                                : `Categoria "${categoria.nome}" criada.${proximoPasso}`);
        fecharFormCategoria();
        await carregarCategorias();
        await recarregarMantendoDigitados();
        // Categoria nova: já abre o lugar de definir o valor (campo do mês ou editor diário)
        if (!id && categoria.tipo === "despesa") {
            const campo = corpoTabela.querySelector(`.campo-valor[data-categoria="${categoria.id}"]`);
            if (campo) campo.focus();
            else abrirEditorDiario(categoria.id);
        }
    } catch (erro) {
        mostrarMensagem(msgCategoria, erro.message, true);
    }
});


/** Mostra uma mensagem num elemento (vermelha se for erro). */
function mostrarMensagem(elemento, texto, ehErro = false) {
    elemento.textContent = texto;
    elemento.classList.toggle("erro", ehErro);
}

// --- Virada do dia com a página aberta: recalcula o "hoje" ---
observarViradaDoDia((novoDia, diaAnterior) => {
    // Se estava no mês de ontem, acompanha o mês de hoje (ex.: 31/12 -> 01/01)
    if (campoMes.value === diaAnterior.slice(0, 7)) campoMes.value = novoDia.slice(0, 7);
    carregarOrcamento();
});

// --- Ao abrir a página ---
carregarCategorias();
carregarOrcamento();

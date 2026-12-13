/*
 * contas.js
 * Controla a tela de Contas (templates/contas.html):
 *   - carrega a lista e o resumo da API
 *   - mostra/esconde campos conforme o tipo (cartão x conta)
 *   - salva, edita e exclui contas
 *   - cartão: faturas separadas pelo ciclo (fechamento/vencimento) e pagamento
 */

// --- Referências aos elementos da página ---
const form = document.getElementById("form-conta");
const campoTipo = form.elements["tipo"];
const msgForm = document.getElementById("msg-form");
const btnCancelar = document.getElementById("btn-cancelar");
const tituloForm = document.getElementById("titulo-form");
const listaContas = document.getElementById("lista-contas");

// Nome amigável de cada tipo, para mostrar na lista
const NOMES_TIPO = {
    corrente: "Conta corrente",
    credito: "Cartão de crédito",
    dinheiro: "Dinheiro",
    investimento: "Investimento",
};

// Guarda as contas carregadas, para preencher o formulário ao clicar em "Editar"
let contasCarregadas = [];


/* ===================================================================
 * Mostra só os campos que fazem sentido para o tipo escolhido.
 * Cartão: limite + dias. Outros: saldo atual.
 * =================================================================== */
function ajustarCamposPorTipo() {
    const ehCartao = campoTipo.value === "credito";
    document.querySelectorAll(".so-cartao").forEach(el => el.hidden = !ehCartao);
    document.querySelectorAll(".so-conta").forEach(el => el.hidden = ehCartao);
}
campoTipo.addEventListener("change", ajustarCamposPorTipo);


/* ===================================================================
 * Busca contas + resumo na API e desenha tudo na tela.
 * =================================================================== */
async function carregarContas() {
    const { contas, resumo } = await chamarApi("/api/contas");
    contasCarregadas = contas;

    // --- Cards do topo ---
    // (animarNumero, do comum.js: o número "conta" até o valor)
    animarNumero(document.getElementById("resumo-contas"), resumo.total_em_contas);
    animarNumero(document.getElementById("resumo-faturas"), resumo.total_faturas);
    animarNumero(document.getElementById("resumo-limite"), resumo.limite_disponivel_total);
    animarNumero(document.getElementById("resumo-liquido"), resumo.liquido);

    // --- Lista vazia ---
    if (contas.length === 0) {
        listaContas.innerHTML = estadoVazio("contas", "Nenhuma conta cadastrada ainda. Use o formulário acima para criar a primeira.");
        return;
    }

    // --- Um cartão visual para cada conta ---
    listaContas.innerHTML = contas.map(desenharConta).join("");
}


/**
 * Gera o HTML de uma conta.
 * Cartão mostra fatura e barra de uso do limite; conta comum mostra o saldo.
 */
function desenharConta(c) {
    let detalhes;
    let botoesCartao = "";
    if (c.tipo === "credito" && c.ciclo) {
        detalhes = detalhesDoCiclo(c);
        botoesCartao = `
            <button class="link" onclick="abrirFaturas(${c.id})">Ver faturas</button>
            <button class="link" onclick="abrirFaturas(${c.id}, true)">Pagar</button>`;
    } else if (c.tipo === "credito") {
        // Percentual do limite já usado (0 a 100) para a barra
        const usado = c.limite > 0 ? Math.min(100, Math.max(0, (c.fatura_aberta / c.limite) * 100)) : 0;
        const dias = c.dia_fechamento
            ? `<small>Fecha dia ${c.dia_fechamento}${c.dia_vencimento ? ` · vence dia ${c.dia_vencimento}` : ""}</small>`
            : "";
        detalhes = `
            <p>Limite: <b>${formatarReais(c.limite)}</b></p>
            <p>Fatura: <b>${formatarReais(c.fatura_aberta)}</b></p>
            <p>Disponível: <b>${formatarReais(c.limite_disponivel)}</b></p>
            <div class="barra"><div style="width:${usado}%"></div></div>
            ${dias}
            <small class="aviso">Informe o dia de fechamento (Editar) para separar as faturas.</small>`;
    } else {
        detalhes = `<p class="saldo ${c.saldo_atual < 0 ? "negativo" : ""}">${formatarReais(c.saldo_atual)}</p>`;
    }

    return `
        <article class="conta conta-${c.tipo}">
            <header>
                <h4>${escaparHtml(c.nome)}</h4>
                <span class="etiqueta">${NOMES_TIPO[c.tipo]}</span>
            </header>
            ${detalhes}
            <footer>
                ${botoesCartao}
                <button class="link" onclick="editarConta(${c.id})">Editar</button>
                <button class="link perigo" onclick="excluirConta(${c.id})">Excluir</button>
            </footer>
        </article>`;
}


/** "04/01" a partir de "2027-01-04". */
function diaMes(iso) {
    return iso ? formatarData(iso).slice(0, 5) : "";
}

/**
 * Card do cartão com ciclo: fatura atual, a que está para pagar,
 * parcelas futuras, limite e melhor dia de compra.
 */
function detalhesDoCiclo(c) {
    const z = c.ciclo;
    const usado = c.limite > 0 ? Math.min(100, Math.max(0, (c.fatura_aberta / c.limite) * 100)) : 0;
    const linhas = [];

    linhas.push(`<p>Fatura atual (${z.atual.nome}): <b>${formatarReais(z.atual.restante)}</b>
        <small class="aviso">fecha ${diaMes(z.atual.fechamento)}</small></p>`);

    if (z.a_pagar) {
        const f = z.a_pagar;
        const atrasada = f.situacao === "atrasada";
        const vence = f.vencimento ? ` · ${atrasada ? "venceu" : "vence"} ${diaMes(f.vencimento)}` : "";
        linhas.push(`<p class="${atrasada ? "fatura-atrasada" : "fatura-pagar"}">
            ${atrasada ? "⚠ Atrasada" : "A pagar"} (${f.nome}): <b>${formatarReais(f.restante)}</b>
            <small>${vence}</small></p>`);
        if (z.a_pagar_total > f.restante + 0.005) {
            linhas.push(`<p class="fatura-atrasada"><small>Total em faturas fechadas: <b>${formatarReais(z.a_pagar_total)}</b></small></p>`);
        }
    } else if (z.ultima_fechada && z.ultima_fechada.total > 0) {
        linhas.push(`<p class="positivo"><small>✓ Fatura ${z.ultima_fechada.nome} paga</small></p>`);
    }
    if (z.futuras > 0) {
        linhas.push(`<p>Parcelas nas próximas faturas: <b>${formatarReais(z.futuras)}</b></p>`);
    }
    if (z.credito > 0) {
        linhas.push(`<p class="positivo">Crédito no cartão: <b>${formatarReais(z.credito)}</b></p>`);
    }

    const avisoVenc = z.sem_vencimento
        ? '<br><small class="fatura-atrasada">Informe o dia de vencimento (Editar) para saber quando pagar.</small>' : "";
    return `
        ${linhas.join("")}
        <p>Limite: <b>${formatarReais(c.limite)}</b> · Disponível: <b>${formatarReais(c.limite_disponivel)}</b></p>
        <div class="barra"><div style="width:${usado}%"></div></div>
        <small class="aviso">Fecha dia ${c.dia_fechamento}${c.dia_vencimento ? ` · vence dia ${c.dia_vencimento}` : ""}
            · melhor dia de compra: ${z.melhor_dia}</small>${avisoVenc}`;
}


/* ===================================================================
 * FATURAS de um cartão (seção que abre embaixo da lista)
 * =================================================================== */
const secaoFaturas = document.getElementById("secao-faturas");
const escolhaFatura = document.getElementById("escolha-fatura");
const formPagar = document.getElementById("form-pagar");
let cartaoAberto = null;      // { cartao, faturas, credito } da API
const SITUACAO = {
    aberta: "aberta (recebe compras)",
    fechada: "fechada · a pagar",
    atrasada: "⚠ atrasada",
    paga: "✓ paga",
    futura: "futura (parcelas)",
};

/**
 * Abre as faturas do cartão. pagar=true já escolhe a fatura a pagar
 * e coloca o cursor no valor.
 */
async function abrirFaturas(cartaoId, pagar = false, fechamentoEscolhido = null) {
    try {
        cartaoAberto = await chamarApi(`/api/contas/${cartaoId}/faturas`);
    } catch (erro) {
        mostrarMensagem(erro.message, true);
        return;
    }
    const { cartao, faturas, credito } = cartaoAberto;
    document.getElementById("titulo-faturas").textContent = `Faturas: ${cartao.nome}`;
    document.getElementById("credito-cartao").textContent =
        credito > 0 ? `Crédito no cartão (pago a mais): ${formatarReais(credito)}` : "";

    escolhaFatura.innerHTML = faturas.map(f =>
        `<option value="${f.fechamento}">${f.nome} · ${SITUACAO[f.situacao]} · ${formatarReais(f.situacao === "paga" ? f.total : f.restante)}</option>`
    ).join("");

    // Qual fatura mostrar: a pedida, a mais antiga a pagar, ou a atual
    const aPagar = [...faturas].reverse().find(f => f.situacao === "atrasada" || f.situacao === "fechada");
    const atual = faturas.find(f => f.situacao === "aberta");
    escolhaFatura.value = fechamentoEscolhido || ((pagar && aPagar) ? aPagar : (aPagar || atual)).fechamento;

    // Contas que podem pagar: as que não são cartão
    formPagar.elements["conta_id"].innerHTML = contasCarregadas
        .filter(c => c.tipo !== "credito")
        .map(c => `<option value="${c.id}">${escaparHtml(c.nome)} (${formatarReais(c.saldo_atual)})</option>`)
        .join("");
    formPagar.elements["data"].value = hojeISO();
    document.getElementById("msg-pagar").textContent = "";

    secaoFaturas.hidden = false;
    desenharFatura();
    secaoFaturas.scrollIntoView({ behavior: "smooth" });
    if (pagar) formPagar.elements["valor"].focus();
}

/** Desenha a fatura escolhida no select: cards, valor sugerido e lançamentos. */
function desenharFatura() {
    const f = cartaoAberto.faturas.find(x => x.fechamento === escolhaFatura.value);
    if (!f) return;

    const vence = f.vencimento ? formatarData(f.vencimento) : "dia de vencimento não informado";
    document.getElementById("cards-fatura").innerHTML = `
        <div class="card"><span>Compras de ${diaMes(f.inicio)} a ${diaMes(f.ultimo_dia_compras)}</span>
            <strong>${formatarReais(f.total)}</strong>
            ${f.estornos ? `<small class="aviso">estornos: −${formatarReais(f.estornos)}</small>` : ""}</div>
        <div class="card"><span>Pago</span><strong class="positivo">${formatarReais(f.pago)}</strong></div>
        <div class="card destaque"><span>Falta pagar</span>
            <strong class="${f.situacao === "atrasada" ? "negativo" : ""}">${formatarReais(f.restante)}</strong>
            <small class="aviso">${SITUACAO[f.situacao]}</small></div>
        <div class="card"><span>Fecha / vence</span>
            <strong>${diaMes(f.fechamento)}</strong><small class="aviso">vence: ${vence}</small></div>`;

    formPagar.elements["valor"].value = f.restante > 0 ? f.restante.toFixed(2) : "";
    formPagar.dataset.fatura = f.nome;

    const linhas = f.lancamentos.map(l => {
        const estorno = l.tipo === "receita";
        const parcela = l.total_parcelas ? ` <span class="etiqueta">${l.parcela_atual}/${l.total_parcelas}</span>` : "";
        const categoria = l.categoria_nome
            ? `<span class="bolinha" style="background:${l.categoria_cor}"></span>${escaparHtml(l.categoria_nome)}` : "";
        return `<tr>
            <td>${formatarData(l.data)}</td>
            <td>${escaparHtml(l.descricao)}${parcela}${estorno ? ' <span class="etiqueta">estorno</span>' : ""}</td>
            <td>${categoria}</td>
            <td class="num ${estorno ? "valor-receita" : "valor-despesa"}">${estorno ? "+" : "−"} ${formatarReais(l.valor)}</td>
        </tr>`;
    });
    const pagamentos = f.pagamentos.map(p => `<tr class="linha-pagamento">
            <td>${formatarData(p.data)}</td>
            <td>Pagamento <small class="aviso">de ${escaparHtml(p.conta_nome)}</small></td>
            <td></td>
            <td class="num valor-receita">+ ${formatarReais(p.valor)}</td>
        </tr>`);
    document.getElementById("corpo-fatura").innerHTML = linhas.length || pagamentos.length
        ? linhas.concat(pagamentos).join("")
        : linhaVazia(4, "vazio", "Nenhuma compra nesta fatura.");
}
escolhaFatura.addEventListener("change", desenharFatura);
document.getElementById("fechar-faturas").addEventListener("click", () => { secaoFaturas.hidden = true; });

/** Pagar = transferência da conta escolhida para o cartão. */
formPagar.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const msg = document.getElementById("msg-pagar");
    const dados = Object.fromEntries(new FormData(formPagar));
    const { cartao } = cartaoAberto;
    try {
        await chamarApi("/api/transacoes", "POST", {
            tipo: "transferencia",
            data: dados.data,
            descricao: `Pagamento fatura ${cartao.nome} ${formPagar.dataset.fatura}`,
            valor: dados.valor,
            conta_id: dados.conta_id,
            conta_destino_id: cartao.id,
        });
        avisar(`Pagamento de ${formatarReais(dados.valor)} registrado.`);
        const escolhida = escolhaFatura.value;
        await carregarContas();
        await abrirFaturas(cartao.id, false, escolhida);
    } catch (erro) {
        msg.textContent = erro.message;
        msg.classList.add("erro");
    }
});


/* ===================================================================
 * Envio do formulário: cria (POST) ou edita (PUT) conforme o campo id.
 * =================================================================== */
form.addEventListener("submit", async (evento) => {
    evento.preventDefault();  // impede o navegador de recarregar a página

    // Transforma os campos do formulário em objeto { nome: ..., tipo: ... }
    const dados = Object.fromEntries(new FormData(form));
    const id = dados.id;
    delete dados.id;

    try {
        if (id) {
            await chamarApi(`/api/contas/${id}`, "PUT", dados);
            mostrarMensagem("Conta atualizada.");
        } else {
            await chamarApi("/api/contas", "POST", dados);
            mostrarMensagem("Conta criada.");
        }
        limparFormulario();
        carregarContas();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    }
});


/* ===================================================================
 * Editar: copia os dados da conta para o formulário.
 * =================================================================== */
function editarConta(id) {
    const conta = contasCarregadas.find(c => c.id === id);
    if (!conta) return;

    // Preenche cada campo do formulário com o valor da conta
    for (const campo of ["id", "nome", "tipo", "saldo_inicial", "limite", "dia_fechamento", "dia_vencimento"]) {
        form.elements[campo].value = conta[campo] ?? "";
    }
    ajustarCamposPorTipo();
    tituloForm.textContent = `Editando: ${conta.nome}`;
    btnCancelar.hidden = false;
    form.scrollIntoView({ behavior: "smooth" });
}


/* ===================================================================
 * Excluir: pede confirmação e chama a API.
 * =================================================================== */
async function excluirConta(id) {
    const conta = contasCarregadas.find(c => c.id === id);
    if (!confirm(`Excluir a conta "${conta?.nome}"?`)) return;

    try {
        const resposta = await chamarApi(`/api/contas/${id}`, "DELETE");
        mostrarMensagem(resposta.mensagem);
        carregarContas();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    }
}


/* ===================================================================
 * Utilitários do formulário
 * =================================================================== */
function limparFormulario() {
    form.reset();
    form.elements["id"].value = "";
    tituloForm.textContent = "Nova conta";
    btnCancelar.hidden = true;
    ajustarCamposPorTipo();
}
btnCancelar.addEventListener("click", limparFormulario);

/** Mostra uma mensagem abaixo do formulário (vermelha se for erro). */
function mostrarMensagem(texto, ehErro = false) {
    msgForm.textContent = texto;
    msgForm.classList.toggle("erro", ehErro);
}


// --- Ao abrir a página ---
ajustarCamposPorTipo();
carregarContas();

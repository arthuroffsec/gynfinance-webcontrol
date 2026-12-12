/*
 * contas.js
 * Controla a tela de Contas (templates/contas.html):
 *   - carrega a lista e o resumo da API
 *   - mostra/esconde campos conforme o tipo (cartão x conta)
 *   - salva, edita e exclui contas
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
    document.getElementById("resumo-contas").textContent = formatarReais(resumo.total_em_contas);
    document.getElementById("resumo-faturas").textContent = formatarReais(resumo.total_faturas);
    document.getElementById("resumo-limite").textContent = formatarReais(resumo.limite_disponivel_total);
    document.getElementById("resumo-liquido").textContent = formatarReais(resumo.liquido);

    // --- Lista vazia ---
    if (contas.length === 0) {
        listaContas.innerHTML = '<p class="aviso">Nenhuma conta cadastrada ainda.</p>';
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
    if (c.tipo === "credito") {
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
            ${dias}`;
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
                <button class="link" onclick="editarConta(${c.id})">Editar</button>
                <button class="link perigo" onclick="excluirConta(${c.id})">Excluir</button>
            </footer>
        </article>`;
}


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

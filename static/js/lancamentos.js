/*
 * lancamentos.js
 * Controla a tela de Lançamentos (templates/lancamentos.html):
 *   - carrega categorias e contas para os campos de seleção
 *   - troca os campos do formulário conforme o tipo (despesa/receita/transferência)
 *   - salva, edita e exclui lançamentos (inclusive compras parceladas)
 *   - aplica os filtros e desenha a tabela e os totais
 *   - "Repetir" e a seção Recorrentes (Para lançar + Minhas recorrências)
 */

// --- Referências aos elementos da página ---
const form = document.getElementById("form-lancamento");
const formFiltros = document.getElementById("form-filtros");
const seletorTipo = document.getElementById("seletor-tipo");
const tituloForm = document.getElementById("titulo-form");
const btnCancelar = document.getElementById("btn-cancelar");
const msgForm = document.getElementById("msg-form");
const corpoTabela = document.getElementById("corpo-tabela");
const dicaParcelas = document.getElementById("dica-parcelas");
const dicaRepetir = document.getElementById("dica-repetir");
const dicaFatura = document.getElementById("dica-fatura");
const caixaParaLancar = document.getElementById("para-lancar");
const corpoRecorrencias = document.getElementById("corpo-recorrencias");

// --- Dados carregados da API (guardados para não buscar de novo) ---
let categorias = [];   // todas as categorias (despesa e receita)
let contas = [];       // contas ativas
let lancamentosCarregados = [];
let recorrenciasCarregadas = [];

// Texto que aparece na coluna "Valor" antes do número
const SINAL = { despesa: "−", receita: "+", transferencia: "⇄" };


/* ===================================================================
 * 1. CARREGAMENTO INICIAL: categorias e contas para os <select>
 * =================================================================== */
async function carregarOpcoes() {
    // As duas buscas rodam ao mesmo tempo (Promise.all)
    const [listaCategorias, dadosContas] = await Promise.all([
        chamarApi("/api/categorias?incluir_arquivadas=1"),   // arquivadas só entram no filtro
        chamarApi("/api/contas"),
    ]);
    categorias = listaCategorias;
    contas = dadosContas.contas;

    // --- Selects de conta do formulário ---
    const opcoesContas = contas.map(c => `<option value="${c.id}">${escaparHtml(c.nome)}</option>`).join("");
    form.elements["conta_id"].innerHTML = opcoesContas;
    form.elements["conta_destino_id"].innerHTML = opcoesContas;

    // --- Selects dos filtros (com opção "Todas" no começo) ---
    formFiltros.elements["conta_id"].innerHTML += opcoesContas;
    formFiltros.elements["categoria_id"].innerHTML += categorias
        .map(c => `<option value="${c.id}">${escaparHtml(c.nome)} (${c.tipo}${c.ativa ? "" : ", arquivada"})</option>`).join("");

    // Sem contas não dá para lançar nada: avisa o usuário
    if (contas.length === 0) {
        mostrarMensagem("Cadastre uma conta antes, na tela Contas.", true);
    }
}

/** Preenche o select de categoria só com as do tipo escolhido (despesa ou receita). */
function preencherCategorias(tipo) {
    form.elements["categoria_id"].innerHTML = categorias
        .filter(c => c.tipo === tipo && c.ativa)
        .map(c => `<option value="${c.id}">${escaparHtml(c.nome)}</option>`)
        .join("");
}


/* ===================================================================
 * 2. TIPO DO LANÇAMENTO: mostra/esconde campos
 * =================================================================== */
function escolherTipo(tipo) {
    form.elements["tipo"].value = tipo;

    // Destaca o botão do tipo escolhido
    seletorTipo.querySelectorAll("button").forEach(b => b.classList.toggle("ativo", b.dataset.tipo === tipo));

    const ehTransferencia = tipo === "transferencia";

    document.querySelector(".so-categoria").hidden = ehTransferencia;
    document.querySelector(".so-transferencia").hidden = !ehTransferencia;
    document.getElementById("rotulo-conta").textContent = ehTransferencia ? "Conta de origem" : "Conta";

    if (!ehTransferencia) preencherCategorias(tipo);
    atualizarCamposRepetir();
    atualizarDicaFatura();
    atualizarDicaParcelas();
}

/**
 * Mostra/esconde Parcelas e Repetir conforme o que está sendo feito:
 *   - editando um lançamento: nenhum dos dois
 *   - editando uma recorrência: só Repetir (a data vira "A partir de")
 *   - criando: os dois, mas um esconde o outro (recorrente não é parcelado)
 */
function atualizarCamposRepetir() {
    const editandoLanc = Boolean(form.elements["id"].value);
    const editandoRec = Boolean(form.elements["recorrencia_id"].value);
    const repetir = form.elements["repetir"].value;
    const parcelas = Number(form.elements["total_parcelas"].value) || 1;

    document.querySelector(".so-repetir").hidden = editandoLanc || (parcelas > 1 && !editandoRec);
    document.querySelector(".so-repetir-ate").hidden = editandoLanc || !repetir;
    document.querySelector(".so-parcelas").hidden =
        form.elements["tipo"].value !== "despesa" || editandoLanc || editandoRec || Boolean(repetir);
    document.getElementById("rotulo-data").textContent = editandoRec ? "A partir de" : "Data";
    dicaRepetir.textContent = repetir ? textoRepeticao(repetir, form.elements["data"].value) : "";
}

/** Ex.: textoRepeticao("mensal", "2026-12-10") -> "todo dia 10" (igual ao servidor). */
function textoRepeticao(frequencia, iso) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(iso || "")) return "";
    const data = new Date(iso + "T00:00");
    if (frequencia === "semanal") {
        const nomes = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
        const dia = data.getDay();
        return `${dia === 0 || dia === 6 ? "todo" : "toda"} ${nomes[dia]}`;
    }
    if (frequencia === "anual") return `todo ano em ${formatarData(iso).slice(0, 5)}`;
    return `todo dia ${data.getDate()}${data.getDate() > 28 ? " (ou o último dia do mês)" : ""}`;
}
/**
 * Cartão com dia de fechamento: diz em qual fatura a compra vai entrar.
 * Mesma regra do servidor (servicos/faturas.py): compra no dia do
 * fechamento já vai para a fatura seguinte.
 */
function atualizarDicaFatura() {
    const conta = contas.find(c => String(c.id) === form.elements["conta_id"].value);
    const iso = form.elements["data"].value;
    const tipo = form.elements["tipo"].value;
    if (!conta || conta.tipo !== "credito" || !conta.dia_fechamento || tipo === "transferencia"
        || !/^\d{4}-\d{2}-\d{2}$/.test(iso || "")) {
        dicaFatura.textContent = "";
        return;
    }
    const diaNoMes = (ano, mes, dia) => new Date(ano, mes, Math.min(dia, new Date(ano, mes + 1, 0).getDate()));
    const compra = new Date(iso + "T00:00");
    let fechamento = diaNoMes(compra.getFullYear(), compra.getMonth(), conta.dia_fechamento);
    if (compra >= fechamento) fechamento = diaNoMes(compra.getFullYear(), compra.getMonth() + 1, conta.dia_fechamento);
    let vencimento = null;
    if (conta.dia_vencimento) {
        const mesVenc = fechamento.getMonth() + (conta.dia_vencimento > fechamento.getDate() ? 0 : 1);
        vencimento = diaNoMes(fechamento.getFullYear(), mesVenc, conta.dia_vencimento);
    }
    const ref = vencimento || fechamento;
    const meses = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
    const nome = `${meses[ref.getMonth()]}/${String(ref.getFullYear()).slice(2)}`;
    const curta = d => formatarData(dataISO(d)).slice(0, 5);
    dicaFatura.textContent = `entra na fatura ${nome} (fecha ${curta(fechamento)}` +
        (vencimento ? `, vence ${curta(vencimento)})` : ")");
}
form.elements["conta_id"].addEventListener("change", atualizarDicaFatura);
form.elements["data"].addEventListener("input", atualizarDicaFatura);

form.elements["repetir"].addEventListener("change", atualizarCamposRepetir);
form.elements["data"].addEventListener("input", atualizarCamposRepetir);
form.elements["total_parcelas"].addEventListener("input", atualizarCamposRepetir);

seletorTipo.addEventListener("click", (evento) => {
    const botao = evento.target.closest("button[data-tipo]");
    if (botao) escolherTipo(botao.dataset.tipo);
});

/** Mostra "10x de R$ 30,00" embaixo do campo de parcelas. */
function atualizarDicaParcelas() {
    const parcelas = Number(form.elements["total_parcelas"].value) || 1;
    const valor = Number(form.elements["valor"].value) || 0;
    dicaParcelas.textContent = parcelas > 1 && valor > 0
        ? `${parcelas}x de ${formatarReais(valor / parcelas)} (valor é o total)`
        : "";
}
form.elements["total_parcelas"].addEventListener("input", atualizarDicaParcelas);
form.elements["valor"].addEventListener("input", atualizarDicaParcelas);


/* ===================================================================
 * 3. SALVAR: cria (POST) ou edita (PUT)
 * =================================================================== */
form.addEventListener("submit", async (evento) => {
    evento.preventDefault();

    const dados = Object.fromEntries(new FormData(form));
    const id = dados.id;
    const recorrenciaId = dados.recorrencia_id;
    delete dados.id;
    delete dados.recorrencia_id;

    try {
        let texto, avisos = [];
        if (recorrenciaId) {
            // Editando uma recorrência: os campos do formulário viram o "molde"
            const rec = await chamarApi(`/api/recorrencias/${recorrenciaId}`, "PUT", {
                ...dados, frequencia: dados.repetir, data_inicio: dados.data, data_fim: dados.repetir_ate,
            });
            texto = `Recorrência "${rec.descricao}" atualizada.`;
        } else if (id) {
            const resposta = await chamarApi(`/api/transacoes/${id}`, "PUT", dados);
            texto = "Lançamento atualizado.";
            avisos = resposta.avisos;
        } else {
            const resposta = await chamarApi("/api/transacoes", "POST", dados);
            texto = resposta.criados.length > 1 ? `${resposta.criados.length} parcelas criadas.` : "Lançamento salvo.";
            if (resposta.recorrencia) texto = `Lançamento salvo e repetido ${resposta.recorrencia.texto_frequencia}.`;
            avisos = resposta.avisos;
        }
        limparFormulario();
        carregarRecorrentes();
        // Se a despesa estourou o orçamento, mostra o aviso em vez da mensagem verde
        if (avisos.length) {
            mostrarAvisoOrcamento(texto, avisos);
        } else {
            mostrarMensagem(texto);
        }
        carregarLancamentos();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    }
});


/* ===================================================================
 * 4. EDITAR: copia o lançamento para o formulário
 * =================================================================== */
/**
 * Conta ou categoria arquivada não está nos selects: adiciona a opção
 * "(arquivada)" para não perder o valor ao editar.
 */
function garantirOpcoesArquivadas(item) {
    const pares = [["conta_id", "conta_nome"], ["conta_destino_id", "conta_destino_nome"], ["categoria_id", "categoria_nome"]];
    for (const [campo, nomeCampo] of pares) {
        const select = form.elements[campo];
        if (item[campo] && !select.querySelector(`option[value="${item[campo]}"]`)) {
            select.insertAdjacentHTML("beforeend",
                `<option value="${item[campo]}">${escaparHtml(item[nomeCampo])} (arquivada)</option>`);
        }
    }
}

function editarLancamento(id) {
    const lanc = lancamentosCarregados.find(l => l.id === id);
    if (!lanc) return;

    form.elements["recorrencia_id"].value = "";
    form.elements["id"].value = lanc.id;
    escolherTipo(lanc.tipo);   // precisa vir antes de preencher a categoria
    garantirOpcoesArquivadas(lanc);

    for (const campo of ["data", "descricao", "valor", "categoria_id", "conta_id", "conta_destino_id", "observacao"]) {
        form.elements[campo].value = lanc[campo] ?? "";
    }

    const parcela = lanc.total_parcelas ? ` (parcela ${lanc.parcela_atual}/${lanc.total_parcelas})` : "";
    tituloForm.textContent = `Editando: ${lanc.descricao}${parcela}`;
    atualizarDicaFatura();
    btnCancelar.hidden = false;
    form.scrollIntoView({ behavior: "smooth" });
}


/* ===================================================================
 * 5. EXCLUIR: se for parcela, pergunta se apaga as outras também
 * =================================================================== */
async function excluirLancamento(id) {
    const lanc = lancamentosCarregados.find(l => l.id === id);
    if (!lanc || !confirm(`Excluir "${lanc.descricao}"?`)) return;

    let url = `/api/transacoes/${id}`;
    if (lanc.total_parcelas > 1 &&
        confirm(`Esta compra tem ${lanc.total_parcelas} parcelas.\nOK = excluir TODAS · Cancelar = só esta`)) {
        url += "?todas_parcelas=1";
    }

    try {
        const resposta = await chamarApi(url, "DELETE");
        mostrarMensagem(resposta.mensagem);
        carregarLancamentos();
        carregarRecorrentes();   // se era de uma recorrência, ela volta para "Para lançar"
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    }
}


/* ===================================================================
 * 6. FILTROS (o "Período" vira datas com calcularPeriodo, do comum.js)
 * =================================================================== */

/** Lê o formulário de filtros e monta a URL da API com eles. */
function montarUrlFiltros() {
    const filtros = Object.fromEntries(new FormData(formFiltros));
    const periodo = filtros.periodo;
    delete filtros.periodo;

    // Mostra os campos De/Até só no "Personalizado"
    document.querySelectorAll(".so-personalizado").forEach(el => el.hidden = periodo !== "personalizado");

    if (periodo !== "personalizado") {
        const [inicio, fim] = calcularPeriodo(periodo);
        filtros.data_inicio = inicio ? dataISO(inicio) : "";
        filtros.data_fim = fim ? dataISO(fim) : "";
    }

    // Remove filtros vazios e monta "?chave=valor&..."
    const parametros = new URLSearchParams(Object.entries(filtros).filter(([, v]) => v));
    // O botão "Exportar CSV" baixa exatamente o mesmo filtro
    document.getElementById("exportar-csv").href = `/api/exportar/lancamentos.csv?${parametros}`;
    return `/api/transacoes?${parametros}`;
}

// Qualquer mudança nos filtros recarrega a lista
formFiltros.addEventListener("change", carregarLancamentos);
// Na busca por texto, espera 300ms depois que a pessoa para de digitar
let temporizadorBusca;
formFiltros.elements["busca"].addEventListener("input", () => {
    clearTimeout(temporizadorBusca);
    temporizadorBusca = setTimeout(carregarLancamentos, 300);
});
formFiltros.addEventListener("submit", e => e.preventDefault());


/* ===================================================================
 * 7. LISTA: busca na API e desenha tabela + totais
 * =================================================================== */
async function carregarLancamentos() {
    const { transacoes, totais } = await chamarApi(montarUrlFiltros());
    lancamentosCarregados = transacoes;

    // --- Cards de totais ---
    // (animarNumero, do comum.js: o número "conta" até o valor)
    animarNumero(document.getElementById("total-receitas"), totais.receitas);
    animarNumero(document.getElementById("total-despesas"), totais.despesas);
    const campoSaldo = document.getElementById("total-saldo");
    animarNumero(campoSaldo, totais.saldo);
    campoSaldo.className = totais.saldo < 0 ? "negativo" : "positivo";
    document.getElementById("total-qtd").textContent = totais.quantidade;

    // --- Tabela ---
    if (transacoes.length === 0) {
        corpoTabela.innerHTML = linhaVazia(6, "lancamentos", "Nenhum lançamento neste filtro.");
        return;
    }
    corpoTabela.innerHTML = transacoes.map(desenharLinha).join("");
}

/** Gera uma linha <tr> da tabela para um lançamento. */
function desenharLinha(l) {
    // Categoria com bolinha colorida; transferência mostra "Transferência"
    const categoria = l.tipo === "transferencia"
        ? '<span class="aviso">Transferência</span>'
        : `<span class="bolinha" style="background:${l.categoria_cor}"></span>${escaparHtml(l.categoria_nome)}`;

    // Conta: na transferência mostra "Origem → Destino"
    const conta = l.tipo === "transferencia"
        ? `${escaparHtml(l.conta_nome)} → ${escaparHtml(l.conta_destino_nome)}`
        : escaparHtml(l.conta_nome);

    const parcela = l.total_parcelas ? ` <span class="etiqueta">${l.parcela_atual}/${l.total_parcelas}</span>` : "";
    const obs = l.observacao ? `<br><small class="aviso">${escaparHtml(l.observacao)}</small>` : "";

    return `
        <tr>
            <td>${formatarData(l.data)}</td>
            <td>${escaparHtml(l.descricao)}${parcela}${obs}</td>
            <td>${categoria}</td>
            <td>${conta}</td>
            <td class="num valor-${l.tipo}">${SINAL[l.tipo]} ${formatarReais(l.valor)}</td>
            <td class="acoes-linha">
                <button class="link" onclick="editarLancamento(${l.id})">Editar</button>
                <button class="link perigo" onclick="excluirLancamento(${l.id})">Excluir</button>
            </td>
        </tr>`;
}


/* ===================================================================
 * 8. UTILITÁRIOS DO FORMULÁRIO
 * =================================================================== */
function limparFormulario() {
    // Mantém o tipo atual para facilitar vários lançamentos seguidos
    const tipoAtual = form.elements["tipo"].value;
    form.reset();
    form.elements["id"].value = "";
    form.elements["recorrencia_id"].value = "";
    form.elements["data"].value = hojeISO();
    tituloForm.textContent = "Novo lançamento";
    btnCancelar.hidden = true;
    escolherTipo(tipoAtual);
}
btnCancelar.addEventListener("click", limparFormulario);

function mostrarMensagem(texto, ehErro = false) {
    msgForm.textContent = texto;
    msgForm.classList.toggle("erro", ehErro);
    msgForm.classList.remove("alerta");
}

/**
 * Mostra o aviso de orçamento estourado depois de salvar uma despesa.
 * Ex.: "Lançamento salvo. ⚠ Alimentação negativada: passou do limite de hoje em R$ 5,00 · ..."
 */
function mostrarAvisoOrcamento(textoSalvo, avisos) {
    const NIVEL = { dia: "passou do orçado de hoje", semana: "passou do orçado da semana", mes: "estourou o mês" };
    const partes = avisos.map(a => `${NIVEL[a.nivel]} em ${formatarReais(a.excesso)}`).join(" · ");
    msgForm.innerHTML =
        `${escaparHtml(textoSalvo)} ⚠ <b>${escaparHtml(avisos[0].categoria)}</b> negativada: ${partes}. ` +
        `<a href="/orcamento">Remanejar no orçamento</a>`;
    msgForm.classList.remove("erro");
    msgForm.classList.add("alerta");
}


/* ===================================================================
 * 9. RECORRENTES: "Para lançar" e "Minhas recorrências"
 * =================================================================== */
async function carregarRecorrentes() {
    const [pendentes, lista] = await Promise.all([
        chamarApi("/api/recorrencias/pendentes"),
        chamarApi("/api/recorrencias"),
    ]);
    recorrenciasCarregadas = lista;

    desenharPendentes(caixaParaLancar, pendentes, aoLancarOuPular, {
        vazio: lista.length
            ? `Nada para lançar até os próximos ${pendentes.dias_a_frente} dias.`
            : 'Nenhuma recorrência ainda. Ao salvar um lançamento, escolha "Repetir: todo mês".',
    });

    document.getElementById("qtd-recorrencias").textContent = lista.length;
    corpoRecorrencias.innerHTML = lista.length
        ? lista.map(desenharRecorrencia).join("")
        : linhaVazia(6, "calendario", "Nenhuma recorrência cadastrada.");
}

/** Depois de Lançar/Pular na lista: mensagem + recarrega tudo. */
function aoLancarOuPular(acao, resposta) {
    if (acao === "lancar") {
        const texto = `"${resposta.criado.descricao}" lançado (${formatarReais(resposta.criado.valor)}).`;
        if (resposta.avisos.length) {
            mostrarAvisoOrcamento(texto, resposta.avisos);
            msgForm.scrollIntoView({ behavior: "smooth", block: "center" });
        } else {
            avisar(texto);
        }
    } else {
        avisar(resposta.mensagem);
    }
    carregarRecorrentes();
    carregarLancamentos();
}

function desenharRecorrencia(r) {
    const categoria = r.tipo === "transferencia"
        ? '<span class="aviso">Transferência</span>'
        : `<span class="bolinha" style="background:${r.categoria_cor}"></span>${escaparHtml(r.categoria_nome)}`;
    const conta = r.tipo === "transferencia"
        ? `${escaparHtml(r.conta_nome)} → ${escaparHtml(r.conta_destino_nome)}`
        : escaparHtml(r.conta_nome);
    const ate = r.data_fim ? `<br><small class="aviso">até ${formatarData(r.data_fim)}</small>` : "";
    let proxima = r.proxima ? formatarData(r.proxima) : "–";
    if (!r.ativa) proxima = '<span class="etiqueta">pausada</span>';
    else if (r.encerrada || !r.proxima) proxima = '<span class="etiqueta">encerrada</span>';

    return `
        <tr class="${r.ativa ? "" : "rec-pausada"}">
            <td>${escaparHtml(r.descricao)}<br><small>${categoria}</small></td>
            <td>${escaparHtml(r.texto_frequencia)}${ate}</td>
            <td>${conta}</td>
            <td class="num valor-${r.tipo}">${SINAL[r.tipo]} ${formatarReais(r.valor)}</td>
            <td>${proxima}</td>
            <td class="acoes-linha">
                <button class="link" onclick="editarRecorrencia(${r.id})">Editar</button>
                <button class="link" onclick="pausarRecorrencia(${r.id})">${r.ativa ? "Pausar" : "Retomar"}</button>
                <button class="link perigo" onclick="removerRecorrencia(${r.id})">Remover</button>
            </td>
        </tr>`;
}

/** Copia a recorrência para o formulário (modo "Editando recorrência"). */
function editarRecorrencia(id) {
    const rec = recorrenciasCarregadas.find(r => r.id === id);
    if (!rec) return;

    form.elements["id"].value = "";
    form.elements["recorrencia_id"].value = rec.id;
    escolherTipo(rec.tipo);
    garantirOpcoesArquivadas(rec);

    for (const campo of ["descricao", "valor", "categoria_id", "conta_id", "conta_destino_id", "observacao"]) {
        form.elements[campo].value = rec[campo] ?? "";
    }
    form.elements["data"].value = rec.data_inicio;
    form.elements["repetir"].value = rec.frequencia;
    form.elements["repetir_ate"].value = rec.data_fim || "";
    form.elements["total_parcelas"].value = 1;
    atualizarCamposRepetir();

    tituloForm.textContent = `Editando recorrência: ${rec.descricao}`;
    atualizarDicaFatura();
    mostrarMensagem("O que já foi lançado não muda. Mudar a data muda as próximas ocorrências.");
    btnCancelar.hidden = false;
    form.scrollIntoView({ behavior: "smooth" });
}

async function pausarRecorrencia(id) {
    const rec = recorrenciasCarregadas.find(r => r.id === id);
    if (!rec) return;
    try {
        await chamarApi(`/api/recorrencias/${id}/ativa`, "PUT", { ativa: !rec.ativa });
        avisar(rec.ativa ? `"${rec.descricao}" pausada: não aparece mais em Para lançar.` : `"${rec.descricao}" retomada.`);
        carregarRecorrentes();
    } catch (erro) {
        avisar(erro.message, "erro");
    }
}

async function removerRecorrencia(id) {
    const rec = recorrenciasCarregadas.find(r => r.id === id);
    if (!rec || !confirm(`Remover a recorrência "${rec.descricao}"?\nOs lançamentos já feitos continuam.`)) return;
    try {
        const resposta = await chamarApi(`/api/recorrencias/${id}`, "DELETE");
        avisar(resposta.mensagem);
        if (form.elements["recorrencia_id"].value === String(id)) limparFormulario();
        carregarRecorrentes();
    } catch (erro) {
        avisar(erro.message, "erro");
    }
}


/* ===================================================================
 * AO ABRIR A PÁGINA
 * =================================================================== */
(async function iniciar() {
    await carregarOpcoes();
    limparFormulario();      // data de hoje + tipo "despesa"

    // Vindo do calendário (/lancamentos?data=2026-12-05): já preenche a data
    const dataDaUrl = new URLSearchParams(location.search).get("data");
    if (dataDaUrl && /^\d{4}-\d{2}-\d{2}$/.test(dataDaUrl)) {
        form.elements["data"].value = dataDaUrl;
        atualizarDicaFatura();
        form.elements["descricao"].focus();
    }
    carregarLancamentos();
    carregarRecorrentes();
})();

// --- Virada do dia com a página aberta ---
observarViradaDoDia((novoDia, diaAnterior) => {
    // Se o campo Data ainda estava com "ontem" (e não está editando), passa para hoje
    if (!form.elements["id"].value && form.elements["data"].value === diaAnterior) {
        form.elements["data"].value = novoDia;
        atualizarDicaFatura();
    }
    carregarLancamentos();   // "Este mês", "Últimos 30 dias"... andam junto
    carregarRecorrentes();   // o que vence hoje muda
});

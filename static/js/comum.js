/*
 * comum.js
 * Funções usadas por todas as páginas. Carregado no base.html.
 */

/**
 * Formata um número como dinheiro brasileiro.
 * Ex.: formatarReais(1234.5) -> "R$ 1.234,50"
 */
function formatarReais(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

/**
 * Chama a API do servidor e devolve o JSON da resposta.
 * Se o servidor responder com erro, lança uma exceção com a mensagem dele.
 *
 * Ex.: const dados = await chamarApi("/api/contas");
 *      await chamarApi("/api/contas", "POST", { nome: "Nubank" });
 */
async function chamarApi(url, metodo = "GET", corpo = null) {
    // --- Monta o pedido ---
    // FormData (envio de arquivo) vai como está; o resto vai como JSON
    const opcoes = { method: metodo, headers: {} };
    if (corpo instanceof FormData) {
        opcoes.body = corpo;
    } else if (corpo !== null) {
        opcoes.headers["Content-Type"] = "application/json";
        opcoes.body = JSON.stringify(corpo);
    }

    // --- Envia. Se nem chegou ao servidor, explica o motivo provável ---
    let resposta;
    try {
        resposta = await fetch(url, opcoes);
    } catch {
        throw new Error("Sem conexão com o servidor. Confira se o app está rodando (python app.py).");
    }

    // --- Trata a resposta ---
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
        throw new Error(dados.erro || mensagemDoCodigo(resposta.status));
    }
    return dados;
}

/** Mensagem para quando o servidor respondeu erro sem explicar. */
function mensagemDoCodigo(codigo) {
    if (codigo === 404) return "Endereço não encontrado.";
    if (codigo === 413) return "Arquivo grande demais.";
    if (codigo >= 500) return "Erro inesperado no servidor. Veja o terminal onde o app está rodando.";
    return `Não foi possível completar (erro ${codigo}).`;
}

/**
 * Mostra um aviso rápido no canto da tela, que some sozinho.
 * tipo: "ok" (verde) ou "erro" (vermelho; fica mais tempo na tela).
 * Ex.: avisar("Backup feito."); avisar("Algo deu errado", "erro");
 */
function avisar(texto, tipo = "ok") {
    const caixa = document.getElementById("avisos-flutuantes");
    if (!caixa) return;
    const aviso = document.createElement("div");
    aviso.className = `aviso-flutuante aviso-${tipo}`;
    // Ícone + texto: o tipo não depende só da cor
    aviso.textContent = (tipo === "erro" ? "⚠ " : "✓ ") + texto;
    // Ao sair, toca a animação "saindo" e só então remove (sem animação: remove na hora)
    const fechar = () => {
        if (aviso.classList.contains("saindo")) return;
        if (MENOS_MOVIMENTO) return aviso.remove();
        aviso.classList.add("saindo");
        aviso.addEventListener("animationend", () => aviso.remove(), { once: true });
    };
    aviso.addEventListener("click", fechar);   // clicar fecha
    caixa.appendChild(aviso);
    setTimeout(fechar, tipo === "erro" ? 8000 : 4000);
}


/* ===================================================================
 * VISUAL: animações, estados vazios
 * =================================================================== */

/** true quando o sistema pede "reduzir animações": aí tudo aparece pronto. */
const MENOS_MOVIMENTO = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Mostra um número "contando" até o valor final (~0,6 s).
 * Começa do último valor mostrado nesse elemento, então trocar o filtro também anima.
 *   formatar: função que transforma o número em texto (padrão: R$).
 * Ex.: animarNumero(document.getElementById("kpi-receitas"), 1234.5);
 */
function animarNumero(el, valor, formatar = formatarReais) {
    const destino = Number(valor) || 0;
    const inicio = Number(el.dataset.valor ?? 0);
    el.dataset.valor = destino;
    cancelAnimationFrame(el._quadro);

    if (MENOS_MOVIMENTO || inicio === destino) {
        el.textContent = formatar(destino);
        return;
    }
    const duracao = 600;
    const t0 = performance.now();
    const passo = (agora) => {
        const t = Math.min((agora - t0) / duracao, 1);
        const suave = 1 - Math.pow(1 - t, 3);          // começa rápido e freia no fim
        el.textContent = formatar(t === 1 ? destino : inicio + (destino - inicio) * suave);
        if (t < 1) el._quadro = requestAnimationFrame(passo);
    };
    el._quadro = requestAnimationFrame(passo);
}

/**
 * HTML de um "estado vazio": ícone grande + texto + (opcional) link de ação.
 *   icone: nome do ícone do base.html, sem o "i-" (ex.: "vazio", "contas")
 *   link:  { href, texto }
 * Ex.: caixa.innerHTML = estadoVazio("vazio", "Nenhuma despesa no período.");
 */
function estadoVazio(icone, texto, link = null) {
    const acao = link ? `<a class="botao-link secundario" href="${link.href}">${escaparHtml(link.texto)}</a>` : "";
    return `<div class="vazio"><svg class="icone"><use href="#i-${icone}"/></svg>` +
           `<p>${escaparHtml(texto)}</p>${acao}</div>`;
}

/** O mesmo estado vazio, numa linha de tabela que ocupa todas as colunas. */
function linhaVazia(colunas, icone, texto, link = null) {
    return `<tr><td colspan="${colunas}" class="celula-vazia">${estadoVazio(icone, texto, link)}</td></tr>`;
}

/*
 * Rede de segurança: qualquer erro de API que uma tela esqueceu de tratar
 * (ex.: lista que não carregou) aparece como aviso, em vez de sumir em silêncio.
 */
window.addEventListener("unhandledrejection", evento => {
    avisar(evento.reason?.message || "Algo deu errado.", "erro");
});

/**
 * Converte um objeto Date em texto 'AAAA-MM-DD' usando o fuso LOCAL
 * (toISOString usaria UTC e poderia voltar um dia à noite).
 * Ex.: dataISO(new Date(2026, 11, 5)) -> "2026-12-05"
 */
function dataISO(data) {
    const mes = String(data.getMonth() + 1).padStart(2, "0");
    const dia = String(data.getDate()).padStart(2, "0");
    return `${data.getFullYear()}-${mes}-${dia}`;
}

/** Data de hoje em 'AAAA-MM-DD'. */
function hojeISO() {
    return dataISO(new Date());
}

/**
 * Avisa quando o DIA MUDA com a página aberta (ex.: passou da meia-noite,
 * ou o computador acordou no dia seguinte). Chama aoVirarODia(novoDia, diaAnterior).
 * Confere a cada minuto e também quando você volta para a aba.
 */
function observarViradaDoDia(aoVirarODia) {
    let diaConhecido = hojeISO();
    function conferir() {
        const agora = hojeISO();
        if (agora !== diaConhecido) {
            const anterior = diaConhecido;
            diaConhecido = agora;
            aoVirarODia(agora, anterior);
        }
    }
    setInterval(conferir, 60 * 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) conferir(); });
}

/**
 * Mostra uma data do banco no formato brasileiro.
 * Ex.: formatarData("2026-12-05") -> "05/12/2026"
 */
function formatarData(textoISO) {
    const [ano, mes, dia] = textoISO.split("-");
    return `${dia}/${mes}/${ano}`;
}

/**
 * Transforma um período pré-definido em [data_inicio, data_fim] (objetos Date).
 * Usado nos filtros do painel e dos lançamentos.
 * "tudo" e "personalizado" devolvem [null, null] (quem chamou decide).
 */
function calcularPeriodo(periodo) {
    const hoje = new Date();
    const ano = hoje.getFullYear();
    const mes = hoje.getMonth();   // 0 = janeiro
    const fimDoMes = new Date(ano, mes + 1, 0);   // dia 0 do mês seguinte = último dia deste

    switch (periodo) {
        case "mes_atual":   return [new Date(ano, mes, 1), fimDoMes];
        case "mes_passado": return [new Date(ano, mes - 1, 1), new Date(ano, mes, 0)];
        case "ultimos_30":  return [new Date(ano, mes, hoje.getDate() - 29), hoje];
        // "últimos N meses" = este mês + os N-1 anteriores, meses inteiros
        case "ultimos_3m":  return [new Date(ano, mes - 2, 1), fimDoMes];
        case "ultimos_6m":  return [new Date(ano, mes - 5, 1), fimDoMes];
        case "ultimos_12m": return [new Date(ano, mes - 11, 1), fimDoMes];
        case "ano_atual":   return [new Date(ano, 0, 1), new Date(ano, 11, 31)];
        default:            return [null, null];
    }
}

/**
 * Lê uma cor do tema atual (variável CSS), ex.: corDoTema("--serie-1") -> "#257de0".
 * Usado pelos gráficos, que não entendem variáveis CSS diretamente.
 */
function corDoTema(variavel) {
    return getComputedStyle(document.documentElement).getPropertyValue(variavel).trim();
}

/**
 * Ícone da aba (favicon) com o G da marca nas cores do tema atual
 * (--logo-fundo e --logo-g do estilo.css). O desenho do G vem do símbolo
 * #logo-g do base.html, então existe um lugar só para mudar a marca.
 */
function atualizarFavicon() {
    const link = document.getElementById("favicon");
    const desenho = document.querySelector("#logo-g path")?.getAttribute("d");
    if (!link || !desenho) return;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">` +
        `<rect width="100" height="100" rx="22" fill="${corDoTema("--logo-fundo")}"/>` +
        `<path transform="translate(29.1 19) scale(.62)" fill="${corDoTema("--logo-g")}" d="${desenho}"/></svg>`;
    link.href = "data:image/svg+xml," + encodeURIComponent(svg);
}
atualizarFavicon();

/* ===================================================================
 * TEMA: ao escolher no seletor do menu, troca as cores na hora,
 * salva no banco e avisa as telas (evento "tema-alterado") para
 * que os gráficos se redesenhem com as cores novas.
 * =================================================================== */
document.getElementById("seletor-tema")?.addEventListener("change", async (evento) => {
    const tema = evento.target.value;
    const raiz = document.documentElement;
    // Por 350ms as cores mudam com transição suave (a classe sai logo depois: sem custo no resto do tempo)
    raiz.classList.add("trocando-tema");
    clearTimeout(raiz._fimTroca);
    raiz._fimTroca = setTimeout(() => raiz.classList.remove("trocando-tema"), 350);
    raiz.dataset.tema = tema;                              // troca as cores imediatamente
    atualizarFavicon();
    document.dispatchEvent(new CustomEvent("tema-alterado", { detail: tema }));
    try {
        await chamarApi("/api/configuracoes/tema", "PUT", { valor: tema });   // salva
    } catch (erro) {
        avisar("Não foi possível salvar o tema: " + erro.message, "erro");
    }
});

/**
 * Protege texto antes de colocar dentro do HTML
 * (evita que um nome como "<b>" quebre a página).
 */
function escaparHtml(texto) {
    const div = document.createElement("div");
    div.textContent = texto ?? "";
    return div.innerHTML;
}


/* ===================================================================
 * LANÇAMENTOS RECORRENTES: lista "Para lançar"
 * Usada na tela Lançamentos e no Painel.
 * =================================================================== */

/** Diferença em dias entre duas datas 'AAAA-MM-DD' (b - a). */
function diasEntre(aISO, bISO) {
    const a = new Date(aISO + "T00:00"), b = new Date(bISO + "T00:00");
    return Math.round((b - a) / 86400000);
}

/** "hoje", "amanhã", "em 3 dias · 16/12" ou "⚠ venceu 10/12". */
function textoQuando(dataISOPrevista) {
    const faltam = diasEntre(hojeISO(), dataISOPrevista);
    const curta = formatarData(dataISOPrevista).slice(0, 5);
    if (faltam < 0) return `⚠ venceu ${curta}`;
    if (faltam === 0) return "hoje";
    if (faltam === 1) return `amanhã · ${curta}`;
    return `em ${faltam} dias · ${curta}`;
}

/**
 * Desenha a lista "Para lançar" dentro de 'caixa'.
 *   dados:      resposta de GET /api/recorrencias/pendentes
 *   aoConcluir: função(acao, resposta) chamada depois de Lançar ou Pular
 *   opcoes.vazio: texto quando não há nada (sem ele, a caixa some)
 *   opcoes.link:  mostra o link "ver em Lançamentos" no título
 */
function desenharPendentes(caixa, dados, aoConcluir, opcoes = {}) {
    const lista = dados.pendentes;
    if (lista.length === 0) {
        caixa.hidden = !opcoes.vazio;
        caixa.innerHTML = opcoes.vazio ? `<h4>Para lançar</h4><p class="aviso">${escaparHtml(opcoes.vazio)}</p>` : "";
        return;
    }
    caixa.hidden = false;

    const vencidas = dados.vencidas ? ` · <span class="pendente-vencidas">${dados.vencidas} até hoje</span>` : "";
    const link = opcoes.link ? '<a href="/lancamentos#secao-recorrentes">ver em Lançamentos</a>' : "";
    caixa.innerHTML = `
        <div class="cabecalho-box"><h4>Para lançar (${lista.length})${vencidas}</h4>${link}</div>
        <ul class="lista-pendentes">${lista.map(p => {
            const onde = p.tipo === "transferencia"
                ? `Transferência · ${escaparHtml(p.conta_nome)} → ${escaparHtml(p.conta_destino_nome)}`
                : `<span class="bolinha" style="background:${p.categoria_cor}"></span>${escaparHtml(p.categoria_nome)} · ${escaparHtml(p.conta_nome)}`;
            const classe = p.atrasada ? "atrasada" : (p.eh_hoje ? "hoje" : "");
            return `
            <li class="pendente ${classe}" data-rec="${p.recorrencia_id}" data-data="${p.data_prevista}"
                data-descricao="${escaparHtml(p.descricao)}">
                <span class="pendente-quando">${textoQuando(p.data_prevista)}</span>
                <span class="pendente-desc">
                    <b>${escaparHtml(p.descricao)}</b>
                    <small>${onde} · ${escaparHtml(p.texto_frequencia)}</small>
                </span>
                <input type="number" step="0.01" min="0.01" value="${Number(p.valor).toFixed(2)}"
                       aria-label="Valor de ${escaparHtml(p.descricao)} (pode ajustar)" title="Pode ajustar o valor só desta vez">
                <button type="button" data-acao="lancar">Lançar</button>
                <button type="button" class="secundario" data-acao="pular">Pular</button>
            </li>`;
        }).join("")}</ul>`;

    // Um único "ouvinte" para todos os botões (onclick substitui o anterior a cada desenho)
    caixa.onclick = async (evento) => {
        const botao = evento.target.closest("button[data-acao]");
        if (!botao) return;
        const item = botao.closest(".pendente");
        const { rec, data, descricao } = item.dataset;
        const acao = botao.dataset.acao;

        if (acao === "pular" &&
            !confirm(`Pular "${descricao}" de ${formatarData(data)}?\nNada será lançado nessa data.`)) return;

        item.querySelectorAll("button, input").forEach(el => el.disabled = true);
        try {
            const corpo = { data_prevista: data };
            if (acao === "lancar") corpo.valor = item.querySelector("input").value;
            const resposta = await chamarApi(`/api/recorrencias/${rec}/${acao}`, "POST", corpo);
            aoConcluir(acao, resposta);
        } catch (erro) {
            avisar(erro.message, "erro");
            item.querySelectorAll("button, input").forEach(el => el.disabled = false);
        }
    };
}

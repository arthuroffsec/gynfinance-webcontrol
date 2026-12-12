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
    aviso.addEventListener("click", () => aviso.remove());   // clicar fecha
    caixa.appendChild(aviso);
    setTimeout(() => aviso.remove(), tipo === "erro" ? 8000 : 4000);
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

/* ===================================================================
 * TEMA: ao escolher no seletor do menu, troca as cores na hora,
 * salva no banco e avisa as telas (evento "tema-alterado") para
 * que os gráficos se redesenhem com as cores novas.
 * =================================================================== */
document.getElementById("seletor-tema")?.addEventListener("change", async (evento) => {
    const tema = evento.target.value;
    document.documentElement.dataset.tema = tema;          // troca as cores imediatamente
    document.dispatchEvent(new CustomEvent("tema-alterado", { detail: tema }));
    try {
        await chamarApi("/api/configuracoes/tema", "PUT", { valor: tema });   // salva
    } catch (erro) {
        avisar("Não foi possível salvar o tema: " + erro.message, "erro");
    }
});

/*
 * Celular: o menu é uma faixa que rola para o lado.
 * Ao abrir a página, rola a faixa até o item da página atual ficar visível.
 */
(function mostrarItemAtivoDoMenu() {
    const menu = document.querySelector(".menu");
    const ativo = menu?.querySelector("a.ativo");
    if (menu && ativo && menu.scrollWidth > menu.clientWidth) {
        menu.scrollLeft = ativo.offsetLeft - (menu.clientWidth - ativo.offsetWidth) / 2;
    }
})();

/**
 * Protege texto antes de colocar dentro do HTML
 * (evita que um nome como "<b>" quebre a página).
 */
function escaparHtml(texto) {
    const div = document.createElement("div");
    div.textContent = texto ?? "";
    return div.innerHTML;
}

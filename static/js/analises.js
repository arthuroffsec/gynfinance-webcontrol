/*
 * analises.js
 * Controla a página Análises (templates/analises.html):
 *   1. Comparação mês a mês      -> /api/analises/comparar
 *   2. Filtro de período e links de exportar CSV
 *   3. Média por categoria        \
 *   4. Histórico categoria x mês   > /api/analises (uma chamada só)
 *   5. Top gastos                 /
 * Tudo desenhado em HTML (sem Chart.js): as cores vêm do tema pelo CSS,
 * então trocar o tema não exige redesenhar nada.
 */

const NOMES_MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "2026-12" -> "dez/26" */
function nomeMesCurto(aaaaMm) {
    const [ano, mes] = aaaaMm.split("-");
    return `${NOMES_MES[Number(mes) - 1]}/${ano.slice(2)}`;
}

/** Mês 'AAAA-MM' somando (ou tirando) meses. Ex.: somarMeses("2026-01", -1) -> "2025-12" */
function somarMeses(aaaaMm, quantos) {
    const [ano, mes] = aaaaMm.split("-").map(Number);
    return dataISO(new Date(ano, mes - 1 + quantos, 1)).slice(0, 7);
}

/** 12.345 -> "12,3%" (com sinal de + quando sobe) */
function formatarPercentual(valor) {
    const texto = Math.abs(valor).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
    return `${valor > 0 ? "+" : valor < 0 ? "−" : ""}${texto}%`;
}

/**
 * Texto da diferença entre dois valores, com seta + sinal + cor.
 * subirEhBom = true para receitas/saldo (subir é bom) e false para despesas (subir é ruim).
 * A seta e o texto dizem o mesmo que a cor (nunca só a cor).
 * Retorna {texto, classe}.
 */
function descreverDiferenca(comp, subirEhBom) {
    if (Math.abs(comp.diferenca) < 0.005) {
        return { texto: "= igual", classe: "aviso" };
    }
    const subiu = comp.diferenca > 0;
    const seta = subiu ? "▲" : "▼";
    const pct = comp.variacao === null ? "novo" : formatarPercentual(comp.variacao);
    const bom = subiu === subirEhBom;
    return {
        texto: `${seta} ${formatarReais(Math.abs(comp.diferenca))} (${pct})`,
        classe: bom ? "positivo" : "negativo",
    };
}


/* ===================================================================
 * 1. COMPARAÇÃO MÊS A MÊS
 * =================================================================== */
const formComparar = document.getElementById("form-comparar");
const caixaComparacao = document.getElementById("conteudo-comparacao");

// --- Valores iniciais: este mês x mês passado, até o dia de hoje ---
formComparar.elements["mes"].value = hojeISO().slice(0, 7);
formComparar.elements["com"].value = somarMeses(hojeISO().slice(0, 7), -1);
formComparar.elements["mesmo_dia"].checked = true;

/**
 * "Só até o mesmo dia" só faz sentido quando o mês escolhido é o atual
 * (ainda não acabou). Nos outros casos os meses são comparados inteiros.
 */
function ajustarMesmoDia() {
    const ehMesAtual = formComparar.elements["mes"].value === hojeISO().slice(0, 7);
    const caixa = formComparar.elements["mesmo_dia"];
    caixa.disabled = !ehMesAtual;
    document.getElementById("texto-mesmo-dia").textContent = ehMesAtual
        ? `só até o dia ${new Date().getDate()} nos dois meses`
        : "meses inteiros";
    return ehMesAtual && caixa.checked;
}

// Ao trocar o mês A, o B passa a ser o mês anterior a ele (dá para mudar depois)
formComparar.elements["mes"].addEventListener("change", () => {
    const mes = formComparar.elements["mes"].value;
    if (mes) formComparar.elements["com"].value = somarMeses(mes, -1);
});
formComparar.addEventListener("change", carregarComparacao);
formComparar.addEventListener("submit", e => e.preventDefault());

async function carregarComparacao() {
    const mes = formComparar.elements["mes"].value;
    const com = formComparar.elements["com"].value;
    const msg = document.getElementById("msg-comparar");
    if (!mes || !com) return;

    const parametros = new URLSearchParams({ mes, com });
    if (ajustarMesmoDia()) parametros.set("ate_dia", new Date().getDate());

    caixaComparacao.classList.add("carregando");
    try {
        const dados = await chamarApi(`/api/analises/comparar?${parametros}`);
        msg.textContent = "";
        desenharComparacao(dados);
    } catch (erro) {
        msg.textContent = erro.message;
    } finally {
        caixaComparacao.classList.remove("carregando");
    }
}

function desenharComparacao(dados) {
    const nomeA = nomeMesCurto(dados.mes_a);
    const nomeB = nomeMesCurto(dados.mes_b);
    // Ex.: "dez/26 (1 a 12)" quando comparando só até o mesmo dia
    const corte = dados.ate_dia ? ` (dias 1 a ${dados.ate_dia})` : "";
    document.getElementById("legenda-a").textContent = nomeA + corte;
    document.getElementById("legenda-b").textContent = nomeB + corte;

    // --- Cards: valor do mês A + diferença em relação ao B ---
    const cards = [
        ["despesas", false],   // despesa subir é ruim
        ["receitas", true],
        ["saldo", true],
    ];
    for (const [chave, subirEhBom] of cards) {
        const comp = dados.totais[chave];
        document.getElementById(`cmp-${chave}`).textContent = formatarReais(comp.a);
        const dif = descreverDiferenca(comp, subirEhBom);
        const campo = document.getElementById(`cmp-${chave}-dif`);
        campo.innerHTML = `<span class="${dif.classe}">${dif.texto}</span> <span class="aviso">vs ${formatarReais(comp.b)} em ${nomeB}</span>`;
    }

    // --- Barras por categoria (mesma escala para todas) ---
    const caixa = document.getElementById("barras-comparacao");
    if (dados.categorias.length === 0) {
        caixa.innerHTML = '<p class="aviso">Nenhuma despesa nos dois meses.</p>';
    } else {
        const maior = Math.max(...dados.categorias.map(c => Math.max(c.a, c.b))) || 1;
        caixa.innerHTML = dados.categorias.map(c => {
            const dif = descreverDiferenca(c, false);
            return `
            <div class="comparacao-linha" title="${escaparHtml(c.nome)}: ${formatarReais(c.a)} em ${nomeA}, ${formatarReais(c.b)} em ${nomeB}">
                <span class="ranking-nome">${escaparHtml(c.nome)}${c.fixa ? ' <small class="aviso">fixa</small>' : ""}</span>
                <span class="comparacao-barras">
                    <span class="barra-a" style="width:${(c.a / maior) * 100}%"></span>
                    <span class="barra-b" style="width:${(c.b / maior) * 100}%"></span>
                </span>
                <span class="comparacao-valores">${formatarReais(c.a)}<small>${formatarReais(c.b)}</small></span>
                <span class="comparacao-dif ${dif.classe}">${dif.texto}</span>
            </div>`;
        }).join("");
    }

    // --- Os mesmos números em tabela ---
    document.getElementById("tabela-comparacao").innerHTML = `
        <thead><tr><th>Categoria</th><th class="num">${nomeA}</th><th class="num">${nomeB}</th><th class="num">Diferença</th></tr></thead>
        <tbody>${dados.categorias.map(c => `
            <tr><td>${escaparHtml(c.nome)}</td>
                <td class="num">${formatarReais(c.a)}</td>
                <td class="num">${formatarReais(c.b)}</td>
                <td class="num">${descreverDiferenca(c, false).texto}</td></tr>`).join("")}
        </tbody>`;
}


/* ===================================================================
 * 2. PERÍODO + EXPORTAR
 * =================================================================== */
const formPeriodo = document.getElementById("form-periodo");
const conteudo = document.getElementById("conteudo-analises");

/** Lê o período escolhido. Retorna [inicio, fim] em 'AAAA-MM-DD' (ou null se incompleto). */
function lerPeriodo() {
    const periodo = formPeriodo.elements["periodo"].value;
    const personalizado = periodo === "personalizado";
    formPeriodo.querySelectorAll(".so-personalizado").forEach(el => el.hidden = !personalizado);

    if (personalizado) {
        const inicio = formPeriodo.elements["data_inicio"].value;
        const fim = formPeriodo.elements["data_fim"].value;
        return inicio && fim ? [inicio, fim] : null;
    }
    const [inicio, fim] = calcularPeriodo(periodo);
    // Guarda nos campos: ao escolher "Personalizado", já começa com o período atual
    formPeriodo.elements["data_inicio"].value = dataISO(inicio);
    formPeriodo.elements["data_fim"].value = dataISO(fim);
    return [dataISO(inicio), dataISO(fim)];
}

/** Aponta os botões de exportar para o período escolhido. */
function atualizarLinksExportar(inicio, fim) {
    const parametros = new URLSearchParams({ data_inicio: inicio, data_fim: fim });
    document.getElementById("exportar-lancamentos").href = `/api/exportar/lancamentos.csv?${parametros}`;
    document.getElementById("exportar-categorias").href = `/api/exportar/categorias.csv?${parametros}`;
}

formPeriodo.addEventListener("change", carregarAnalises);
formPeriodo.addEventListener("submit", e => e.preventDefault());
document.getElementById("campo-limite").addEventListener("change", carregarAnalises);

async function carregarAnalises() {
    const periodo = lerPeriodo();
    const msg = document.getElementById("msg");
    if (!periodo) return;   // personalizado ainda sem as duas datas
    const [inicio, fim] = periodo;

    document.getElementById("texto-periodo").textContent = `${formatarData(inicio)} a ${formatarData(fim)}`;
    atualizarLinksExportar(inicio, fim);

    const limite = document.getElementById("campo-limite").value;
    conteudo.classList.add("carregando");
    try {
        const dados = await chamarApi(`/api/analises?data_inicio=${inicio}&data_fim=${fim}&limite=${limite}`);
        msg.textContent = "";
        desenharMedias(dados.medias);
        desenharHistorico(dados.historico);
        desenharMaiores(dados.maiores);
        desenharPorDescricao(dados.por_descricao);
    } catch (erro) {
        msg.textContent = erro.message;
    } finally {
        conteudo.classList.remove("carregando");
    }
}


/* ===================================================================
 * 3. MÉDIA POR CATEGORIA
 * =================================================================== */
function desenharMedias(medias) {
    const meses = medias.meses.toLocaleString("pt-BR", { maximumFractionDigits: 1 });
    document.getElementById("sub-medias").textContent = medias.dias
        ? `${medias.dias} dia(s), equivalente a ${meses} mês(es), até ${formatarData(medias.fim)}. ` +
          `Categorias fixas dividem por meses inteiros (o aluguel é pago uma vez por mês). ` +
          `"Valor médio" = quanto custa cada lançamento, em média. Orçamento = o do mês atual.`
        : "O período escolhido ainda não começou.";

    const corpo = document.querySelector("#tabela-medias tbody");
    if (medias.categorias.length === 0) {
        corpo.innerHTML = '<tr><td colspan="8" class="aviso">Nenhuma despesa no período.</td></tr>';
        return;
    }

    corpo.innerHTML = medias.categorias.map(c => {
        // Situação: ícone + texto (a cor nunca aparece sozinha)
        let situacao = '<span class="aviso">sem orçamento</span>';
        if (c.situacao === "acima") {
            situacao = `<span class="estado estado-estourou">⚠ acima (${formatarReais(c.media_mes - c.orcamento)} a mais)</span>`;
        } else if (c.situacao === "dentro") {
            situacao = `<span class="estado estado-ok">✓ dentro (${formatarReais(c.orcamento - c.media_mes)} de folga)</span>`;
        }
        return `
        <tr>
            <td><span class="bolinha" style="background:${c.cor || "var(--referencia)"}"></span>${escaparHtml(c.nome)}${c.fixa ? ' <small class="aviso">fixa</small>' : ""}</td>
            <td class="num">${formatarReais(c.total)}</td>
            <td class="num"><strong>${formatarReais(c.media_mes)}</strong></td>
            <td class="num">${formatarReais(c.media_dia)}</td>
            <td class="num">${c.lancamentos}</td>
            <td class="num">${formatarReais(c.ticket_medio)}</td>
            <td class="num">${c.orcamento ? formatarReais(c.orcamento) : "–"}</td>
            <td>${situacao}</td>
        </tr>`;
    }).join("");
}


/* ===================================================================
 * 4. HISTÓRICO categoria x mês
 *    Intensidade da cor = valor ÷ maior valor DA LINHA (uma só cor, do
 *    fraco ao forte). Assim dá para ver o mês mais caro de cada categoria,
 *    mesmo as pequenas ao lado do aluguel.
 * =================================================================== */
function desenharHistorico(hist) {
    const tabela = document.getElementById("tabela-historico");
    if (hist.categorias.length === 0) {
        tabela.innerHTML = '<tbody><tr><td class="aviso">Nenhuma despesa no período.</td></tr></tbody>';
        return;
    }

    const qtdMeses = hist.meses.length;
    // Cabeçalho: um mês por coluna (* = mês atual, ainda em andamento)
    const cabecalho = hist.meses.map(m =>
        `<th class="num ${m.situacao === "futuro" ? "mes-futuro" : ""}" title="${m.situacao === "futuro" ? "Mês futuro: só parcelas já lançadas" : ""}">
            ${nomeMesCurto(m.mes)}${m.situacao === "atual" ? "*" : ""}</th>`).join("");

    /** Uma célula com fundo proporcional ao valor (0% a 45% da cor da série). */
    function celula(valor, maximo, nome, mes) {
        if (!valor) return '<td class="num aviso">–</td>';
        const forca = Math.round(8 + 37 * (valor / (maximo || 1)));
        return `<td class="num celula-calor" style="--forca:${forca}%" title="${escaparHtml(nome)} em ${nomeMesCurto(mes)}: ${formatarReais(valor)}">${formatarReais(valor)}</td>`;
    }

    const linhas = hist.categorias.map(c => `
        <tr>
            <td class="col-fixa"><span class="bolinha" style="background:${c.cor || "var(--referencia)"}"></span>${escaparHtml(c.nome)}</td>
            ${c.valores.map((v, i) => celula(v, c.maximo, c.nome, hist.meses[i].mes)).join("")}
            <td class="num"><strong>${formatarReais(c.total)}</strong></td>
            <td class="num">${formatarReais(c.total / qtdMeses)}</td>
        </tr>`).join("");

    const totalGeral = hist.totais.reduce((a, b) => a + b, 0);
    tabela.innerHTML = `
        <thead><tr><th class="col-fixa">Categoria</th>${cabecalho}<th class="num">Total</th><th class="num">Média/mês</th></tr></thead>
        <tbody>${linhas}</tbody>
        <tfoot><tr>
            <th class="col-fixa">Total</th>
            ${hist.totais.map(v => `<th class="num">${formatarReais(v)}</th>`).join("")}
            <th class="num">${formatarReais(totalGeral)}</th>
            <th class="num">${formatarReais(totalGeral / qtdMeses)}</th>
        </tr></tfoot>`;
}


/* ===================================================================
 * 5. TOP GASTOS
 * =================================================================== */
function desenharMaiores(maiores) {
    const corpo = document.querySelector("#tabela-maiores tbody");
    if (maiores.length === 0) {
        corpo.innerHTML = '<tr><td colspan="4" class="aviso">Nenhuma despesa no período.</td></tr>';
        return;
    }
    corpo.innerHTML = maiores.map(t => `
        <tr>
            <td>${formatarData(t.data)}</td>
            <td>${escaparHtml(t.descricao)}${t.total_parcelas ? ` <small class="aviso">(${t.parcela_atual}/${t.total_parcelas})</small>` : ""}</td>
            <td><span class="bolinha" style="background:${t.categoria_cor || "var(--referencia)"}"></span>${escaparHtml(t.categoria_nome || "–")}</td>
            <td class="num">${formatarReais(t.valor)}</td>
        </tr>`).join("");
}

function desenharPorDescricao(grupos) {
    const caixa = document.getElementById("barras-descricao");
    if (grupos.length === 0) {
        caixa.innerHTML = '<p class="aviso">Nenhuma despesa no período.</p>';
        return;
    }
    const maior = grupos[0].total;   // já vem do maior para o menor
    caixa.innerHTML = grupos.map(g => `
        <div class="ranking-linha ranking-descricao" title="${escaparHtml(g.descricao)}: ${g.vezes}x, ${formatarReais(g.total)} (média ${formatarReais(g.media)})">
            <span class="ranking-nome">${escaparHtml(g.descricao)}<small class="aviso">${g.vezes}x · ${escaparHtml(g.categoria)}</small></span>
            <span class="ranking-trilho"><span style="width:${(g.total / maior) * 100}%"></span></span>
            <span class="ranking-valor">${formatarReais(g.total)} <small>média ${formatarReais(g.media)}</small></span>
        </div>`).join("");
}


/* ===================================================================
 * INÍCIO
 * =================================================================== */
carregarComparacao();
carregarAnalises();

// Virou o dia com a página aberta: "até o dia X" e o período mudam -> recarrega
observarViradaDoDia(() => {
    carregarComparacao();
    carregarAnalises();
});

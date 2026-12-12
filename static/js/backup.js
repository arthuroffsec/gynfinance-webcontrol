/*
 * backup.js
 * Controla a tela de Backup (templates/backup.html):
 *   - lista os backups (/api/backup) e preenche os cards
 *   - faz backup agora / faz e baixa uma cópia
 *   - importa um arquivo .db
 *   - baixa, restaura e exclui cada backup da lista
 */

const msg = document.getElementById("msg");
let backupsCarregados = [];   // última lista recebida (para achar um backup pelo nome)


/** "2026-12-12T15:30:00" -> "12/12/2026 às 15:30" */
function formatarDataHora(textoIso) {
    const [dia, hora] = textoIso.split("T");
    return `${formatarData(dia)} às ${hora.slice(0, 5)}`;
}

/** 1536000 -> "1,5 MB" */
function formatarTamanho(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 0 })} KB`;
    return `${(bytes / 1024 / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
}

/** Mensagem embaixo do formulário (verde ou vermelha). */
function mostrarMensagem(texto, ehErro = false) {
    msg.textContent = texto;
    msg.classList.toggle("erro", ehErro);
}


/* ===================================================================
 * 1. LISTA + CARDS
 * =================================================================== */
async function carregarBackups() {
    const { pasta, backups } = await chamarApi("/api/backup");
    backupsCarregados = backups;

    // --- Cards ---
    document.getElementById("bk-pasta").textContent = pasta;
    document.getElementById("bk-quantidade").textContent = backups.length;
    const total = backups.reduce((soma, b) => soma + b.tamanho, 0);
    document.getElementById("bk-tamanho").textContent = backups.length ? `${formatarTamanho(total)} no total` : "";
    const ultimo = backups[0];   // a lista vem do mais novo para o mais antigo
    document.getElementById("bk-ultimo").textContent = ultimo ? formatarDataHora(ultimo.criado_em) : "nenhum";
    document.getElementById("bk-ultimo-tipo").textContent = ultimo ? ultimo.tipo_nome : "faça o primeiro abaixo";

    // --- Tabela ---
    const corpo = document.querySelector("#tabela-backups tbody");
    if (backups.length === 0) {
        corpo.innerHTML = '<tr><td colspan="5" class="aviso">Nenhum backup ainda.</td></tr>';
        return;
    }
    corpo.innerHTML = backups.map(b => `
        <tr>
            <td>${formatarDataHora(b.criado_em)}</td>
            <td><span class="etiqueta-tipo tipo-${b.tipo}">${b.tipo_nome}</span></td>
            <td class="num">${b.erro ? `<span class="negativo" title="${escaparHtml(b.erro)}">⚠ com problema</span>` : b.lancamentos}</td>
            <td class="num">${formatarTamanho(b.tamanho)}</td>
            <td class="acoes-linha">
                <a class="link-acao" href="/api/backup/${encodeURIComponent(b.nome)}/baixar" download>Baixar</a>
                ${b.erro ? "" : `<button type="button" class="link" data-restaurar="${escaparHtml(b.nome)}">Restaurar</button>`}
                <button type="button" class="link perigo" data-excluir="${escaparHtml(b.nome)}">Excluir</button>
            </td>
        </tr>`).join("");
}


/* ===================================================================
 * 2. AÇÕES
 * =================================================================== */

// --- Fazer backup agora ---
document.getElementById("btn-backup").addEventListener("click", async (evento) => {
    evento.target.disabled = true;   // evita clique duplo
    try {
        const resposta = await chamarApi("/api/backup", "POST");
        avisar(resposta.mensagem);
        mostrarMensagem("");
        await carregarBackups();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    } finally {
        evento.target.disabled = false;
    }
});

// --- Fazer e baixar: cria o backup e manda o navegador baixar o arquivo ---
document.getElementById("btn-baixar-agora").addEventListener("click", async (evento) => {
    evento.target.disabled = true;
    try {
        const { backup } = await chamarApi("/api/backup", "POST");
        location.href = `/api/backup/${encodeURIComponent(backup.nome)}/baixar`;
        avisar("Cópia feita. O arquivo está indo para a pasta de Downloads.");
        await carregarBackups();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    } finally {
        evento.target.disabled = false;
    }
});

// --- Copiar o caminho da pasta ---
document.getElementById("btn-copiar-pasta").addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText(document.getElementById("bk-pasta").textContent);
        avisar("Caminho copiado. Cole no Explorador de Arquivos para abrir a pasta.");
    } catch {
        avisar("Não foi possível copiar. Selecione o caminho com o mouse e copie.", "erro");
    }
});

// --- Importar arquivo .db ---
document.getElementById("form-importar").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const form = evento.target;
    const botao = form.querySelector("button");
    botao.disabled = true;
    try {
        const resposta = await chamarApi("/api/backup/importar", "POST", new FormData(form));
        mostrarMensagem(resposta.mensagem);
        form.reset();
        await carregarBackups();
    } catch (erro) {
        mostrarMensagem(erro.message, true);
    } finally {
        botao.disabled = false;
    }
});


/* ===================================================================
 * 3. RESTAURAR / EXCLUIR (botões dentro da tabela)
 * =================================================================== */
document.getElementById("tabela-backups").addEventListener("click", async (evento) => {
    const nomeRestaurar = evento.target.dataset.restaurar;
    const nomeExcluir = evento.target.dataset.excluir;
    const backup = backupsCarregados.find(b => b.nome === (nomeRestaurar || nomeExcluir));
    if (!backup) return;
    const quando = formatarDataHora(backup.criado_em);

    if (nomeRestaurar) {
        const ok = confirm(
            `Restaurar o backup de ${quando}?\n\n` +
            `TODOS os dados atuais serão trocados pelos desse backup (${backup.lancamentos} lançamentos).\n` +
            `Antes, o app guarda os dados de agora como "Antes de restaurar", para você poder voltar.`
        );
        if (!ok) return;
        try {
            const resposta = await chamarApi(`/api/backup/${encodeURIComponent(nomeRestaurar)}/restaurar`, "POST");
            mostrarMensagem(resposta.mensagem);
            avisar("Backup restaurado.");
            await carregarBackups();
        } catch (erro) {
            mostrarMensagem(erro.message, true);
        }
    }

    if (nomeExcluir) {
        if (!confirm(`Excluir o backup de ${quando}? Esse arquivo será apagado de vez.`)) return;
        try {
            const resposta = await chamarApi(`/api/backup/${encodeURIComponent(nomeExcluir)}`, "DELETE");
            avisar(resposta.mensagem);
            await carregarBackups();
        } catch (erro) {
            mostrarMensagem(erro.message, true);
        }
    }
});


/* ===================================================================
 * INÍCIO
 * =================================================================== */
carregarBackups();

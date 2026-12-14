/* SIMPA — Atlas, o agente do SIMPA (módulo "Atlas" do trilho).
   Conversas com respostas em streaming (Server-Sent Events via fetch), cartões de mapa do
   campus, gráficos no estilo do Dashboard e propostas de intervenção que só são gravadas quando
   a pessoa confirma. A pessoa pode parar uma resposta e editar uma pergunta já enviada. */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
    const M = window.SIMPA_MOV;
    const CFG = window.SIMPA_ATLAS_CFG || {};
    const MAPBOX = window.SIMPA_MAPBOX || {};
    if (!U || !document.getElementById("secao-atlas")) return;
    const { $, $$, esc, toast, api, csrf, animar, semMovimento, abrirMenu, fecharMenu } = U;
    const ICONES = CFG.icones || "";

    const SUGESTOES_EQUIPE = [
        "Como posso intervir no aluno Bruno Henrique Lima?",
        "Faça uma análise dos indicadores do curso de Engenharia de Software",
        "Onde fica o curso de Inteligência Artificial?",
    ];
    const SUGESTOES_CAMPUS = [
        "Onde fica o curso de Inteligência Artificial?",
        "Como posso chegar à FTT?",
        "Onde fica a Biblioteca?",
    ];

    const estado = {
        dados: null,        // resposta de /api/atlas/
        carregando: null,
        conversas: [],
        atual: null,        // id da conversa aberta
        trocando: false,    // true enquanto a conversa sai para a tela de Nova conversa
        mensagens: [],
        enviando: false,
        parando: false,     // a pessoa clicou em Parar e a resposta está terminando
        pedido: null,       // identificador da resposta em andamento (para o botão Parar)
        controle: null,     // AbortController do fetch em andamento
        msgAtual: null,
        endereco: "atlas",  // último endereço do módulo (para o trilho)
        semLogin: false,
    };

    const el = {
        raiz: $("#atlas"),
        rolagem: $("#atlasRolagem"),
        mensagens: $("#atlasMensagens"),
        saudacao: $("#atlasSaudacao"),
        boasVindas: $("#atlasBoasVindas"),
        form: $("#atlasForm"),
        texto: $("#atlasTexto"),
        enviar: $("#atlasEnviar"),
        chips: $("#atlasChips"),
        lista: $("#listaConversas"),
    };

    // ------------------------------------------------------------------
    // Texto das respostas (Markdown simples, sempre escapado)
    // ------------------------------------------------------------------
    function inline(t) {
        // Trechos de código primeiro, para que "_" dentro deles (OPENAI_API_KEY) não vire itálico
        const codigos = [];
        let html = esc(t).replace(/`([^`]+)`/g, (_, c) => `\u0000${codigos.push(c) - 1}\u0000`);
        html = html
            .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
            .replace(/(^|[\s(])_(\S(?:.*?\S)?)_(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
        return html.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codigos[i]}</code>`);
    }
    function blocosMarkdown(texto) {
        const blocos = [];
        let lista = null;
        const fecharLista = () => { if (lista) { blocos.push(`<${lista.tipo}>${lista.itens.map(i => `<li>${inline(i)}</li>`).join("")}</${lista.tipo}>`); lista = null; } };
        let paragrafo = [];
        const fecharParagrafo = () => { if (paragrafo.length) { blocos.push(`<p>${paragrafo.map(inline).join("<br>")}</p>`); paragrafo = []; } };
        String(texto || "").replace(/\r/g, "").split("\n").forEach(linha => {
            const item = linha.match(/^\s*[-*•]\s+(.*)$/);
            const num = linha.match(/^\s*\d+[.)]\s+(.*)$/);
            const titulo = linha.match(/^\s*#{1,4}\s+(.*)$/);
            if (item || num) {
                fecharParagrafo();
                const tipo = item ? "ul" : "ol";
                if (!lista || lista.tipo !== tipo) { fecharLista(); lista = { tipo, itens: [] }; }
                lista.itens.push((item || num)[1]);
            } else if (titulo) {
                fecharParagrafo(); fecharLista();
                blocos.push(`<p><strong>${inline(titulo[1])}</strong></p>`);
            } else if (!linha.trim()) {
                fecharParagrafo(); fecharLista();
            } else {
                fecharLista();
                paragrafo.push(linha);
            }
        });
        fecharParagrafo(); fecharLista();
        return blocos;
    }
    const markdown = texto => blocosMarkdown(texto).join("");
    // Renderiza a resposta bloco a bloco: os blocos que já existem só são trocados se mudaram,
    // e os blocos novos entram com suavidade (o texto que chega não pisca nem é redesenhado inteiro).
    function renderizarTexto(container, texto, animarNovos) {
        const blocos = blocosMarkdown(texto);
        blocos.forEach((html, i) => {
            const atual = container.children[i];
            if (atual && atual._html === html) return;
            const modelo = document.createElement("template");
            modelo.innerHTML = html;
            const novo = modelo.content.firstElementChild;
            novo._html = html;
            if (atual) { atual.replaceWith(novo); return; }
            container.appendChild(novo);
            if (animarNovos) M.entrar(novo, { y: 6, dur: M.DUR.medio });
        });
        while (container.children.length > blocos.length) container.lastElementChild.remove();
    }
    const textoPuro = t => String(t || "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/`([^`]+)`/g, "$1").replace(/(^|\s)_(\S(?:.*?\S)?)_(?=[\s).,!?:;]|$)/g, "$1$2").trim();

    // ------------------------------------------------------------------
    // Início e lista de conversas
    // ------------------------------------------------------------------
    function saudacao() {
        const h = new Date().getHours();
        return h >= 5 && h < 12 ? "Bom dia" : h < 18 && h >= 12 ? "Boa tarde" : "Boa noite";
    }

    function carregar() {
        if (!estado.carregando) {
            estado.carregando = api("/api/atlas/").then(dados => {
                estado.dados = dados;
                estado.conversas = dados.conversas;
                el.saudacao.textContent = `${saudacao()}, ${dados.nome}`;
                M.entrar(el.saudacao, { y: 6, dur: M.DUR.medio });
                renderizarChips();
                renderizarLista();
                $$("#menuAtlas [data-atalho]").forEach((b, i) => { b.hidden = i < 2 && !dados.pode_ver_alunos; });
            }).catch(erro => {
                estado.carregando = null;
                if (erro.status === 401) { semLogin(); return; }
                toast("Não foi possível abrir o Atlas. Tente de novo.", "erro");
                throw erro;
            });
        }
        return estado.carregando;
    }

    function semLogin() {
        estado.semLogin = true;
        el.saudacao.textContent = "Olá!";
        el.boasVindas.insertAdjacentHTML("beforeend", `
            <p class="atlas-login">Entre na sua conta para conversar com o Atlas.</p>
            <a class="botao botao-primario compacto" href="${esc(CFG.login || "/login/")}"><span>Entrar</span></a>`);
        el.texto.disabled = true;
        $("#atlasAtalhos").disabled = true;
        $("#atlasSugestoes").hidden = true;
        el.lista.innerHTML = `<p class="vazio">Sem conversas recentes.</p>`;
    }

    function renderizarChips() {
        const lista = (estado.dados && estado.dados.sugestoes && estado.dados.sugestoes.length) ? estado.dados.sugestoes
            : estado.dados && estado.dados.pode_ver_alunos ? SUGESTOES_EQUIPE : SUGESTOES_CAMPUS;
        el.chips.innerHTML = lista.map(s => `<button type="button" class="atlas-chip" data-sugestao="${esc(s)}">${esc(s)}</button>`).join("");
        U.cascata(el.chips.children, { atraso: 120 });
    }
    el.chips.addEventListener("click", e => {
        const chip = e.target.closest("[data-sugestao]");
        if (chip) perguntar(chip.dataset.sugestao);
    });

    function renderizarLista() {
        if (!estado.conversas.length) {
            el.lista.innerHTML = `<p class="vazio">Sem conversas recentes.</p>`;
            return;
        }
        el.lista.innerHTML = estado.conversas.map(c => `
            <div class="conversa-item" data-conversa="${c.id}">
                <a href="#atlas/${c.id}" class="${c.id === estado.atual ? "ativo" : ""}" ${c.id === estado.atual ? 'aria-current="page"' : ""} title="${esc(c.titulo)}"><span>${esc(c.titulo)}</span></a>
                <button type="button" class="conversa-excluir" data-excluir="${c.id}" aria-label="Excluir conversa “${esc(c.titulo)}”" title="Excluir conversa">
                    <img class="icone" src="${ICONES}fechar.svg" alt="">
                </button>
            </div>`).join("");
        U.cascataNovos(el.lista, "conversa");
    }
    el.lista.addEventListener("click", e => {
        const botao = e.target.closest("[data-excluir]");
        if (!botao) return;
        const id = Number(botao.dataset.excluir);
        const c = estado.conversas.find(x => x.id === id);
        const excluir = async () => {
            await api(`/api/atlas/conversas/${id}/`, { method: "DELETE", headers: { "X-CSRFToken": csrf() } });
            await M.sair(botao.closest(".conversa-item"), { x: -12, dur: M.DUR.rapido });
            estado.conversas = estado.conversas.filter(x => x.id !== id);
            if (estado.atual === id) { estado.atual = null; mostrarInicio(); location.hash = "atlas"; }
            renderizarLista();
            toast("Conversa excluída.", "sucesso");
        };
        if (U.confirmar) U.confirmar("Excluir conversa", `A conversa “${c ? c.titulo : ""}” será excluída. Essa ação não pode ser desfeita.`, excluir);
        else excluir().catch(() => toast("Não foi possível excluir a conversa.", "erro"));
    });
    $("#novaConversa").addEventListener("click", async e => {
        e.preventDefault();
        if (estado.enviando || estado.trocando) return;
        estado.trocando = true;
        try {
            estado.atual = null;
            // A conversa atual sai com suavidade antes de a tela de Nova conversa aparecer
            if (el.raiz.dataset.estado === "conversa") await sairDaConversa();
            mostrarInicio();
            entrarNoInicio();
            if (location.hash !== "#atlas") location.hash = "atlas";
            renderizarLista();
            el.texto.focus();
        } finally {
            estado.trocando = false;
        }
    });
    function sairDaConversa() {
        const mensagens = el.mensagens;
        if (!mensagens.children.length || M.semMovimento()) return Promise.resolve();
        return M.sair(mensagens, { y: 6, dur: M.DUR.rapido }).then(() => {
            // o "sair" mantém a animação até ser cancelada; a próxima conversa começa do zero
            mensagens.getAnimations().forEach(a => a.cancel());
        });
    }
    // Boas-vindas e sugestões entram em sequência, como na primeira abertura do Atlas
    function entrarNoInicio() {
        M.entrar(el.boasVindas, { y: 10, dur: M.DUR.lento });
        U.cascata(el.chips.children, { atraso: M.DUR.micro });
    }
    // "Atlas" no trilho volta para a última conversa aberta
    const itemTrilho = $('.trilho-item[data-modulo="atlas"]');
    if (itemTrilho) itemTrilho.addEventListener("click", e => {
        e.preventDefault();
        location.hash = estado.endereco;
    });

    function mostrarInicio() {
        destruirMapas();
        estado.mensagens = [];
        el.mensagens.innerHTML = "";
        el.raiz.dataset.estado = "inicio";
    }
    function mostrarConversa() { el.raiz.dataset.estado = "conversa"; }

    async function abrirConversa(id) {
        estado.atual = id;
        renderizarLista();
        mostrarConversa();
        el.mensagens.innerHTML = "";
        destruirMapas();
        try {
            const dados = await api(`/api/atlas/conversas/${id}/`);
            if (estado.atual !== id) return;
            estado.mensagens = dados.mensagens;
            el.mensagens.innerHTML = "";
            dados.mensagens.forEach(m => el.mensagens.appendChild(m.papel === "usuario" ? noUsuario(m.texto, m.id) : noAtlas(m)));
            M.entrar(el.mensagens, { y: 6, dur: M.DUR.lento });
            atualizarAcoes();
            requestAnimationFrame(() => { el.rolagem.scrollTop = el.rolagem.scrollHeight; });
        } catch (erro) {
            estado.atual = null;
            mostrarInicio();
            renderizarLista();
            toast(erro.status === 404 ? "Essa conversa não existe mais." : "Não foi possível abrir a conversa.", "erro");
            history.replaceState(null, "", "#atlas");
            estado.endereco = "atlas";
        }
    }

    // Chamado pelo painel ao entrar no módulo (#atlas ou #atlas/<id>)
    async function abrir(detalhes = []) {
        await carregar().catch(() => null);
        const id = Number(detalhes[0]) || null;
        estado.endereco = id ? `atlas/${id}` : "atlas";
        if (estado.semLogin) return;
        if (id && id !== estado.atual) abrirConversa(id);
        else if (!id && !estado.enviando && estado.atual) { estado.atual = null; mostrarInicio(); renderizarLista(); }
        if (!id || id === estado.atual) setTimeout(() => el.texto.focus({ preventScroll: true }), 50);
    }

    // ------------------------------------------------------------------
    // Mensagens
    // ------------------------------------------------------------------
    // Pergunta da pessoa: ao passar o mouse aparecem Copiar e Editar
    function noUsuario(texto, id = null) {
        const div = document.createElement("div");
        div.className = "msg-pergunta";
        if (id) div.dataset.id = id;
        div._texto = texto;
        div.innerHTML = `
            <div class="msg-usuario"></div>
            <div class="msg-pergunta-acoes">
                <button type="button" data-copiar-pergunta aria-label="Copiar pergunta" title="Copiar"><img src="${ICONES}copiar.svg" width="16" height="16" alt=""></button>
                <button type="button" data-editar aria-label="Editar pergunta" title="Editar"><img src="${ICONES}editar.svg" width="16" height="16" alt=""></button>
            </div>`;
        $(".msg-usuario", div).textContent = texto;
        return div;
    }
    function noAtlas(m) {
        const div = document.createElement("div");
        div.className = "msg-atlas";
        if (m.id) div.dataset.id = m.id;
        div.innerHTML = `
            <span class="atlas-pensou small" hidden></span>
            <div class="atlas-status" role="status" hidden>
                <span class="atlas-pontos" aria-hidden="true"><i></i><i></i><i></i></span>
                <span class="atlas-status-texto"></span>
            </div>
            <div class="msg-anexos" hidden></div>
            <div class="msg-texto"></div>
            <span class="atlas-interrompida small" hidden>Resposta interrompida</span>
            <div class="msg-acoes" hidden>
                <button type="button" data-copiar aria-label="Copiar resposta" title="Copiar"><img src="${ICONES}copiar.svg" width="16" height="16" alt=""></button>
                <button type="button" data-refazer aria-label="Gerar a resposta de novo" title="Refazer"><img src="${ICONES}refazer.svg" width="16" height="16" alt=""></button>
            </div>`;
        div._texto = m.texto || "";
        mostrarTempo(div, m.tempo_raciocinio);
        (m.anexos || []).forEach(a => adicionarAnexo(div, a));
        $(".msg-texto", div).innerHTML = markdown(div._texto);
        $(".atlas-interrompida", div).hidden = !m.interrompida;
        if (m.id) $(".msg-acoes", div).hidden = false;
        return div;
    }
    // ------------------------------------------------------------------
    // Raciocínio: o servidor não manda o texto, só frases de status sobre o que o modelo está
    // fazendo ("Analisando notas e frequência"). Depois fica só "Pensou por N s".
    // ------------------------------------------------------------------
    function mostrarTempo(msg, segundos) {
        const rotulo = $(".atlas-pensou", msg);
        if (segundos === null || segundos === undefined) { rotulo.hidden = true; return; }
        const s = Math.max(1, Math.round(segundos));
        rotulo.textContent = s < 60 ? `Pensou por ${s} s` : `Pensou por ${Math.floor(s / 60)} min ${s % 60} s`;
        rotulo.hidden = false;
    }

    function atualizarAcoes() {
        const todas = $$(".msg-atlas", el.mensagens);
        todas.forEach((d, i) => {
            const refazer = $("[data-refazer]", d);
            if (refazer) refazer.hidden = i !== todas.length - 1;
        });
    }
    // Status enquanto o Atlas trabalha: os três pontos pulam em sequência e um brilho percorre o texto.
    // Quando o texto muda ("Pensando" → "Fazendo análise do aluno"), o novo sobe suavemente.
    function status(div, texto) {
        const s = $(".atlas-status", div);
        const rotulo = $(".atlas-status-texto", s);
        if (texto === null) {
            if (s.hidden) return;
            const saida = animar(s, [{ opacity: 1 }, { opacity: 0 }], { duration: M.DUR.micro });
            if (saida && saida.finished) saida.finished.then(() => { s.hidden = true; }, () => { s.hidden = true; });
            else s.hidden = true;
            return;
        }
        if (!s.hidden && rotulo.textContent === texto) return;
        const aparecendo = s.hidden;
        rotulo.textContent = texto;
        s.hidden = false;
        if (aparecendo) animar(s, [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        else animar(rotulo, [{ opacity: 0, transform: "translateY(6px)", filter: "blur(2px)" }, { opacity: 1, transform: "none", filter: "none" }], { duration: M.DUR.medio });
    }

    // Ícone de copiar vira "check" por um instante
    function confirmarCopia(botao) {
        const img = $("img", botao);
        if (!img) return;
        clearTimeout(botao._copia);
        img.src = `${ICONES}check.svg`;
        M.entrar(img, { y: 0, escala: 0.6, dur: M.DUR.micro });
        botao._copia = setTimeout(() => {
            img.src = `${ICONES}copiar.svg`;
            M.entrar(img, { y: 0, escala: 0.6, dur: M.DUR.micro });
        }, 1600);
    }

    function pertoDoFim() {
        return el.rolagem.scrollHeight - el.rolagem.scrollTop - el.rolagem.clientHeight < 120;
    }
    function descer(forcar = false) {
        if (forcar || pertoDoFim()) el.rolagem.scrollTop = el.rolagem.scrollHeight;
    }

    el.mensagens.addEventListener("click", async e => {
        const pergunta = e.target.closest(".msg-pergunta");
        if (pergunta) {
            if (e.target.closest("[data-editar]")) abrirEdicao(pergunta);
            else if (e.target.closest("[data-copiar-pergunta]")) {
                try {
                    await navigator.clipboard.writeText(pergunta._texto);
                    toast("Pergunta copiada.", "sucesso");
                    confirmarCopia(e.target.closest("[data-copiar-pergunta]"));
                } catch (_) {
                    toast("Não foi possível copiar a pergunta.", "erro");
                }
            }
            return;
        }
        const msg = e.target.closest(".msg-atlas");
        if (!msg) return;
        if (e.target.closest("[data-copiar]")) {
            try {
                await navigator.clipboard.writeText(textoPuro(msg._texto));
                toast("Resposta copiada.", "sucesso");
                confirmarCopia(e.target.closest("[data-copiar]"));
            } catch (_) {
                toast("Não foi possível copiar a resposta.", "erro");
            }
        } else if (e.target.closest("[data-refazer]")) {
            if (!estado.enviando && estado.atual) enviar(null, { refazer: true, alvo: msg });
        }
    });

    // ------------------------------------------------------------------
    // Editar uma pergunta já enviada: ela e tudo o que veio depois são trocados pela nova versão
    // ------------------------------------------------------------------
    function fecharEdicao() {
        $$(".msg-pergunta.editando", el.mensagens).forEach(no => {
            no.classList.remove("editando");
            const form = $(".msg-edicao", no);
            if (form) form.remove();
        });
    }
    function abrirEdicao(no) {
        if (estado.enviando) { toast("Espere o Atlas terminar a resposta atual.", "info"); return; }
        if (!no.dataset.id || no.classList.contains("editando")) return;
        fecharEdicao();
        const perguntas = $$(".msg-pergunta", el.mensagens);
        const ultima = perguntas[perguntas.length - 1] === no;
        no.classList.add("editando");
        const form = document.createElement("form");
        form.className = "msg-edicao";
        form.noValidate = true;
        form.innerHTML = `
            <label class="sr-only" for="atlasEdicao">Editar pergunta</label>
            <textarea id="atlasEdicao" rows="1" maxlength="2000"></textarea>
            <div class="msg-edicao-rodape">
                <span class="small">${ultima ? "O Atlas responde de novo à pergunta editada." : "As mensagens depois desta pergunta serão substituídas."}</span>
                <button type="button" class="botao botao-secundario compacto" data-cancelar><span>Cancelar</span></button>
                <button type="submit" class="botao botao-primario compacto" data-salvar><span>Enviar</span></button>
            </div>`;
        no.appendChild(form);
        const campo = $("textarea", form);
        const salvar = $("[data-salvar]", form);
        const ajustar = () => {
            campo.style.height = "20px";
            campo.style.height = `${Math.min(campo.scrollHeight, 240)}px`;
            const novo = campo.value.trim();
            salvar.disabled = !novo || novo === no._texto;
        };
        campo.value = no._texto;
        ajustar();
        M.entrar(form, { y: 4, dur: M.DUR.rapido });
        campo.focus({ preventScroll: true });
        campo.setSelectionRange(campo.value.length, campo.value.length);
        campo.addEventListener("input", ajustar);
        campo.addEventListener("keydown", e => {
            if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fecharEdicao(); }
            else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
        });
        $("[data-cancelar]", form).addEventListener("click", fecharEdicao);
        form.addEventListener("submit", e => {
            e.preventDefault();
            const novo = campo.value.trim();
            if (!novo || novo === no._texto || estado.enviando) return;
            fecharEdicao();
            enviar(novo, { editar: no });
        });
    }

    // ------------------------------------------------------------------
    // Envio e streaming
    // ------------------------------------------------------------------
    const novoPedido = () => (window.crypto && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`);

    function postarPergunta(corpo, sinal) {
        return fetch("/api/atlas/mensagens/", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), Accept: "text/event-stream" },
            body: JSON.stringify(corpo),
            signal: sinal,
        });
    }
    // Pede ao servidor para encerrar a resposta: ela termina no próximo trecho e fica salva até ali
    function pedirParada(pedido) {
        if (!pedido) return Promise.resolve();
        return fetch("/api/atlas/parar/", {
            method: "POST",
            credentials: "same-origin",
            keepalive: true,
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify({ pedido }),
        }).catch(() => null);
    }
    async function motivoDoErro(resp) {
        let dados = {};
        try { dados = await resp.json(); } catch (_) { /* sem corpo */ }
        return dados.detail || (dados.texto && dados.texto[0]) || "Não foi possível enviar a mensagem.";
    }
    // Lê os eventos (Server-Sent Events) da resposta, na ordem em que chegam
    async function lerEventos(resp, aoEvento) {
        const leitor = resp.body.getReader();
        const decodificador = new TextDecoder();
        let buffer = "";
        for (;;) {
            const { value, done } = await leitor.read();
            if (done) break;
            buffer += decodificador.decode(value, { stream: true });
            let corte;
            while ((corte = buffer.indexOf("\n\n")) >= 0) {
                const bloco = buffer.slice(0, corte);
                buffer = buffer.slice(corte + 2);
                const evento = (bloco.match(/^event: (.*)$/m) || [])[1];
                const linha = (bloco.match(/^data: (.*)$/m) || [])[1];
                if (evento && linha) aoEvento(evento, JSON.parse(linha));
            }
        }
    }

    // Botão Parar (o mesmo do envio) ou Esc no campo
    function parar() {
        if (!estado.enviando || estado.parando) return;
        estado.parando = true;
        atualizarBotao();
        const msg = estado.msgAtual;
        if (msg) {
            msg._interrompida = true;
            if (!msg._texto) status(msg, "Parando");
        }
        pedirParada(estado.pedido);
        // Se o servidor demorar (ex.: o modelo ainda está carregando), solta a conexão por aqui
        const controle = estado.controle;
        clearTimeout(estado.esperaParada);
        estado.esperaParada = setTimeout(() => controle && controle.abort(), 4000);
    }

    function perguntar(texto, nova = false) {
        texto = String(texto || "").trim();
        if (!texto) return;
        const tentar = () => {
            if (estado.semLogin) { toast("Entre na sua conta para conversar com o Atlas.", "info"); return; }
            if (estado.enviando) { toast("Espere o Atlas terminar a resposta atual.", "info"); return; }
            if (nova && estado.atual) { estado.atual = null; mostrarInicio(); renderizarLista(); }
            enviar(texto);
        };
        if (estado.dados || estado.semLogin) tentar();
        else carregar().then(tentar, () => null);
    }

    async function enviar(texto, { refazer = false, alvo = null, editar = null } = {}) {
        estado.enviando = true;
        estado.parando = false;
        estado.pedido = novoPedido();
        estado.controle = "AbortController" in window ? new AbortController() : null;
        fecharEdicao();
        mostrarConversa();
        let msg, pergunta = null, corpo;
        if (refazer) {
            msg = alvo;
            destruirMapas(msg);
            msg._texto = "";
            msg._interrompida = false;
            mostrarTempo(msg, null);
            $(".msg-texto", msg).innerHTML = "";
            $(".msg-anexos", msg).innerHTML = "";
            $(".msg-anexos", msg).hidden = true;
            $(".msg-acoes", msg).hidden = true;
            $(".atlas-interrompida", msg).hidden = true;
            corpo = { conversa: estado.atual, refazer: true };
        } else if (editar) {
            // Tudo o que veio depois da pergunta editada sai da tela (o servidor apaga também)
            pergunta = editar;
            const id = Number(pergunta.dataset.id);
            let proximo = pergunta.nextElementSibling;
            while (proximo) {
                const seguinte = proximo.nextElementSibling;
                destruirMapas(proximo);
                proximo.remove();
                proximo = seguinte;
            }
            delete pergunta.dataset.id;
            pergunta._texto = texto;
            $(".msg-usuario", pergunta).textContent = texto;
            M.entrar($(".msg-usuario", pergunta), { y: 0, escala: 0.98, dur: M.DUR.rapido });
            msg = noAtlas({});
            el.mensagens.appendChild(msg);
            M.entrar(msg, { y: 10, atraso: M.DUR.micro });
            corpo = { conversa: estado.atual, editar: id, texto };
        } else {
            pergunta = noUsuario(texto);
            el.mensagens.appendChild(pergunta);
            M.entrar(pergunta, { y: 10 });
            msg = noAtlas({});
            el.mensagens.appendChild(msg);
            M.entrar(msg, { y: 10, atraso: M.DUR.micro });
            el.texto.value = "";
            ajustarAltura();
            corpo = { conversa: estado.atual, texto };
        }
        corpo.pedido = estado.pedido;
        msg._pergunta = pergunta;
        estado.msgAtual = msg;
        atualizarBotao();
        status(msg, refazer ? "Gerando de novo" : "Pensando");
        descer(true);

        const textoEl = $(".msg-texto", msg);
        let pendente = false;
        const desenhar = () => {
            if (pendente) return;
            pendente = true;
            requestAnimationFrame(() => {
                pendente = false;
                const fim = pertoDoFim();
                renderizarTexto(textoEl, msg._texto, true);
                if (fim) descer(true);
            });
        };

        try {
            const resp = await postarPergunta(corpo, estado.controle && estado.controle.signal);
            if (!resp.ok) {
                const motivo = await motivoDoErro(resp);
                status(msg, null);
                if (editar && resp.status !== 429) {
                    // A conversa mudou em outro lugar: volta ao que está salvo
                    toast(motivo, "erro");
                    if (estado.atual) abrirConversa(estado.atual);
                    return;
                }
                msg._texto = `_${motivo}_`;
                renderizarTexto(textoEl, msg._texto, true);
                if (resp.status === 401) semLogin();
                return;
            }
            textoEl.classList.add("digitando");
            await lerEventos(resp, (tipo, dados) => tratarEvento(tipo, dados, msg, desenhar));
        } catch (erro) {
            status(msg, null);
            if (erro && erro.name === "AbortError") {
                msg._interrompida = true;  // Parar sem resposta do servidor: fica o que já chegou
            } else {
                console.error(erro);
                msg._texto += (msg._texto ? "\n\n" : "") + "_A conexão com o Atlas caiu. Tente de novo._";
                renderizarTexto(textoEl, msg._texto, true);
            }
        } finally {
            clearTimeout(estado.esperaParada);
            textoEl.classList.remove("digitando");
            status(msg, null);
            if (msg._texto) renderizarTexto(textoEl, msg._texto, false);
            const interrompida = $(".atlas-interrompida", msg);
            if (msg._interrompida && interrompida.hidden) {
                interrompida.hidden = false;
                animar(interrompida, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.medio });
            }
            $(".msg-acoes", msg).hidden = !(msg.dataset.id || msg._interrompida);
            estado.enviando = false;
            estado.parando = false;
            estado.pedido = null;
            estado.controle = null;
            estado.msgAtual = null;
            atualizarBotao();
            atualizarAcoes();
            descer();
        }
    }

    function tratarEvento(tipo, dados, msg, desenhar) {
        if (tipo === "conversa") {
            if (!estado.conversas.some(c => c.id === dados.id)) estado.conversas.unshift(dados);
            if (estado.atual !== dados.id) {
                estado.atual = dados.id;
                estado.endereco = `atlas/${dados.id}`;
                if (location.hash.startsWith("#atlas")) history.replaceState(null, "", `#atlas/${dados.id}`);
            }
            renderizarLista();
        } else if (tipo === "pergunta") {
            if (msg._pergunta) msg._pergunta.dataset.id = dados.id;
        } else if (tipo === "status") {
            if (!msg._texto && !estado.parando) status(msg, dados.texto);
        } else if (tipo === "anexo") {
            adicionarAnexo(msg, dados, true);
            descer();
        } else if (tipo === "texto") {
            status(msg, null);
            msg._texto += dados.texto;
            desenhar();
        } else if (tipo === "fim") {
            msg.dataset.id = dados.mensagem.id;
            msg._texto = dados.mensagem.texto;
            msg._interrompida = !!dados.mensagem.interrompida;
            if (dados.mensagem.tempo_raciocinio) {
                mostrarTempo(msg, dados.mensagem.tempo_raciocinio);
                animar($(".atlas-pensou", msg), [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.medio });
            }
            conversaAtualizada(dados.conversa);
        }
    }
    function conversaAtualizada(conversa) {
        estado.conversas = [conversa, ...estado.conversas.filter(c => c.id !== conversa.id)];
        renderizarLista();
        if (estado.dados) estado.dados.usadas_hoje += 1;
    }

    // ------------------------------------------------------------------
    // Pergunta feita de fora do módulo (ex.: "Pergunte ao Atlas" na análise de risco). A resposta
    // vira uma conversa nova na lista; quem chamou recebe o status e o texto aos poucos.
    // ------------------------------------------------------------------
    function consultar(texto, cb = {}) {
        const pedido = novoPedido();
        const controle = "AbortController" in window ? new AbortController() : null;
        let conversaId = null, terminou = false, espera = null;
        const chamar = (nome, ...args) => { if (typeof cb[nome] === "function") cb[nome](...args); };
        const pronto = (async () => {
            if (!estado.dados && !estado.semLogin) await carregar().catch(() => null);
            if (estado.semLogin) {
                chamar("aoErro", "Entre na sua conta para conversar com o Atlas.", 401);
                return;
            }
            try {
                const resp = await postarPergunta({ texto, conversa: null, pedido }, controle && controle.signal);
                if (!resp.ok) {
                    if (resp.status === 401) semLogin();
                    chamar("aoErro", await motivoDoErro(resp), resp.status);
                    return;
                }
                await lerEventos(resp, (tipo, dados) => {
                    if (tipo === "conversa") {
                        conversaId = dados.id;
                        if (!estado.conversas.some(c => c.id === dados.id)) estado.conversas.unshift(dados);
                        renderizarLista();
                    } else if (tipo === "status") chamar("aoStatus", dados.texto);
                    else if (tipo === "texto") chamar("aoTexto", dados.texto);
                    else if (tipo === "fim") {
                        conversaAtualizada(dados.conversa);
                        chamar("aoFim", dados.mensagem, dados.conversa);
                    }
                });
            } catch (erro) {
                if (!(erro && erro.name === "AbortError")) chamar("aoErro", "A conexão com o Atlas caiu. Tente de novo.", 0);
                else chamar("aoFim", { interrompida: true }, conversaId ? { id: conversaId } : null);
            } finally {
                terminou = true;
                clearTimeout(espera);
            }
        })();
        return {
            pronto,
            conversa: () => conversaId,
            parar() {
                if (terminou) return;
                pedirParada(pedido);
                clearTimeout(espera);
                espera = setTimeout(() => controle && controle.abort(), 4000);
            },
        };
    }

    // ------------------------------------------------------------------
    // Cartões (anexos)
    // ------------------------------------------------------------------
    function adicionarAnexo(msg, anexo, animado = false) {
        const caixa = $(".msg-anexos", msg);
        let no = null;
        if (anexo.tipo === "mapa") no = cartaoMapa(anexo);
        else if (anexo.tipo === "intervencao") no = cartaoIntervencao(anexo);
        else if (anexo.tipo === "grafico") no = cartaoGrafico(anexo, animado);
        if (!no) return;
        caixa.hidden = false;
        caixa.appendChild(no);
        if (animado) M.entrar(no, { y: 8, dur: M.DUR.medio });
    }

    function cartaoIntervencao(a) {
        const div = document.createElement("div");
        div.className = "atlas-acao";
        const prazo = a.prazo ? new Date(`${a.prazo}T12:00:00`).toLocaleDateString("pt-BR") : "Sem prazo";
        div.innerHTML = `
            <h3>Registrar intervenção</h3>
            <dl>
                <dt>Aluno</dt><dd>${esc(a.aluno.nome)}</dd>
                <dt>Tipo</dt><dd>${esc(a.tipo_intervencao)}</dd>
                <dt>Responsável</dt><dd>${esc(a.responsavel || "A definir")}</dd>
                <dt>Prazo</dt><dd>${esc(prazo)}</dd>
            </dl>
            <div class="acoes">
                <button type="button" class="botao botao-secundario compacto" data-descartar><span>Descartar</span></button>
                <button type="button" class="botao botao-primario compacto" data-confirmar><span>Confirmar</span></button>
            </div>`;
        div.addEventListener("click", async e => {
            if (e.target.closest("[data-descartar]")) {
                $(".acoes", div).innerHTML = `<span class="small">Proposta descartada.</span>`;
                return;
            }
            const botao = e.target.closest("[data-confirmar]");
            if (!botao) return;
            botao.disabled = true;
            try {
                const corpo = { alunos: [a.aluno.id], tipo: a.tipo_intervencao };
                if (a.responsavel) corpo.responsavel = a.responsavel;
                if (a.prazo) corpo.prazo = a.prazo;
                await api("/api/painel/intervencoes/", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
                    body: JSON.stringify(corpo),
                });
                div.classList.add("feito");
                $(".acoes", div).innerHTML = `<span class="feito-texto"><img class="icone" src="${ICONES}check.svg" alt=""><span>Intervenção registrada</span></span>`;
                toast(`Intervenção registrada para ${a.aluno.nome}.`, "sucesso");
                document.dispatchEvent(new CustomEvent("simpa:intervencoes"));
            } catch (erro) {
                botao.disabled = false;
                const d = erro.dados || {};
                toast(d.detail || Object.values(d).flat()[0] || "Não foi possível registrar a intervenção.", "erro");
            }
        });
        return div;
    }

    // ------------------------------------------------------------------
    // Gráficos (mesmas peças e cores do Dashboard: window.SIMPA_GRAFICO)
    // ------------------------------------------------------------------
    const G = window.SIMPA_GRAFICO;
    const ROTULO_METRICA = { media: "Média", frequencia: "Frequência", risco: "Risco médio" };
    // Cores por curso na mesma ordem do Dashboard: 3 primeiros (Z→A) com cor; os demais em "Outros cursos"
    function paletaCursos(cursos) {
        const ordem = [...(cursos || [])].sort((a, b) => b.localeCompare(a, "pt-BR"));
        const i = c => ordem.indexOf(c);
        return {
            serie: c => (i(c) >= 0 && i(c) < G.PALETA_CURSOS.length ? c : "Outros cursos"),
            cor: c => (i(c) >= 0 && i(c) < G.PALETA_CURSOS.length ? G.PALETA_CURSOS[i(c)] : G.COR.cinzaClaro),
            ordem: c => (i(c) >= 0 && i(c) < G.PALETA_CURSOS.length ? i(c) : 99),
        };
    }
    const legendaHtml = itens => itens.map(s => `<span class="legenda-item"><span class="bolinha" style="background:${s.cor}"></span><span class="small">${esc(s.nome)}</span></span>`).join("");
    const fmtNum = (v, casas = 1) => v === null || v === undefined ? "—" : Number(v).toFixed(casas).replace(".", ",");

    function cartaoGrafico(a, animado = false) {
        const div = document.createElement("div");
        div.className = `atlas-grafico grafico-${a.grafico}`;
        div._anexo = a;
        div._animar = animado;
        div.innerHTML = `
            <div class="atlas-grafico-topo">
                <div class="atlas-grafico-titulos"><h3>${esc(a.titulo)}</h3><span class="small">${esc(a.subtitulo || "")}</span></div>
                <button type="button" class="botao compacto raio-10" data-ver-dashboard><span>Ver no Dashboard</span></button>
            </div>
            <div class="atlas-grafico-corpo">
                <div class="grafico" role="img" aria-label="${esc(a.titulo)}"></div>
                <div class="atlas-grafico-legenda"></div>
            </div>
            <details class="atlas-grafico-dados"><summary class="small">Ver os dados</summary><div class="atlas-grafico-tabela"></div></details>`;
        if (!G) {
            $(".grafico", div).innerHTML = `<div class="vazio">Gráfico indisponível nesta tela.</div>`;
            return div;
        }
        $(".atlas-grafico-tabela", div).innerHTML = tabelaDoGrafico(a);
        div.addEventListener("click", e => {
            if (!e.target.closest("[data-ver-dashboard]")) return;
            if (window.SIMPA_PAINEL) window.SIMPA_PAINEL.focarGrafico(a);
            else location.hash = "dashboard";
        });
        // Desenha quando o cartão ganha largura (inclusive no histórico) e redesenha ao redimensionar
        if ("ResizeObserver" in window) {
            let largura = 0;
            new ResizeObserver(([en]) => {
                const w = Math.round(en.contentRect.width);
                if (!w || w === largura) return;
                largura = w;
                desenharGrafico(div);
            }).observe($(".grafico", div));
        } else requestAnimationFrame(() => desenharGrafico(div));
        return div;
    }

    function tabelaDoGrafico(a) {
        const tabela = (cab, linhas) => `<table><thead><tr>${cab.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
            linhas.map(l => `<tr>${l.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
        if (a.grafico === "distribuicao") {
            return tabela(["Curso", "Alunos", ROTULO_METRICA[a.metrica] === "Risco médio" ? "Risco médio" : `${ROTULO_METRICA[a.metrica]} (média)`],
                Object.entries(a.series).map(([c, v]) => [c, v.length, fmtNum(v.reduce((x, y) => x + y, 0) / v.length)]));
        }
        if (a.grafico === "dispersao") {
            return tabela(["Aluno", "Curso", "Média", "Frequência", "Status"],
                a.pontos.map(p => [p.nome, p.curso, fmtNum(p.media), `${fmtNum(p.frequencia)}%`, p.status]));
        }
        if (a.grafico === "proporcao") {
            const total = a.fatias.reduce((x, f) => x + f.valor, 0) || 1;
            return tabela([a.agrupar === "curso" ? "Curso" : "Status", "Alunos", "%"],
                a.fatias.map(f => [f.nome, f.valor, `${fmtNum(f.valor / total * 100)}%`]));
        }
        return tabela(["Curso", "Alunos", "Média", "Frequência", "Risco médio", "Críticos"],
            a.por_curso.map(c => [c.curso, c.alunos, fmtNum(c.media), `${fmtNum(c.frequencia)}%`, `${fmtNum(c.risco, 0)}%`, c.criticos]));
    }

    function desenharGrafico(div) {
        const a = div._anexo, box = $(".grafico", div), legenda = $(".atlas-grafico-legenda", div);
        const animarEntrada = div._animar && !div._desenhado;
        div._desenhado = true;
        const cores = paletaCursos(a.cursos);
        try {
            ({ distribuicao: graficoDistribuicao, dispersao: graficoDispersao, proporcao: graficoProporcao, comparacao: graficoComparacao })[a.grafico](box, legenda, a, cores, animarEntrada);
        } catch (erro) {
            console.warn("Atlas: gráfico", erro);
            G.semDados(box, "Não foi possível desenhar o gráfico.");
        }
    }

    // Distribuição: densidade suavizada (kernel gaussiano) por curso — igual ao Dashboard
    function graficoDistribuicao(box, legenda, a, cores, animarEntrada) {
        const met = G.METRICAS[a.metrica] || G.METRICAS.media;
        const grupos = new Map();
        Object.entries(a.series || {}).forEach(([c, vals]) => {
            const s = cores.serie(c);
            if (!grupos.has(s)) grupos.set(s, { nome: s, cor: s === "Outros cursos" ? G.COR.cinzaClaro : cores.cor(c), vals: [], ordem: cores.ordem(c) });
            grupos.get(s).vals.push(...vals);
        });
        const series = [...grupos.values()].sort((x, y) => x.ordem - y.ordem);
        legenda.innerHTML = legendaHtml(series);
        if (!series.some(s => s.vals.length)) return G.semDados(box);
        const [d0, d1] = met.dominio, passos = 120;
        const xs = Array.from({ length: passos + 1 }, (_, i) => d0 + (d1 - d0) * i / passos);
        const curvas = series.map(s => {
            const n = s.vals.length;
            const media = s.vals.reduce((x, y) => x + y, 0) / n;
            const dp = Math.sqrt(s.vals.reduce((x, v) => x + (v - media) ** 2, 0) / Math.max(1, n - 1));
            const bw = Math.max((d1 - d0) * 0.05, 1.06 * dp * Math.pow(n, -0.2));
            const ys = xs.map(x => s.vals.reduce((acc, v) => acc + Math.exp(-0.5 * ((x - v) / bw) ** 2), 0) / (n * bw * Math.sqrt(2 * Math.PI)) * met.unidade * n);
            return { ...s, n, ys };
        });
        const yTicks = G.niceTicks(Math.max(...curvas.flatMap(c => c.ys)) * 1.1);
        const { svg, sx, sy, m, h } = G.eixos(box, { xDominio: met.dominio, xTicks: met.ticks, xFmt: met.fmt, xTitulo: met.rotulo, yTicks, yFmt: G.fmtTick, yTitulo: "Alunos" });
        const defs = G.el("defs", {}, svg);
        const camada = G.el("g", { class: "camada-serie" }, svg);
        const base = `atlasDist${Math.random().toString(36).slice(2, 8)}`;
        curvas.forEach((c, i) => {
            const g = G.el("linearGradient", { id: `${base}${i}`, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
            G.el("stop", { offset: "0%", "stop-color": c.cor, "stop-opacity": 0.55 }, g);
            G.el("stop", { offset: "100%", "stop-color": c.cor, "stop-opacity": 0.02 }, g);
            const pts = xs.map((x, k) => `${sx(x).toFixed(1)},${sy(c.ys[k]).toFixed(1)}`);
            G.el("path", { d: `M${sx(d0)},${sy(0)} L${pts.join(" L")} L${sx(d1)},${sy(0)} Z`, fill: `url(#${base}${i})` }, camada);
            G.el("path", { d: `M${pts.join(" L")}`, fill: "none", stroke: c.cor, "stroke-width": 1.5, "stroke-linejoin": "round" }, camada);
        });
        if (animarEntrada) {
            animar(camada, [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)" }], { duration: M.DUR.grafico, easing: M.CURVA.suave });
            animar(camada, [{ transform: "scaleY(0.15)", opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: M.DUR.grafico + 150 });
        }
        const mira = G.el("line", { y1: m.topo, y2: m.topo + h, class: "mira", visibility: "hidden" }, svg);
        const area = G.el("rect", { x: m.esq, y: m.topo, width: sx(d1) - m.esq, height: h, fill: "transparent" }, svg);
        area.addEventListener("mousemove", ev => {
            const r = svg.getBoundingClientRect();
            const k = Math.max(0, Math.min(passos, Math.round((ev.clientX - r.left - m.esq) / (sx(d1) - m.esq) * passos)));
            mira.setAttribute("x1", sx(xs[k])); mira.setAttribute("x2", sx(xs[k]));
            mira.setAttribute("visibility", "visible");
            G.mostrarDica(`<strong>${met.rotulo} ${met.fmt(xs[k])}</strong><br><span class="small">por faixa de ${met.faixa}</span>${
                curvas.map(c => G.linhaDica(c.cor, `${esc(c.nome)}: ≈ ${c.ys[k].toFixed(1)} alunos`)).join("")}`, ev.clientX, ev.clientY);
        });
        area.addEventListener("mouseleave", () => { mira.setAttribute("visibility", "hidden"); G.esconderDica(); });
    }

    // Dispersão média × frequência: um ponto por aluno; clicar abre a análise de risco
    function graficoDispersao(box, legenda, a, cores, animarEntrada) {
        const mx = G.METRICAS.media, my = G.METRICAS.frequencia;
        const pontos = a.pontos || [];
        const presentes = new Map();
        pontos.forEach(p => { const s = cores.serie(p.curso); if (!presentes.has(s)) presentes.set(s, { nome: s, cor: s === "Outros cursos" ? G.COR.cinzaClaro : cores.cor(p.curso), ordem: cores.ordem(p.curso) }); });
        legenda.innerHTML = legendaHtml([...presentes.values()].sort((x, y) => x.ordem - y.ordem));
        if (!pontos.length) return G.semDados(box);
        const { svg, sx, sy } = G.eixos(box, { xDominio: mx.dominio, xTicks: mx.ticks, xFmt: mx.fmt, xTitulo: mx.rotuloCurto, yTicks: my.ticks, yFmt: my.fmt, yTitulo: my.rotuloCurto });
        pontos.forEach(p => {
            const cor = cores.serie(p.curso) === "Outros cursos" ? G.COR.cinzaClaro : cores.cor(p.curso);
            const cx = sx(p.media), cy = sy(p.frequencia);
            const ponto = G.el("circle", { cx, cy, r: 4, fill: cor, class: "ponto-dispersao" }, svg);
            if (animarEntrada) {
                animar(ponto, [{ opacity: 0, transform: "scale(0)" }, { opacity: 1, transform: "scale(1)" }],
                    { duration: M.DUR.lento, delay: 80 + (p.media / 10) * 520, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)" });
            }
            const alvo = G.el("circle", { cx, cy, r: 9, fill: "transparent", style: "cursor:pointer" }, svg);
            alvo.addEventListener("mousemove", ev => {
                ponto.style.r = "6px";
                G.mostrarDica(`<strong>${esc(p.nome)}</strong>${G.linhaDica(cor, esc(p.curso))}Média: ${mx.fmt(p.media)} · Frequência: ${my.fmt(p.frequencia)}<br>Status: ${esc(p.status)}`, ev.clientX, ev.clientY);
            });
            alvo.addEventListener("mouseleave", () => { ponto.style.r = ""; G.esconderDica(); });
            alvo.addEventListener("click", () => { G.esconderDica(); G.abrirRisco(p); });
        });
    }

    // Proporção: rosca com segmentos de pontas arredondadas e legenda com valores
    function graficoProporcao(box, legenda, a, cores, animarEntrada) {
        const fatias = (a.fatias || []).map(f => ({ ...f, cor: a.agrupar === "status" ? G.COR_STATUS[f.nome] || G.COR.cinzaClaro : cores.cor(f.nome) }));
        const total = fatias.reduce((s, f) => s + f.valor, 0);
        legenda.innerHTML = fatias.map(f => `
            <div class="legenda-item"><span class="bolinha" style="background:${f.cor}"></span>
                <div class="textos"><span class="small">${esc(f.nome)}</span>
                <span class="small valor">${f.valor} (${total ? fmtNum(f.valor / total * 100) : 0}%)</span></div>
            </div>`).join("");
        if (!total) return G.semDados(box);
        box.innerHTML = "";
        const svg = G.el("svg", { viewBox: "0 0 200 200", role: "img", "aria-label": a.titulo }, box);
        const cx = 100, cy = 100, r = 88, esp = 16;
        const ativas = fatias.filter(f => f.valor > 0);
        const folga = ativas.length > 1 ? (esp + 6) / r : 0;
        if (animarEntrada) animar(svg, [{ transform: "rotate(-30deg) scale(0.92)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: M.DUR.grafico });
        const dica = f => ev => G.mostrarDica(G.linhaDica(f.cor, `${esc(f.nome)}: ${f.valor} (${fmtNum(f.valor / total * 100)}%)`), ev.clientX, ev.clientY);
        if (ativas.length === 1) {
            G.el("circle", { cx, cy, r, fill: "none", stroke: ativas[0].cor, "stroke-width": esp, class: "segmento" }, svg).addEventListener("mousemove", dica(ativas[0]));
            svg.addEventListener("mouseleave", G.esconderDica);
            return;
        }
        const arco = (a0, a1) => `M${cx + r * Math.cos(a0)},${cy + r * Math.sin(a0)} A${r},${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${cx + r * Math.cos(a1)},${cy + r * Math.sin(a1)}`;
        let ang = -Math.PI / 2;
        ativas.forEach((f, i) => {
            const varredura = f.valor / total * Math.PI * 2;
            const a0 = ang + folga / 2, a1 = Math.max(a0 + 0.001, ang + varredura - folga / 2);
            ang += varredura;
            const seg = G.el("path", { d: arco(a0, a1), fill: "none", stroke: f.cor, "stroke-width": esp, "stroke-linecap": "round", class: "segmento" }, svg);
            if (animarEntrada) {
                seg.style.opacity = 0;
                M.interpolar(M.DUR.grafico * Math.max(0.35, (a1 - a0) / (Math.PI * 2)) + 250, t => {
                    seg.style.opacity = t > 0 ? 1 : 0;
                    seg.setAttribute("d", arco(a0, a0 + Math.max(0.001, (a1 - a0) * t)));
                }, 120 * i);
            }
            seg.addEventListener("mousemove", dica(f));
            seg.addEventListener("mouseleave", G.esconderDica);
        });
    }

    // Comparação entre cursos: uma barra por curso (pontas arredondadas, valor acima)
    function graficoComparacao(box, legenda, a, cores, animarEntrada) {
        const chave = a.metrica || "media";
        const met = G.METRICAS[chave];
        const itens = (a.por_curso || []).filter(c => c[chave] !== null && c[chave] !== undefined)
            .sort((x, y) => cores.ordem(x.curso) - cores.ordem(y.curso) || x.curso.localeCompare(y.curso, "pt-BR"));
        legenda.innerHTML = legendaHtml(itens.map(c => ({ nome: c.curso, cor: cores.cor(c.curso) })));
        if (!itens.length) return G.semDados(box);
        const n = itens.length;
        // Rótulo do curso cabe na faixa de cada barra (~7 px por caractere no texto small)
        const maxLetras = Math.max(6, Math.floor((box.clientWidth - 70) / n / 7.2));
        const curto = t => (t.length > maxLetras ? `${t.slice(0, maxLetras - 1)}…` : t);
        const { svg, sx, sy } = G.eixos(box, {
            xDominio: [0, n], xTicks: itens.map((_, i) => i + 0.5), xFmt: v => curto(itens[Math.floor(v)].curso), xTitulo: "Curso", xBandas: true,
            yTicks: met.ticks, yFmt: met.fmt, yTitulo: ROTULO_METRICA[chave],
        });
        const banda = sx(1) - sx(0);
        const largura = Math.max(12, Math.min(48, banda * 0.42));
        itens.forEach((c, i) => {
            const cor = cores.cor(c.curso);
            const x = sx(i + 0.5) - largura / 2, y = sy(c[chave]), base = sy(0), alt = Math.max(0, base - y);
            const rr = Math.min(4, alt);
            const barra = G.el("path", {
                d: `M${x},${base} L${x},${y + rr} Q${x},${y} ${x + rr},${y} L${x + largura - rr},${y} Q${x + largura},${y} ${x + largura},${y + rr} L${x + largura},${base} Z`,
                fill: cor, class: "barra",
            }, svg);
            const rotulo = G.el("text", { x: x + largura / 2, y: y - 8, "text-anchor": "middle", class: "eixo-texto valor-barra" }, svg);
            rotulo.textContent = met.fmt(c[chave]);
            if (animarEntrada) {
                animar(barra, [{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: M.DUR.grafico, delay: 90 * i });
                animar(rotulo, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.medio, delay: M.DUR.grafico * 0.6 + 90 * i });
            }
            const alvo = G.el("rect", { x: sx(i), y: sy(met.dominio[1]), width: banda, height: base - sy(met.dominio[1]), fill: "transparent" }, svg);
            alvo.addEventListener("mouseenter", () => barra.classList.add("realce"));
            alvo.addEventListener("mouseleave", () => { barra.classList.remove("realce"); G.esconderDica(); });
            alvo.addEventListener("mousemove", ev => G.mostrarDica(`<strong>${esc(c.curso)}</strong>${G.linhaDica(cor, `${c.alunos} alunos · ${c.criticos} crítico(s)`)}`
                + `Média: ${fmtNum(c.media)} · Frequência: ${fmtNum(c.frequencia)}%<br>Risco médio: ${fmtNum(c.risco, 0)}%`, ev.clientX, ev.clientY));
        });
    }

    // Mapa 3D do campus (mesmo estilo da tela Mapa); criado só quando o cartão aparece na tela
    let carregandoMapbox = null;
    let campus = null;
    const mapasVivos = new Set();
    function carregarMapbox() {
        if (window.mapboxgl) return Promise.resolve();
        if (!carregandoMapbox) {
            const recurso = (url, tipo) => new Promise((ok, falha) => {
                const no = tipo === "css"
                    ? Object.assign(document.createElement("link"), { rel: "stylesheet", href: url })
                    : Object.assign(document.createElement("script"), { src: url });
                no.onload = ok; no.onerror = falha;
                document.head.appendChild(no);
            });
            carregandoMapbox = Promise.all([recurso(MAPBOX.css, "css"), recurso(MAPBOX.js, "js")])
                .catch(e => { carregandoMapbox = null; throw e; });
        }
        return carregandoMapbox;
    }
    function dadosCampus() {
        if (!campus) campus = api("/api/campus/").catch(e => { campus = null; throw e; });
        return campus;
    }

    const observador = "IntersectionObserver" in window ? new IntersectionObserver(entradas => {
        entradas.forEach(en => {
            const cartao = en.target;
            if (en.isIntersecting) criarMapa(cartao);
            else if (cartao._mapa) liberarMapa(cartao);
        });
    }, { root: null, rootMargin: "300px 0px" }) : null;

    function cartaoMapa(a) {
        const div = document.createElement("div");
        div.className = "atlas-mapa";
        div._anexo = a;
        const p = a.ponto;
        div.innerHTML = `
            <div class="mapa-vivo" role="region" aria-label="Mapa do campus com ${esc(a.destino)}"></div>
            <div class="atlas-mapa-barra">
                <span class="atlas-mapa-destino"><span class="selo-bloco" aria-hidden="true">${esc(p.codigo)}</span><span>${esc(a.destino)}</span></span>
                <span class="atlas-mapa-botoes" style="display:flex;gap:8px">
                    <button type="button" class="botao compacto raio-10" data-ver><span>Abrir no mapa</span></button>
                    <button type="button" class="botao botao-primario compacto raio-10" data-rota><img class="icone" src="${ICONES}rota.svg" alt=""><span>Como chegar</span></button>
                </span>
            </div>`;
        div.addEventListener("click", e => {
            const rota = e.target.closest("[data-rota]");
            if (!rota && !e.target.closest("[data-ver]")) return;
            location.hash = "mapa";
            if (window.SIMPA_GPS && window.SIMPA_GPS.focar) window.SIMPA_GPS.focar(p.codigo, !!rota);
        });
        if (!MAPBOX.token) {
            $(".mapa-vivo", div).outerHTML = `<div class="atlas-mapa-aviso">${esc(a.destino)} fica no ${esc(a.endereco)}.<br>Configure MAPBOX_TOKEN para ver o mapa.</div>`;
        } else if (observador) {
            requestAnimationFrame(() => observador.observe(div));
        } else {
            criarMapa(div);
        }
        return div;
    }

    async function criarMapa(cartao) {
        if (cartao._mapa || cartao._criando) return;
        cartao._criando = true;
        try {
            const [, dados] = await Promise.all([carregarMapbox(), dadosCampus()]);
            if (!cartao.isConnected) return;
            const mapboxgl = window.mapboxgl;
            if (mapboxgl.supported && !mapboxgl.supported()) throw new Error("webgl");
            mapboxgl.accessToken = MAPBOX.token;
            const p = cartao._anexo.ponto;
            const mapa = new mapboxgl.Map({
                container: $(".mapa-vivo", cartao),
                style: "mapbox://styles/mapbox/standard",
                config: { basemap: { lightPreset: document.documentElement.dataset.tema === "claro" ? "day" : "night", show3dObjects: true, showPointOfInterestLabels: false, showTransitLabels: false } },
                center: [p.longitude, p.latitude],
                zoom: 17.3, pitch: 55, bearing: -18,
                language: "pt",
                cooperativeGestures: true,
                attributionControl: { compact: true },
                fadeDuration: semMovimento() ? 0 : 300,
            });
            dados.pontos.forEach(pt => {
                const no = document.createElement("div");
                no.className = `pino mini ${pt.tipo === "referencia" ? "referencia" : ""} ${pt.codigo.length > 1 ? "compacto" : ""} ${pt.codigo === p.codigo ? "selecionado" : ""}`;
                no.title = pt.nome;
                no.innerHTML = `<span>${esc(pt.codigo)}</span>`;
                new mapboxgl.Marker({ element: no, anchor: "bottom" }).setLngLat([pt.longitude, pt.latitude]).addTo(mapa);
            });
            cartao._mapa = mapa;
            mapasVivos.add(cartao);
        } catch (erro) {
            console.warn("Atlas: mapa indisponível", erro);
            const vivo = $(".mapa-vivo", cartao);
            if (vivo) vivo.outerHTML = `<div class="atlas-mapa-aviso">Não foi possível carregar o mapa agora.<br>${esc(cartao._anexo.destino)} fica no ${esc(cartao._anexo.endereco)}.</div>`;
        } finally {
            cartao._criando = false;
        }
    }
    function liberarMapa(cartao) {
        if (cartao._mapa) { cartao._mapa.remove(); cartao._mapa = null; }
        mapasVivos.delete(cartao);
    }
    function destruirMapas(dentro = null) {
        [...mapasVivos].forEach(c => { if (!dentro || dentro.contains(c)) liberarMapa(c); });
        if (observador) $$(".atlas-mapa", dentro || el.mensagens).forEach(c => observador.unobserve(c));
    }

    // ------------------------------------------------------------------
    // Campo de mensagem
    // ------------------------------------------------------------------
    function ajustarAltura() {
        el.texto.style.height = "20px";
        el.texto.style.height = `${Math.min(el.texto.scrollHeight, 200)}px`;
    }
    // Enquanto o Atlas responde, o botão de enviar vira Parar
    function atualizarBotao() {
        const parar = estado.enviando;
        const visivel = parar || !!el.texto.value.trim();
        if (visivel && el.enviar.hidden) {
            el.enviar.hidden = false;
            M.entrar(el.enviar, { y: 0, escala: 0.6, dur: M.DUR.rapido });
        } else if (!visivel) el.enviar.hidden = true;
        if (el.enviar.classList.contains("parar") !== parar) {
            el.enviar.classList.toggle("parar", parar);
            $("img", el.enviar).src = `${ICONES}${parar ? "parar.svg" : "direita.svg"}`;
            el.enviar.setAttribute("aria-label", parar ? "Parar resposta" : "Enviar");
            el.enviar.title = parar ? "Parar (Esc)" : "Enviar (Enter)";
            if (!el.enviar.hidden) M.entrar($("img", el.enviar), { y: 0, escala: 0.6, dur: M.DUR.micro });
        }
        el.enviar.disabled = estado.parando;
    }
    el.texto.addEventListener("input", () => { ajustarAltura(); atualizarBotao(); });
    el.texto.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            if (!estado.enviando) el.form.requestSubmit();  // Enter não para a resposta; só o botão ou Esc
        } else if (e.key === "Escape" && estado.enviando) {
            e.preventDefault();
            parar();
        }
    });
    el.form.addEventListener("submit", e => {
        e.preventDefault();
        if (estado.enviando) { parar(); return; }
        perguntar(el.texto.value);
    });
    el.form.addEventListener("click", e => {
        if (e.target === el.form || e.target.closest(".postar-linha") === e.target) el.texto.focus();
    });
    $("#atlasAtalhos").addEventListener("click", e => {
        e.stopPropagation();
        abrirMenu(e.currentTarget, $("#menuAtlas"));
    });
    $("#menuAtlas").addEventListener("click", e => {
        const op = e.target.closest("[data-atalho]");
        if (!op) return;
        fecharMenu();
        el.texto.value = op.dataset.atalho;
        ajustarAltura();
        atualizarBotao();
        el.texto.focus();
        el.texto.setSelectionRange(el.texto.value.length, el.texto.value.length);
    });

    // Pela pesquisa do cabeçalho, a pergunta sempre começa uma conversa nova
    window.SIMPA_ATLAS = {
        abrir,
        perguntar: texto => perguntar(texto, true),
        consultar,
        renderizar: (container, texto, animarNovos = false) => renderizarTexto(container, texto, animarNovos),
        textoPuro,
    };
    if (location.hash.startsWith("#atlas")) abrir(location.hash.slice(1).split("/").slice(1));
})();

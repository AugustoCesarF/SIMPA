/* SIMPA — Atlas, o agente do SIMPA (módulo "Atlas" do trilho).
   Conversas com respostas em streaming (Server-Sent Events via fetch), cartões de mapa do
   campus e propostas de intervenção que só são gravadas quando a pessoa confirma. */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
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
        mensagens: [],
        enviando: false,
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
    function markdown(texto) {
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
        return blocos.join("");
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
            estado.conversas = estado.conversas.filter(x => x.id !== id);
            if (estado.atual === id) { estado.atual = null; mostrarInicio(); location.hash = "atlas"; }
            renderizarLista();
            toast("Conversa excluída.", "sucesso");
        };
        if (U.confirmar) U.confirmar("Excluir conversa", `A conversa “${c ? c.titulo : ""}” será excluída. Essa ação não pode ser desfeita.`, excluir);
        else excluir().catch(() => toast("Não foi possível excluir a conversa.", "erro"));
    });
    $("#novaConversa").addEventListener("click", e => {
        e.preventDefault();
        if (estado.enviando) return;
        estado.atual = null;
        mostrarInicio();
        if (location.hash !== "#atlas") location.hash = "atlas";
        renderizarLista();
        el.texto.focus();
    });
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
            dados.mensagens.forEach(m => el.mensagens.appendChild(m.papel === "usuario" ? noUsuario(m.texto) : noAtlas(m)));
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
    function noUsuario(texto) {
        const div = document.createElement("div");
        div.className = "msg-usuario";
        div.textContent = texto;
        return div;
    }
    function noAtlas(m) {
        const div = document.createElement("div");
        div.className = "msg-atlas";
        if (m.id) div.dataset.id = m.id;
        div.innerHTML = `
            <div class="atlas-status" role="status" hidden>
                <span class="atlas-pontos" aria-hidden="true"><i></i><i></i><i></i></span>
                <span class="atlas-status-texto"></span>
            </div>
            <div class="msg-anexos" hidden></div>
            <div class="msg-texto"></div>
            <div class="msg-acoes" hidden>
                <button type="button" data-copiar aria-label="Copiar resposta" title="Copiar"><img src="${ICONES}copiar.svg" width="16" height="16" alt=""></button>
                <button type="button" data-refazer aria-label="Gerar a resposta de novo" title="Refazer"><img src="${ICONES}refazer.svg" width="16" height="16" alt=""></button>
            </div>`;
        div._texto = m.texto || "";
        (m.anexos || []).forEach(a => adicionarAnexo(div, a));
        $(".msg-texto", div).innerHTML = markdown(div._texto);
        if (m.id) $(".msg-acoes", div).hidden = false;
        return div;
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
            const saida = animar(s, [{ opacity: 1 }, { opacity: 0 }], { duration: 120 });
            if (saida && saida.finished) saida.finished.then(() => { s.hidden = true; }, () => { s.hidden = true; });
            else s.hidden = true;
            return;
        }
        if (!s.hidden && rotulo.textContent === texto) return;
        const aparecendo = s.hidden;
        rotulo.textContent = texto;
        s.hidden = false;
        if (aparecendo) animar(s, [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }], { duration: 220 });
        else animar(rotulo, [{ opacity: 0, transform: "translateY(6px)", filter: "blur(2px)" }, { opacity: 1, transform: "none", filter: "none" }], { duration: 260 });
    }

    function pertoDoFim() {
        return el.rolagem.scrollHeight - el.rolagem.scrollTop - el.rolagem.clientHeight < 120;
    }
    function descer(forcar = false) {
        if (forcar || pertoDoFim()) el.rolagem.scrollTop = el.rolagem.scrollHeight;
    }

    el.mensagens.addEventListener("click", async e => {
        const msg = e.target.closest(".msg-atlas");
        if (!msg) return;
        if (e.target.closest("[data-copiar]")) {
            try {
                await navigator.clipboard.writeText(textoPuro(msg._texto));
                toast("Resposta copiada.", "sucesso");
            } catch (_) {
                toast("Não foi possível copiar a resposta.", "erro");
            }
        } else if (e.target.closest("[data-refazer]")) {
            if (!estado.enviando && estado.atual) enviar(null, { refazer: true, alvo: msg });
        }
    });

    // ------------------------------------------------------------------
    // Envio e streaming
    // ------------------------------------------------------------------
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

    async function enviar(texto, { refazer = false, alvo = null } = {}) {
        estado.enviando = true;
        atualizarBotao();
        mostrarConversa();
        let msg;
        if (refazer) {
            msg = alvo;
            destruirMapas(msg);
            msg._texto = "";
            $(".msg-texto", msg).innerHTML = "";
            $(".msg-anexos", msg).innerHTML = "";
            $(".msg-anexos", msg).hidden = true;
            $(".msg-acoes", msg).hidden = true;
        } else {
            el.mensagens.appendChild(noUsuario(texto));
            msg = noAtlas({});
            el.mensagens.appendChild(msg);
            el.texto.value = "";
            ajustarAltura();
        }
        status(msg, refazer ? "Gerando de novo" : "Pensando");
        descer(true);

        const corpo = refazer ? { conversa: estado.atual, refazer: true } : { conversa: estado.atual, texto };
        const textoEl = $(".msg-texto", msg);
        let pendente = false;
        const desenhar = () => {
            if (pendente) return;
            pendente = true;
            requestAnimationFrame(() => {
                pendente = false;
                const fim = pertoDoFim();
                textoEl.innerHTML = markdown(msg._texto);
                if (fim) descer(true);
            });
        };

        try {
            const resp = await fetch("/api/atlas/mensagens/", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), Accept: "text/event-stream" },
                body: JSON.stringify(corpo),
            });
            if (!resp.ok) {
                let dados = {};
                try { dados = await resp.json(); } catch (_) { /* sem corpo */ }
                const motivo = dados.detail || (dados.texto && dados.texto[0]) || "Não foi possível enviar a mensagem.";
                status(msg, null);
                msg._texto = `_${motivo}_`;
                textoEl.innerHTML = markdown(msg._texto);
                if (resp.status === 401) semLogin();
                return;
            }
            textoEl.classList.add("digitando");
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
                    if (!evento || !linha) continue;
                    tratarEvento(evento, JSON.parse(linha), msg, desenhar);
                }
            }
        } catch (erro) {
            console.error(erro);
            status(msg, null);
            msg._texto += (msg._texto ? "\n\n" : "") + "_A conexão com o Atlas caiu. Tente de novo._";
            textoEl.innerHTML = markdown(msg._texto);
        } finally {
            textoEl.classList.remove("digitando");
            status(msg, null);
            if (msg._texto) textoEl.innerHTML = markdown(msg._texto);
            $(".msg-acoes", msg).hidden = !msg.dataset.id;
            estado.enviando = false;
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
        } else if (tipo === "status") {
            if (!msg._texto) status(msg, dados.texto);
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
            estado.conversas = [dados.conversa, ...estado.conversas.filter(c => c.id !== dados.conversa.id)];
            renderizarLista();
            if (estado.dados) estado.dados.usadas_hoje += 1;
        }
    }

    // ------------------------------------------------------------------
    // Cartões (anexos)
    // ------------------------------------------------------------------
    function adicionarAnexo(msg, anexo, animado = false) {
        const caixa = $(".msg-anexos", msg);
        let no = null;
        if (anexo.tipo === "mapa") no = cartaoMapa(anexo);
        else if (anexo.tipo === "intervencao") no = cartaoIntervencao(anexo);
        if (!no) return;
        caixa.hidden = false;
        caixa.appendChild(no);
        if (animado) animar(no, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: 240 });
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
                config: { basemap: { lightPreset: "night", show3dObjects: true, showPointOfInterestLabels: false, showTransitLabels: false } },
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
    function atualizarBotao() {
        const tem = !!el.texto.value.trim();
        el.enviar.hidden = !tem;
        el.enviar.disabled = estado.enviando;
    }
    el.texto.addEventListener("input", () => { ajustarAltura(); atualizarBotao(); });
    el.texto.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            el.form.requestSubmit();
        }
    });
    el.form.addEventListener("submit", e => {
        e.preventDefault();
        if (estado.enviando) return;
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
    window.SIMPA_ATLAS = { abrir, perguntar: texto => perguntar(texto, true) };
    if (location.hash.startsWith("#atlas")) abrir(location.hash.slice(1).split("/").slice(1));
})();

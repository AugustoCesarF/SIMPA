/* SIMPA — Social → Comunidades (protótipo do Figma, versão "conversa"):
   canais Geral/Eventos, publicações com texto, link, imagem ou enquete com prazo,
   curtidas, comentários com respostas, cartão da comunidade e lista de membros. */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
    const M = window.SIMPA_MOV;
    const CFG = window.SIMPA_SOCIAL_CFG || {};
    if (!U) return;
    const { $, $$, esc, toast, api, csrf, animar, semMovimento, abrirMenu, fecharMenu, abrirModal, fecharModais } = U;
    const ICONE = nome => `${CFG.icones}${nome}.svg`;
    const ORDENS = { recentes: "mais recentes", antigas: "mais antigas", populares: "populares" };
    const MSG_LOGIN = "Entre com sua conta para participar da comunidade.";
    const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
    const TIPOS_IMAGEM = ["image/jpeg", "image/png", "image/gif", "image/webp"];
    const MAX_IMAGEM = 5 * 1024 * 1024;

    const estado = {
        carregado: false,
        comunidades: [],
        canais: [{ id: "geral", nome: "Geral" }, { id: "eventos", nome: "Eventos" }],
        usuario: null,
        atual: null,          // id da comunidade aberta
        canal: "geral",
        ordem: "recentes",
        busca: "",
        postagens: [],
        destaque: null,       // publicação vinda de um link compartilhado
        req: 0,
        imagem: null,         // File anexado ao campo de mensagem
        respondendo: {},      // { [postagem]: { id, nome } }
    };

    // ------------------------------------------------------------------
    // Utilidades
    // ------------------------------------------------------------------
    const json = (corpo, metodo = "POST") => ({ method: metodo, headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify(corpo) });
    const formulario = (dados, metodo = "POST") => ({ method: metodo, headers: { "X-CSRFToken": csrf() }, body: dados });
    const ehLogin = err => err && (err.status === 401 || err.status === 403);
    const logado = () => Boolean(estado.usuario && estado.usuario.autenticado);
    const comunidadeAtual = () => estado.comunidades.find(c => c.id === estado.atual);
    const doisDigitos = n => (n < 10 ? `0${n}` : String(n));  // "02" como no protótipo
    const mensagemErro = (err, padrao) => (ehLogin(err) ? (err.dados && err.dados.detail) || MSG_LOGIN
        : err.dados && typeof err.dados === "object" ? Object.values(err.dados).flat().join(" ") : padrao);

    function avatar(pessoa, pequeno = false) {
        const classe = `avatar-pessoa${pequeno ? " pequeno" : ""}`;
        return pessoa.avatar
            ? `<span class="${classe}" aria-hidden="true"><img src="${esc(pessoa.avatar)}" alt=""></span>`
            : `<span class="${classe}" aria-hidden="true">${esc(pessoa.iniciais || "?")}</span>`;
    }
    const classeCor = c => `cor-${c.cor || "azul"}`;
    const suasComunidades = () => (logado() ? estado.comunidades.filter(c => c.membro) : estado.comunidades);
    function iconeComunidade(c) {
        return c.icone ? `<img class="foto" src="${esc(c.icone)}" alt="">` : `<img src="${ICONE(c.simbolo || "comunidade")}" alt="">`;
    }
    function tempo(iso) {
        const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
        if (s < 60) return "agora";
        if (s < 3600) return `${Math.floor(s / 60)}min atrás`;
        if (s < 86400) return `${Math.floor(s / 3600)}h atrás`;
        if (s < 172800) return "ontem";
        if (s < 7 * 86400) return `${Math.floor(s / 86400)} dias atrás`;
        return new Date(iso).toLocaleDateString("pt-BR");
    }
    function prazo(iso) {
        const s = (new Date(iso).getTime() - Date.now()) / 1000;
        if (s <= 0) return "encerrada";
        if (s < 3600) return `encerra em ${Math.max(1, Math.round(s / 60))} min`;
        if (s < 86400) return `encerra em ${Math.round(s / 3600)}h`;
        const d = Math.round(s / 86400);
        return `encerra em ${d} dia${d === 1 ? "" : "s"}`;
    }
    const diaDe = iso => { const d = new Date(iso); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
    function rotuloDia(dia) {
        const hoje = diaDe(new Date().toISOString());
        const dias = Math.round((hoje - dia) / 86400000);
        const base = `${doisDigitos(dia.getDate())} de ${MESES[dia.getMonth()]}${dia.getFullYear() !== hoje.getFullYear() ? ` de ${dia.getFullYear()}` : ""}`;
        return dias === 0 ? `Hoje, ${base}` : dias === 1 ? `Ontem, ${base}` : base;
    }
    function linkSeguro(url) {
        try { const u = new URL(url); return ["http:", "https:"].includes(u.protocol) ? u.href : null; } catch (_) { return null; }
    }

    // ------------------------------------------------------------------
    // Abertura: #social, #social/<comunidade> ou #social/<comunidade>/<publicação>
    // ------------------------------------------------------------------
    async function carregarComunidades(forcar = false) {
        if (estado.carregado && !forcar) return true;
        try {
            const d = await api("/api/social/comunidades/");
            estado.comunidades = d.comunidades;
            estado.usuario = d.usuario;
            if (d.canais && d.canais.length) estado.canais = d.canais;
        } catch (err) {
            toast(err.dados && err.dados.detail ? err.dados.detail : "Não foi possível carregar as comunidades.", "erro");
            return false;
        }
        if (!estado.carregado) { estado.carregado = true; prepararComposer(); renderizarCanais(); }
        return true;
    }

    async function abrir(detalhes = []) {
        const [idComunidade, idPostagem] = detalhes.map(Number);
        if (idPostagem) estado.destaque = idPostagem;
        if (!(await carregarComunidades())) return;
        const alvo = estado.comunidades.find(c => c.id === idComunidade) || comunidadeAtual() || suasComunidades()[0] || estado.comunidades[0];
        renderizarComunidades();
        // Sem nenhuma comunidade: as comunidades são criadas pelos usuários, então o Social mostra só o convite
        $(".social").classList.toggle("sem-comunidades", !alvo);
        if (!alvo) {
            estado.atual = null;
            const criar = estado.usuario.pode_criar;
            $("#feed").innerHTML = `<div class="social-vazio">
                <span class="social-vazio-icone"><img class="icone" src="${ICONE("comunidade")}" alt=""></span>
                <h2>Nenhuma comunidade ainda</h2>
                <p>${criar ? "Crie a primeira comunidade para um curso, uma turma ou um grupo. Ao vincular um curso, os alunos dele entram como membros."
                    : "Quando um professor criar uma comunidade, ela aparece aqui."}</p>
                ${criar ? `<button class="botao botao-primario" type="button" data-criar-comunidade><img class="icone" src="${ICONE("adicionar")}" alt=""><span>Criar comunidade</span></button>` : ""}
            </div>`;
            const botao = $("[data-criar-comunidade]", $("#feed"));
            if (botao) botao.addEventListener("click", () => $("#criarComunidade").click());
            $("#membrosLista").innerHTML = "";
            return;
        }
        if (alvo.id !== estado.atual || idPostagem) selecionar(alvo.id);
        else { renderizarCartao(); carregarMembros(); }
    }

    function renderizarComunidades() {
        // Quem ainda não participa de nenhuma comunidade vê todas, para abrir uma e pedir para entrar
        const minhas = suasComunidades();
        const lista = minhas.length ? minhas : estado.comunidades;
        if (!lista.length) {
            $("#listaComunidades").innerHTML = `<p class="vazio">Ainda não há comunidades.</p>`;
            return;
        }
        const aviso = minhas.length ? "" : `<p class="vazio">Você ainda não participa de nenhuma comunidade. Abra uma delas para pedir para entrar.</p>`;
        $("#listaComunidades").innerHTML = aviso + lista.map(c => {
            // Em Fórum, Turmas ou Avisos nenhuma comunidade fica marcada
            const ativa = location.hash.startsWith("#social") && c.id === estado.atual;
            return `<a href="#social/${c.id}" data-comunidade="${c.id}" class="${ativa ? "ativo" : ""}" ${ativa ? 'aria-current="page"' : ""} title="${esc(c.descricao || c.nome)}"><span>${esc(c.nome)}</span></a>`;
        }).join("");
        U.cascataNovos($("#listaComunidades"), "comunidade");
    }

    function renderizarCartao() {
        const c = comunidadeAtual();
        if (!c) return;
        $("#canalNome").textContent = c.nome;
        $("#comunidadeVerificada").hidden = !c.verificada;
        $("#comunidadeMembros").textContent = `${c.membros} membro${c.membros === 1 ? "" : "s"}`;
        $("#comunidadeIcone").innerHTML = iconeComunidade(c);
        $("#comunidadeIcone").className = `icone-comunidade ${classeCor(c)}`;
        $("#boasVindasIcone").innerHTML = iconeComunidade(c);
        $("#boasVindasIcone").className = `icone-comunidade grande ${classeCor(c)}`;
        prepararComposer();
        $("#boasVindasTitulo").textContent = `Bem-vindo(a) à comunidade de ${c.nome}`;
        $("#configurarComunidade").hidden = !c.pode_gerenciar;
    }

    // Troca de comunidade: a identidade desliza e o feed dá um fade
    function animarTroca() {
        animar($("#comunidadeCartao .comunidade-info"), [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: 60 });
        animar($("#boasVindas"), [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: 80 });
        animar($("#canalFeed"), [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.medio });
    }

    function selecionar(id) {
        $(".social").classList.remove("sem-comunidades");
        const trocou = estado.atual !== null && estado.atual !== undefined && estado.atual !== id;
        estado.atual = id;
        estado.respondendo = {};
        renderizarComunidades();
        renderizarCartao();
        if (trocou) animarTroca();
        carregarPostagens();
        carregarMembros();
    }

    // ------------------------------------------------------------------
    // Canal (Geral / Eventos) e filtro
    // ------------------------------------------------------------------
    function renderizarCanais() {
        $("#menuCanal").innerHTML = `<p class="rotulo">Canal</p>` + estado.canais.map(c =>
            `<button type="button" class="opcao ${c.id === estado.canal ? "selecionada" : ""}" data-canal="${c.id}" role="menuitemradio" aria-checked="${c.id === estado.canal}"><span>${esc(c.nome)}</span></button>`).join("");
        $("#canalFeedTexto").textContent = (estado.canais.find(c => c.id === estado.canal) || {}).nome || "Geral";
    }
    $("#canalFeed").addEventListener("click", e => abrirMenu(e.currentTarget, $("#menuCanal")));
    $("#menuCanal").addEventListener("click", e => {
        const op = e.target.closest("[data-canal]");
        if (!op) return;
        fecharMenu();
        if (op.dataset.canal === estado.canal) return;
        estado.canal = op.dataset.canal;
        renderizarCanais();
        carregarPostagens();
    });
    $("#ordemFeed").addEventListener("click", e => abrirMenu(e.currentTarget, $("#menuOrdemFeed")));
    $("#menuOrdemFeed").addEventListener("click", e => {
        const op = e.target.closest("[data-ordem]");
        if (!op) return;
        fecharMenu();
        definirOrdem(op.dataset.ordem);
        carregarPostagens();
    });
    function definirOrdem(ordem) {
        estado.ordem = ordem;
        $$("#menuOrdemFeed .opcao").forEach(b => { const sim = b.dataset.ordem === ordem; b.classList.toggle("selecionada", sim); b.setAttribute("aria-checked", sim); });
        $("#ordemFeedTexto").textContent = `Filtrar por: ${ORDENS[ordem]}`;
    }

    function buscar(termo) {
        estado.busca = termo;
        if (estado.atual) carregarPostagens();
    }

    // ------------------------------------------------------------------
    // Feed: em ordem de conversa (as mais novas perto do campo de mensagem)
    // ------------------------------------------------------------------
    async function carregarPostagens() {
        if (!estado.atual) return;
        const id = ++estado.req;
        const feed = $("#feed");
        feed.classList.add("carregando");
        const params = new URLSearchParams({ ordem: estado.ordem, canal: estado.canal });
        if (estado.busca) params.set("busca", estado.busca);
        try {
            const d = await api(`/api/social/comunidades/${estado.atual}/postagens/?${params}`);
            if (id !== estado.req) return;
            estado.postagens = d.postagens;
            if (d.comunidade) atualizarComunidade(d.comunidade);
            renderizarFeed();
        } catch (_) {
            if (id === estado.req) feed.innerHTML = `<p class="feed-vazio">Não foi possível carregar as publicações.</p>`;
        } finally {
            if (id === estado.req) feed.classList.remove("carregando");
        }
    }
    function atualizarComunidade(dados) {
        const i = estado.comunidades.findIndex(c => c.id === dados.id);
        if (i >= 0) estado.comunidades[i] = { ...estado.comunidades[i], ...dados };
        renderizarCartao();
    }
    // "Populares" segue a ordem do servidor; nos outros filtros a conversa corre do mais antigo ao mais novo
    const emOrdemDeConversa = () => (estado.ordem === "populares" ? estado.postagens
        : [...estado.postagens].sort((a, b) => new Date(a.criada_em) - new Date(b.criada_em)));

    // Título da enquete como no protótipo: "ENQUETE · ENCERRA EM 30 MIN" (ou "· ENCERRADA"); o total de
    // votos fica na dica do título
    function tituloEnquete(p) {
        const prazoTexto = p.encerrada ? "encerrada" : p.encerra_em ? prazo(p.encerra_em) : "";
        return `Enquete${prazoTexto ? ` · ${prazoTexto}` : ""}`;
    }
    function dicaEnquete(p) {
        const info = [`${p.total_votos} voto${p.total_votos === 1 ? "" : "s"}`];
        if (p.meu_voto && !p.encerrada) info.push("clique em outra opção para mudar o seu voto");
        return info.join(" · ");
    }
    function htmlEnquete(p) {
        const fechada = p.encerrada;
        return `<div class="enquete">
                <div class="enquete-titulo" title="${esc(dicaEnquete(p))}"><img class="icone" src="${ICONE("enquete-titulo")}" alt=""><span class="rotulo">${esc(tituloEnquete(p))}</span></div>
                ${p.texto ? `<p class="postagem-texto">${esc(p.texto)}</p>` : ""}
            </div>
            <div class="enquete-opcoes" role="group" aria-label="Opções da enquete">
                ${p.opcoes.map(o => `<button type="button" class="opcao-enquete ${o.id === p.meu_voto ? "escolhida" : ""}" data-votar="${o.id}" aria-pressed="${o.id === p.meu_voto}" ${fechada ? "disabled" : ""}>
                    <i class="barra" style="width:${o.percentual}%"></i><span>${esc(o.texto)}</span><span class="pct">${o.percentual}%</span></button>`).join("")}
            </div>`;
    }

    function htmlPostagem(p) {
        const url = p.link && linkSeguro(p.link);
        const temAcoes = p.pode_editar || p.pode_excluir || p.pode_ocultar;
        const corpo = p.eh_enquete ? htmlEnquete(p) : `
            ${url ? `<a class="postagem-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer"><img class="icone" src="${ICONE("link")}" alt=""><span>${esc(p.link)}</span></a>` : ""}
            ${p.imagem ? `<a class="postagem-imagem" href="${esc(p.imagem)}" target="_blank" rel="noopener"><img src="${esc(p.imagem)}" alt="Imagem publicada por ${esc(p.autor.nome)}" loading="lazy"></a>` : ""}
            ${p.texto ? `<p class="postagem-texto">${esc(p.texto)}</p>` : ""}`;
        return `<article class="cartao postagem ${p.id === estado.destaque ? "destaque" : ""}" data-postagem="${p.id}">
            <div class="postagem-topo">
                <div class="autor">${avatar(p.autor)}
                    <div class="textos"><span>${esc(p.autor.nome)} <span class="quando" title="${esc(new Date(p.criada_em).toLocaleString("pt-BR"))}">· ${tempo(p.criada_em)}</span>${p.editada ? ` <span class="editada">· editada</span>` : ""}</span>
                        <span class="papel">${esc(p.autor.papel)}</span></div>
                </div>
                ${temAcoes ? `<button type="button" class="botao-acoes" data-menu-post="${p.id}" aria-label="Ações da publicação" aria-haspopup="menu" aria-expanded="false">
                    <img class="icone" src="${ICONE("acoes")}" data-icone-ativo="${ICONE("acoes-ativo")}" alt=""></button>` : ""}
            </div>
            <div class="postagem-corpo">${corpo}</div>
            <div class="engajamento">
                <button type="button" class="acao-post ${p.curti ? "ativo" : ""}" data-curtir="${p.id}" aria-pressed="${p.curti}" aria-label="Curtir (${p.curtidas})">
                    <img class="icone" src="${ICONE(p.curti ? "curtida-ativo" : "curtida")}" alt=""><span>${p.curtidas}</span></button>
                <button type="button" class="acao-post" data-comentar="${p.id}" aria-expanded="false" aria-label="Comentários (${p.comentarios})">
                    <img class="icone" src="${ICONE("comentar")}" alt=""><span>${doisDigitos(p.comentarios)}</span></button>
            </div>
            <div class="comentarios" data-comentarios="${p.id}" hidden></div>
        </article>`;
    }

    function renderizarFeed({ manterRolagem = false } = {}) {
        const feed = $("#feed");
        const rolagem = $("#feedRolagem");
        const lista = emOrdemDeConversa();
        if (!lista.length) {
            feed.innerHTML = `<p class="feed-vazio">${estado.busca ? `Nenhuma publicação encontrada para “${esc(estado.busca)}”.`
                : `Ainda não há publicações em #${esc((estado.canais.find(c => c.id === estado.canal) || {}).nome || "Geral")}. Que tal começar a conversa?`}</p>`;
            return;
        }
        let html = "", diaAnterior = null;
        lista.forEach(p => {
            const dia = diaDe(p.criada_em).getTime();
            if (estado.ordem !== "populares" && dia !== diaAnterior) {
                html += `<div class="feed-data" role="separator"><span>${rotuloDia(new Date(dia))}</span></div>`;
                diaAnterior = dia;
            }
            html += htmlPostagem(p);
        });
        const antes = rolagem.scrollTop;
        feed.innerHTML = html;
        const nova = estado.recemPublicada && $(`[data-postagem="${estado.recemPublicada}"]`, feed);
        estado.recemPublicada = null;
        if (nova) {
            // A publicação recém-enviada "sobe" do campo de mensagem e brilha em azul por um instante
            animar(nova, [{ opacity: 0, transform: "translateY(24px) scale(0.98)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.lento });
            if (!semMovimento()) { nova.classList.add("recem-publicada"); setTimeout(() => nova.classList.remove("recem-publicada"), 1700); }
        } else if (!semMovimento()) $$(".postagem", feed).slice(-8).forEach((el, i) => animar(el, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: 25 * i }));
        $$(".feed-data", feed).forEach(el => animar(el, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.medio }));
        $$(".opcao-enquete .barra", feed).forEach(b => animar(b, [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }], { duration: M.DUR.grafico, delay: 150 }));
        if (estado.destaque) {
            const alvo = $(`[data-postagem="${estado.destaque}"]`, feed);
            if (alvo) alvo.scrollIntoView({ block: "center", behavior: semMovimento() ? "auto" : "smooth" });
            estado.destaque = null;
        } else if (manterRolagem) {
            rolagem.scrollTop = antes;
        } else if (estado.ordem === "recentes") {
            rolagem.scrollTop = rolagem.scrollHeight;   // abre na mensagem mais nova
            // Imagens mudam a altura ao carregar: continua grudado no fim se o usuário não rolou para cima
            $$(".postagem-imagem img", feed).forEach(img => img.addEventListener("load", () => {
                if (rolagem.scrollHeight - rolagem.scrollTop - rolagem.clientHeight < img.offsetHeight + 120) rolagem.scrollTop = rolagem.scrollHeight;
            }, { once: true }));
        } else {
            rolagem.scrollTop = 0;
        }
    }

    // Enquete: as barras e os percentuais deslizam do valor antigo para o novo, e a opção escolhida pulsa
    function animarVoto(card, p) {
        const i = estado.postagens.findIndex(x => x.id === p.id);
        if (i >= 0) estado.postagens[i] = p;
        p.opcoes.forEach(o => {
            const b = $(`[data-votar="${o.id}"]`, card);
            if (!b) return;
            const escolhida = o.id === p.meu_voto;
            const ganhou = escolhida && !b.classList.contains("escolhida");
            b.classList.toggle("escolhida", escolhida);
            b.setAttribute("aria-pressed", escolhida);
            $(".barra", b).style.width = `${o.percentual}%`;
            const pct = $(".pct", b);
            const de = parseInt(pct.textContent, 10) || 0;
            if (semMovimento() || de === o.percentual) pct.textContent = `${o.percentual}%`;
            else {
                const ini = performance.now();
                const passo = agora => {
                    const t = Math.min(1, (agora - ini) / 560);
                    pct.textContent = `${Math.round(de + (o.percentual - de) * (1 - Math.pow(1 - t, 3)))}%`;
                    if (t < 1) requestAnimationFrame(passo);
                };
                requestAnimationFrame(passo);
            }
            if (ganhou) animar(b, [{ transform: "scale(1)" }, { transform: "scale(1.02)" }, { transform: "scale(1)" }], { duration: M.DUR.medio });
        });
        const titulo = $(".enquete-titulo", card);
        if (titulo) {
            titulo.title = dicaEnquete(p);
            $(".rotulo", titulo).textContent = tituloEnquete(p);
        }
    }

    function atualizarPostagem(p) {
        const i = estado.postagens.findIndex(x => x.id === p.id);
        if (i >= 0) estado.postagens[i] = p;
        const antigo = $(`[data-postagem="${p.id}"]`);
        if (!antigo) return;
        const caixa = $("[data-comentarios]", antigo);
        const aberto = caixa && !caixa.hidden ? caixa.innerHTML : null;
        antigo.outerHTML = htmlPostagem(p);
        if (aberto !== null) {
            const novo = $(`[data-postagem="${p.id}"]`);
            const c = $("[data-comentarios]", novo);
            c.innerHTML = aberto; c.hidden = false;
            $("[data-comentar]", novo).setAttribute("aria-expanded", "true");
        }
    }

    $("#feed").addEventListener("click", async e => {
        const curtir = e.target.closest("[data-curtir]");
        const votar = e.target.closest("[data-votar]");
        const comentar = e.target.closest("[data-comentar]");
        const menu = e.target.closest("[data-menu-post]");
        const responder = e.target.closest("[data-responder]");
        const cancelar = e.target.closest("[data-cancelar-resposta]");
        if (curtir) {
            const id = Number(curtir.dataset.curtir);
            try {
                const r = await api(`/api/social/postagens/${id}/curtir/`, json({}));
                const p = estado.postagens.find(x => x.id === id);
                Object.assign(p, { curti: r.curti, curtidas: r.curtidas });
                atualizarPostagem(p);
                const botao = $(`[data-postagem="${id}"] [data-curtir]`);
                if (r.curti) botao.classList.add("pulsar");
                animar($("span", botao), [{ opacity: 0, transform: `translateY(${r.curti ? 8 : -8}px)` }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
            } catch (err) { toast(ehLogin(err) ? MSG_LOGIN : "Não foi possível curtir agora.", "erro"); }
        } else if (votar) {
            const card = votar.closest("[data-postagem]");
            const post = Number(card.dataset.postagem);
            const anterior = estado.postagens.find(x => x.id === post);
            if (anterior && anterior.meu_voto === Number(votar.dataset.votar)) return;
            votar.classList.add("votando");
            try {
                animarVoto(card, await api(`/api/social/postagens/${post}/votar/`, json({ opcao: Number(votar.dataset.votar) })));
            } catch (err) { toast(mensagemErro(err, "Não foi possível registrar o voto."), "erro"); }
            finally { votar.classList.remove("votando"); }
        } else if (comentar) {
            alternarComentarios(Number(comentar.dataset.comentar), comentar);
        } else if (responder) {
            const post = Number(responder.closest("[data-postagem]").dataset.postagem);
            estado.respondendo[post] = { id: Number(responder.dataset.responder), nome: responder.dataset.nome };
            mostrarRespondendo(post);
        } else if (cancelar) {
            const post = Number(cancelar.closest("[data-postagem]").dataset.postagem);
            delete estado.respondendo[post];
            mostrarRespondendo(post);
        } else if (menu) {
            const p = estado.postagens.find(x => x.id === Number(menu.dataset.menuPost));
            const menuEl = $("#menuLinha");
            menuEl.classList.remove("largo");
            menuEl.innerHTML = [
                p.pode_editar && `<button type="button" class="opcao" data-editar-post="${p.id}" role="menuitem"><span>Editar publicação</span></button>`,
                p.pode_excluir && `<button type="button" class="opcao" data-excluir-post="${p.id}" role="menuitem"><span>Excluir publicação</span></button>`,
                p.pode_ocultar && `<button type="button" class="opcao" data-ocultar-post="${p.id}" role="menuitem"><span>Ocultar publicação</span></button>`,
            ].filter(Boolean).join("");
            abrirMenu(menu, menuEl);
            if (menuEl.hidden) return;
            const r = menu.getBoundingClientRect();
            const cabe = r.bottom + 8 + menuEl.offsetHeight < window.innerHeight - 8;
            menuEl.style.top = `${cabe ? r.bottom + 8 : r.top - 8 - menuEl.offsetHeight}px`;
            menuEl.style.left = `${Math.max(8, r.right - menuEl.offsetWidth)}px`;
        }
    });

    // Ações da publicação (menu compartilhado com as tabelas)
    let confirmar = null;   // ação do modal de confirmação
    $("#menuLinha").addEventListener("click", e => {
        const excluir = e.target.closest("[data-excluir-post]");
        const editar = e.target.closest("[data-editar-post]");
        const ocultar = e.target.closest("[data-ocultar-post]");
        if (!excluir && !editar && !ocultar) return;
        e.stopImmediatePropagation();
        fecharMenu();
        if (excluir) {
            const id = Number(excluir.dataset.excluirPost);
            pedirConfirmacao("Excluir publicação",
                "Esta publicação, com as curtidas, os votos e os comentários, será excluída. Esta ação não pode ser desfeita.",
                async () => {
                    await api(`/api/social/postagens/${id}/`, { method: "DELETE", headers: { "X-CSRFToken": csrf() } });
                    toast("Publicação excluída.", "sucesso");
                    const card = $(`[data-postagem="${id}"]`);
                    const recolher = card && expandir(card, card.offsetHeight, 0, { duration: M.DUR.medio, easing: M.CURVA.entrada });
                    if (recolher) { card.classList.add("saindo"); recolher.onfinish = () => { card.remove(); carregarPostagens(); }; }
                    else carregarPostagens();
                });
        } else if (editar) abrirEdicao(Number(editar.dataset.editarPost));
        else ocultarPostagem(Number(ocultar.dataset.ocultarPost));
    }, true);

    function pedirConfirmacao(titulo, texto, acao) {
        $("#confirmarTitulo").textContent = titulo;
        $("#confirmarTexto").textContent = texto;
        confirmar = acao;
        abrirModal("#modalConfirmar");
    }
    $("#confirmarAcao").addEventListener("click", async () => {
        if (!confirmar) return;
        const acao = confirmar;
        const botao = $("#confirmarAcao");
        botao.disabled = true;
        try {
            await acao();
            fecharModais();
            confirmar = null;
        } catch (err) {
            toast(mensagemErro(err, "Não foi possível concluir."), "erro");
        } finally {
            botao.disabled = false;
        }
    });

    // "Editar publicação": edição no próprio cartão (texto/pergunta da enquete e link)
    function abrirEdicao(id) {
        const p = estado.postagens.find(x => x.id === id);
        const card = $(`[data-postagem="${id}"]`);
        if (!p || !card || $(".editar-postagem", card)) return;
        const corpo = $(".postagem-corpo", card);
        $$(".postagem-texto, .postagem-link", corpo).forEach(el => { el.hidden = true; });
        const form = document.createElement("form");
        form.className = "editar-postagem";
        form.innerHTML = `<label class="sr-only" for="editar-texto-${id}">${p.eh_enquete ? "Pergunta da enquete" : "Texto"}</label>
            <textarea id="editar-texto-${id}" maxlength="3000">${esc(p.texto)}</textarea>
            ${p.eh_enquete ? "" : `<label class="sr-only" for="editar-link-${id}">Link</label>
            <input id="editar-link-${id}" type="url" placeholder="Link (opcional)" value="${esc(p.link || "")}" autocomplete="off">`}
            <div class="modal-acoes"><button class="botao botao-secundario" type="button" data-cancelar><span>Cancelar</span></button>
            <button class="botao botao-primario compacto" type="submit"><span>Salvar</span></button></div>`;
        corpo.prepend(form);
        const area = $("textarea", form);
        area.focus(); area.setSelectionRange(area.value.length, area.value.length);
        animar(form, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.rapido });
        $("[data-cancelar]", form).addEventListener("click", () => atualizarPostagem(p));
        form.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); atualizarPostagem(p); } });
        form.addEventListener("submit", async e => {
            e.preventDefault();
            const dados = { texto: area.value.trim() };
            const link = $("input", form);
            if (link) dados.link = link.value.trim() && !/^https?:\/\//i.test(link.value.trim()) ? `https://${link.value.trim()}` : link.value.trim();
            try {
                atualizarPostagem(await api(`/api/social/postagens/${id}/`, json(dados, "PATCH")));
                toast("Publicação editada.", "sucesso");
            } catch (err) { toast(mensagemErro(err, "Não foi possível salvar."), "erro"); }
        });
    }

    // "Ocultar publicação": some só para você
    async function ocultarPostagem(id) {
        try {
            await api(`/api/social/postagens/${id}/ocultar/`, json({}));
        } catch (err) { toast(mensagemErro(err, "Não foi possível ocultar."), "erro"); return; }
        const card = $(`[data-postagem="${id}"]`);
        estado.postagens = estado.postagens.filter(x => x.id !== id);
        const sumir = () => renderizarFeed({ manterRolagem: true });
        if (card && !semMovimento()) {
            card.classList.add("saindo");
            card.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(16px)" }], { duration: M.DUR.rapido, easing: M.CURVA.entrada }).onfinish = sumir;
        } else sumir();
        toast("Publicação ocultada. Ela não aparece mais para você nesta comunidade.", "sucesso");
    }

    // ------------------------------------------------------------------
    // Comentários (com respostas)
    // ------------------------------------------------------------------
    // Altura animada (abrir/fechar), sem depender de altura fixa no CSS
    function expandir(el, de, para, opcoes = {}) {
        if (semMovimento() || !el.animate) return null;
        return el.animate([{ height: `${de}px`, opacity: de ? 1 : 0, overflow: "hidden" }, { height: `${para}px`, opacity: para ? 1 : 0, overflow: "hidden" }],
            { duration: M.DUR.medio, easing: "cubic-bezier(0.22, 1, 0.36, 1)", ...opcoes });
    }
    async function alternarComentarios(id, botao) {
        const caixa = $(`[data-comentarios="${id}"]`);
        if (!caixa.hidden) {
            botao.setAttribute("aria-expanded", "false");
            const a = expandir(caixa, caixa.offsetHeight, 0, { duration: M.DUR.medio });
            if (a) a.onfinish = () => { caixa.hidden = true; }; else caixa.hidden = true;
            return;
        }
        botao.setAttribute("aria-expanded", "true");
        caixa.hidden = false;
        caixa.innerHTML = `<p class="postar-aviso">Carregando comentários…</p>`;
        const inicio = caixa.offsetHeight;
        try {
            renderizarComentarios(id, await api(`/api/social/postagens/${id}/comentarios/`));
            expandir(caixa, Math.min(inicio, 24), caixa.offsetHeight);
            $$(".comentario-fio", caixa).slice(0, 8).forEach((el, i) =>
                animar(el, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: 60 + i * 35 }));
        } catch (_) { caixa.innerHTML = `<p class="postar-aviso">Não foi possível carregar os comentários.</p>`; }
    }
    function htmlComentario(c, raiz) {
        return `<div class="comentario" data-comentario="${c.id}">${avatar(c.autor, true)}
            <div class="corpo"><span class="quem">${esc(c.autor.nome)} <span class="quando">· ${tempo(c.criado_em)}</span>${podeParticipar() ? `<button type="button" class="responder" data-responder="${raiz}" data-nome="${esc(c.autor.nome)}">Responder</button>` : ""}</span>
            <p>${esc(c.texto)}</p></div></div>`;
    }
    function renderizarComentarios(id, d) {
        const caixa = $(`[data-comentarios="${id}"]`);
        caixa.innerHTML = `<p class="comentarios-titulo">Comentários (${doisDigitos(d.total)})</p>`
            + d.comentarios.map(c => `<div class="comentario-fio">${htmlComentario(c, c.id)}
                ${c.respostas.length ? `<div class="respostas">${c.respostas.map(r => htmlComentario(r, c.id)).join("")}</div>` : ""}</div>`).join("")
            + (podeParticipar() ? `<div class="respondendo" data-respondendo hidden></div><form class="form-comentario" data-form-comentario="${id}"><label class="sr-only" for="comentar-${id}">Comentário</label>
                <input id="comentar-${id}" maxlength="3000" placeholder="Escreva um comentário" autocomplete="off">
                <button class="botao botao-primario compacto" type="submit"><span>Enviar</span></button></form>`
                : logado() ? `<p class="postar-aviso">Entre na comunidade para comentar.</p>`
                : `<p class="postar-aviso"><a href="${CFG.login}">Entre com sua conta</a> para comentar.</p>`);
        mostrarRespondendo(id);
    }
    function mostrarRespondendo(post) {
        const caixa = $(`[data-comentarios="${post}"]`);
        const aviso = caixa && $("[data-respondendo]", caixa);
        if (!aviso) return;
        const r = estado.respondendo[post];
        aviso.hidden = !r;
        aviso.innerHTML = r ? `<span>Respondendo a ${esc(r.nome)}</span><button type="button" data-cancelar-resposta>Cancelar</button>` : "";
        const input = $("input", caixa);
        if (input) { input.placeholder = r ? `Responder a ${r.nome}` : "Escreva um comentário"; if (r) input.focus(); }
    }
    $("#feed").addEventListener("submit", async e => {
        const form = e.target.closest("[data-form-comentario]");
        if (!form) return;
        e.preventDefault();
        const id = Number(form.dataset.formComentario);
        const input = $("input", form);
        const texto = input.value.trim();
        if (!texto) return;
        input.disabled = true;
        const corpo = { texto };
        if (estado.respondendo[id]) corpo.resposta_a = estado.respondendo[id].id;
        try {
            const d = await api(`/api/social/postagens/${id}/comentarios/`, json(corpo));
            const antes = new Set($$(`[data-comentarios="${id}"] [data-comentario]`).map(el => el.dataset.comentario));
            delete estado.respondendo[id];
            const p = estado.postagens.find(x => x.id === id);
            p.comentarios = d.total;
            $(`[data-postagem="${id}"] [data-comentar] span`).textContent = doisDigitos(d.total);
            const caixaComentarios = $(`[data-comentarios="${id}"]`);
            const alturaAntes = caixaComentarios.offsetHeight;
            renderizarComentarios(id, d);
            $$("[data-comentario]", caixaComentarios).filter(el => !antes.has(el.dataset.comentario)).forEach(el => {
                animar(el, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
                if (!semMovimento()) { el.classList.add("recem-publicada"); setTimeout(() => el.classList.remove("recem-publicada"), 1700); }
            });
            expandir(caixaComentarios, alturaAntes, caixaComentarios.offsetHeight, { duration: M.DUR.medio });
            const contador = $(`[data-postagem="${id}"] [data-comentar] span`);
            animar(contador, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
            const novo = $(`[data-comentarios="${id}"] input`);
            novo && novo.focus();
        } catch (err) {
            toast(mensagemErro(err, "Não foi possível comentar."), "erro");
            input.disabled = false;
        }
    });
    $("#feed").addEventListener("keydown", e => {
        if (e.key !== "Escape" || !e.target.closest("[data-form-comentario]")) return;
        const post = Number(e.target.closest("[data-postagem]").dataset.postagem);
        if (estado.respondendo[post]) { e.stopPropagation(); delete estado.respondendo[post]; mostrarRespondendo(post); }
    });

    // ------------------------------------------------------------------
    // Membros
    // ------------------------------------------------------------------
    // Ao trocar de comunidade, a lista antiga sai deslizando e a nova entra em cascata
    // (cada membro um pouco depois do anterior). Atualizações da mesma comunidade não animam.
    let membrosDe = null;
    function animarSaidaMembros(lista) {
        const itens = [...lista.children];
        if (!itens.length || U.semMovimento()) return Promise.resolve();
        const animacoes = itens.map((el, i) => animar(el,
            [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-6px)" }],
            { duration: M.DUR.rapido, delay: Math.min(i, 6) * 15, easing: M.CURVA.entrada, fill: "forwards" }));
        return Promise.all(animacoes.map(a => a && a.finished.catch(() => null)));
    }
    function animarEntradaMembros(lista) {
        U.cascata(lista.children);
    }

    async function carregarMembros() {
        const lista = $("#membrosLista");
        const id = estado.atual;
        const trocou = membrosDe !== null && membrosDe !== id;
        const saida = trocou ? animarSaidaMembros(lista) : null;
        try {
            const d = await api(`/api/social/comunidades/${id}/membros/`);
            if (saida) await saida;
            if (id !== estado.atual) return;
            membrosDe = id;
            const c = comunidadeAtual();
            if (c && c.membros !== d.total) { c.membros = d.total; renderizarCartao(); }
            $("#adicionarMembros").hidden = !d.pode_adicionar;
            const pessoa = m => `<div class="membro">${avatar(m)}<div class="textos"><span>${esc(m.nome)}${m.voce ? ` <span class="ponto">·</span> <span class="voce">Você</span>` : ""}</span><span class="papel">${esc(m.papel)}</span></div></div>`;
            const pedidos = (d.pedidos || []).map(m => `<div class="pedido" data-pedido="${m.id}">${pessoa({ ...m, papel: `pediu ${tempo(m.criado_em)}` })}
                <div class="pedido-acoes"><button class="botao botao-primario compacto" type="button" data-responder-pedido="aceitar"><span>Aceitar</span></button>
                <button class="botao" type="button" data-responder-pedido="recusar"><span>Recusar</span></button></div></div>`).join("");
            lista.innerHTML = (pedidos ? `<p class="rotulo">Pedidos para entrar</p>${pedidos}<hr class="divisor">` : "")
                + `<p class="rotulo">Administradores</p>`
                + (d.administradores.length ? d.administradores.map(pessoa).join("") : `<p class="postar-aviso">Os professores que publicarem aqui aparecem nesta lista.</p>`)
                + (d.alunos.length ? `<hr class="divisor"><p class="rotulo">Membros</p>` + d.alunos.map(pessoa).join("") : "");
            if (trocou) animarEntradaMembros(lista);
        } catch (_) {
            if (saida) await saida;
            lista.innerHTML = `<p class="postar-aviso">Não foi possível carregar os membros.</p>`;
        }
    }

    // ------------------------------------------------------------------
    // Campo de mensagem: texto, link, mídia (imagem) e enquete
    // ------------------------------------------------------------------
    const form = $("#formPostar");
    const texto = $("#postarTexto");
    // Publicar, votar, curtir e comentar: só quem está na comunidade (ou a equipe)
    const podeParticipar = () => { const c = comunidadeAtual(); return logado() && Boolean(c && c.pode_participar); };
    function prepararComposer() {
        if (!estado.usuario) return;
        const c = comunidadeAtual();
        const ok = podeParticipar();
        texto.disabled = !ok;
        $("#abrirAnexos").disabled = !ok;
        $$(".postar-aviso, .postar-entrar", form).forEach(el => el.remove());
        if (!logado()) {
            texto.placeholder = "Entre com sua conta para publicar na comunidade";
            form.insertAdjacentHTML("beforeend", `<p class="postar-aviso"><a href="${CFG.login}">Entrar</a> para publicar, curtir, votar e comentar.</p>`);
        } else if (!ok && c) {
            texto.placeholder = "Você ainda não participa desta comunidade";
            form.insertAdjacentHTML("beforeend", `<div class="postar-entrar"><span>${c.pedido ? "Seu pedido para entrar aguarda um administrador." : "Peça para entrar para publicar, votar e comentar."}</span>
                <button class="botao compacto ${c.pedido ? "enviado" : ""}" type="button" data-entrar="${c.id}"><span>${c.pedido ? "Cancelar pedido" : "Pedir para entrar"}</span></button></div>`);
        } else {
            texto.placeholder = "O que está acontecendo?";
        }
        $("#criarComunidade").hidden = !estado.usuario.pode_criar;
        atualizarPublicar();
    }
    const temLink = () => !$("#postarLink").hidden && $("#postarLinkUrl").value.trim();
    function atualizarPublicar() {
        // "Publicar" fica sempre visível para quem pode participar; só habilita com conteúdo
        const pode = podeParticipar();
        const pronto = pode && Boolean(texto.value.trim() || temLink() || estado.imagem);
        $("#publicar").hidden = !pode;
        $("#publicar").disabled = !pronto;
        $("#postarAnexos").hidden = $("#postarLink").hidden && $("#postarMidia").hidden;
    }
    function ajustarAltura() { texto.style.height = "auto"; texto.style.height = `${Math.min(texto.scrollHeight, 200)}px`; }
    texto.addEventListener("input", () => { ajustarAltura(); atualizarPublicar(); });
    form.addEventListener("input", atualizarPublicar);
    // Enter publica; Shift+Enter quebra a linha
    texto.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
    });

    $("#abrirAnexos").addEventListener("click", e => abrirMenu(e.currentTarget, $("#menuAnexos")));
    $("#menuAnexos").addEventListener("click", e => {
        const op = e.target.closest("[data-anexo]");
        if (!op) return;
        fecharMenu();
        if (op.dataset.anexo === "enquete") abrirEnquete();
        else if (op.dataset.anexo === "link") mostrarLink();
        else $("#postarArquivo").click();
    });

    function mostrarLink(foco = true) {
        if ($("#postarLink").hidden) {
            $("#postarLink").hidden = false;
            atualizarPublicar();
            animar($("#postarLink"), [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.rapido });
        }
        if (foco) $("#postarLinkUrl").focus();
    }
    function esconderLink() {
        const caixa = $("#postarLink");
        const fim = () => { caixa.hidden = true; $("#postarLinkUrl").value = ""; atualizarPublicar(); };
        const a = !caixa.hidden && animar(caixa, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(4px)" }], { duration: M.DUR.micro, easing: M.CURVA.entrada, fill: "forwards" });
        if (a) a.onfinish = () => { a.cancel(); fim(); }; else fim();
    }

    let previa = null;
    function definirImagem(arquivo) {
        if (!arquivo) return;
        if (!TIPOS_IMAGEM.includes(arquivo.type)) { toast("Envie uma imagem JPG, PNG, GIF ou WebP.", "erro"); return; }
        if (arquivo.size > MAX_IMAGEM) { toast("A imagem deve ter no máximo 5 MB.", "erro"); return; }
        estado.imagem = arquivo;
        if (previa) URL.revokeObjectURL(previa);
        previa = URL.createObjectURL(arquivo);
        $("#postarMidiaPrevia").src = previa;
        const novo = $("#postarMidia").hidden;
        $("#postarMidia").hidden = false;
        atualizarPublicar();
        if (novo) animar($("#postarMidia"), [{ opacity: 0, transform: "scale(0.97)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.rapido });
        texto.focus();
    }
    function removerImagem() {
        const caixa = $("#postarMidia");
        if (!caixa.hidden && !semMovimento()) {
            const a = animar(caixa, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(0.97)" }], { duration: M.DUR.micro, easing: M.CURVA.entrada, fill: "forwards" });
            if (a) { a.onfinish = () => { a.cancel(); limparImagem(); }; estado.imagem = null; atualizarPublicar(); return; }
        }
        limparImagem();
    }
    function limparImagem() {
        estado.imagem = null;
        if (previa) { URL.revokeObjectURL(previa); previa = null; }
        $("#postarMidiaPrevia").removeAttribute("src");
        $("#postarMidia").hidden = true;
        $("#postarArquivo").value = "";
        atualizarPublicar();
    }
    $("#postarArquivo").addEventListener("change", e => definirImagem(e.target.files[0]));
    $("#alterarMidia").addEventListener("click", () => $("#postarArquivo").click());
    form.addEventListener("click", e => {
        const remover = e.target.closest("[data-remover]");
        if (!remover) return;
        if (remover.dataset.remover === "link") esconderLink(); else removerImagem();
        texto.focus();
    });
    // Colar uma imagem (Ctrl+V) também anexa
    texto.addEventListener("paste", e => {
        const item = [...((e.clipboardData && e.clipboardData.items) || [])].find(i => i.kind === "file" && TIPOS_IMAGEM.includes(i.type));
        if (item) { e.preventDefault(); definirImagem(item.getAsFile()); }
    });

    // Arrastar e soltar: imagem → mídia; link → campo de link; texto → mensagem
    let arrasto = 0;
    const arrastavel = e => podeParticipar() && [...e.dataTransfer.types].some(t => ["text/uri-list", "text/plain", "Files"].includes(t));
    form.addEventListener("dragenter", e => {
        if (!arrastavel(e)) return;
        e.preventDefault();
        if (arrasto++ === 0) {
            form.classList.add("arrastando");
            if (![...e.dataTransfer.types].includes("Files")) mostrarLink(false);
        }
    });
    form.addEventListener("dragover", e => {
        if (!arrastavel(e)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
        $("#postarLink").classList.toggle("soltar", $("#postarLink").contains(e.target));
    });
    form.addEventListener("dragleave", () => {
        if (--arrasto > 0) return;
        arrasto = 0;
        form.classList.remove("arrastando"); $("#postarLink").classList.remove("soltar");
        if (!$("#postarLinkUrl").value.trim() && document.activeElement !== $("#postarLinkUrl")) esconderLink();
    });
    form.addEventListener("drop", e => {
        if (!arrastavel(e)) return;
        e.preventDefault();
        arrasto = 0;
        form.classList.remove("arrastando"); $("#postarLink").classList.remove("soltar");
        const arquivo = [...e.dataTransfer.files].find(f => f.type.startsWith("image/"));
        if (arquivo) {
            if (!$("#postarLinkUrl").value.trim()) esconderLink();
            definirImagem(arquivo);
            return;
        }
        if (e.dataTransfer.files.length) {
            if (!$("#postarLinkUrl").value.trim()) esconderLink();
            toast("Só imagens podem ser anexadas. Para outros arquivos, compartilhe um link (Drive, YouTube…).", "erro");
            return;
        }
        const uri = (e.dataTransfer.getData("text/uri-list") || "").split(/\r?\n/).find(l => l && !l.startsWith("#")) || "";
        const plano = (e.dataTransfer.getData("text/plain") || "").trim();
        const url = uri || (plano.match(/https?:\/\/[^\s<>"]+/i) || [""])[0];
        if (url) {
            $("#postarLinkUrl").value = url.trim();
            mostrarLink(false);
            animar($("#postarLink"), [{ background: "rgba(37, 99, 235, 0.2)" }, { background: "transparent" }], { duration: M.DUR.lento });
            const resto = plano.replace(url, "").trim();
            if (resto && !texto.value.trim()) { texto.value = resto; ajustarAltura(); }
        } else if (plano) {
            texto.value = texto.value ? `${texto.value} ${plano}` : plano;
            ajustarAltura();
            if (!$("#postarLinkUrl").value.trim()) esconderLink();
        }
        texto.focus();
        atualizarPublicar();
    });

    async function publicar(dados, { arquivo = null } = {}) {
        let opcoes;
        if (arquivo) {
            const fd = new FormData();
            Object.entries(dados).forEach(([k, v]) => (Array.isArray(v) ? v.forEach(x => fd.append(k, x)) : fd.append(k, v)));
            fd.append("imagem", arquivo, arquivo.name || "imagem.png");
            opcoes = formulario(fd);
        } else opcoes = json(dados);
        const criada = await api(`/api/social/comunidades/${estado.atual}/postagens/`, opcoes);
        if (criada && criada.id) estado.recemPublicada = criada.id;
        if (estado.ordem !== "recentes") definirOrdem("recentes");
        await Promise.all([carregarPostagens(), carregarMembros()]);
    }

    form.addEventListener("submit", async e => {
        e.preventDefault();
        if ($("#publicar").disabled) return;
        const dados = { texto: texto.value.trim(), canal: estado.canal };
        if (temLink()) {
            const url = $("#postarLinkUrl").value.trim();
            dados.link = /^https?:\/\//i.test(url) ? url : `https://${url}`;
        }
        $("#publicar").disabled = true;
        texto.disabled = true;
        try {
            await publicar(dados, { arquivo: estado.imagem });
            texto.value = "";
            esconderLink();
            removerImagem();
            ajustarAltura();
        } catch (err) {
            toast(mensagemErro(err, "Não foi possível publicar."), "erro");
        } finally {
            texto.disabled = !logado();
            atualizarPublicar();
            texto.focus();
        }
    });

    // Criar enquete (modal)
    function novaResposta(valor = "", animarResposta = false) {
        const caixa = $("#respostasEnquete");
        const n = $$("input", caixa).length;
        if (n >= 6) return null;
        caixa.insertAdjacentHTML("beforeend", `<div class="resposta"><input type="text" maxlength="120" placeholder="Digite a sua resposta" aria-label="Resposta ${n + 1}" value="${esc(valor)}">
            <button class="botao-fechar" type="button" data-remover-resposta aria-label="Remover resposta"><img class="icone" src="${ICONE("fechar")}" alt=""></button></div>`);
        atualizarRespostas();
        const nova = $$(".resposta", caixa).pop();
        if (animarResposta) animar(nova, [{ opacity: 0, height: "0px", transform: "translateY(-6px)" }, { opacity: 1, height: "38px", transform: "none" }], { duration: M.DUR.medio });
        return $("input", nova);
    }
    function atualizarRespostas() {
        const itens = $$("#respostasEnquete .resposta:not(.saindo)");
        itens.forEach((r, i) => { $("[data-remover-resposta]", r).hidden = itens.length <= 2; $("input", r).setAttribute("aria-label", `Resposta ${i + 1}`); });
        $("#adicionarResposta").hidden = itens.length >= 6;
    }
    function abrirEnquete() {
        const f = $("#formEnquete");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        $("#respostasEnquete").innerHTML = "";
        novaResposta(); novaResposta();
        const duracao = $("#enqueteDuracao");
        duracao.value = "24";
        if (!duracao.sincronizar) U.aprimorarSelecao(duracao); else duracao.sincronizar();
        if (texto.value.trim()) f.pergunta.value = texto.value.trim();   // aproveita o que já foi escrito
        abrirModal("#modalEnquete");
    }
    $("#adicionarResposta").addEventListener("click", () => { const i = novaResposta("", true); if (i) i.focus(); });
    $("#respostasEnquete").addEventListener("click", e => {
        const b = e.target.closest("[data-remover-resposta]");
        if (!b) return;
        const linha = b.closest(".resposta");
        linha.classList.add("saindo");
        const fim = () => { linha.remove(); atualizarRespostas(); };
        const a = animar(linha, [{ opacity: 1, height: "38px", marginBottom: "0px" }, { opacity: 0, height: "0px", marginBottom: "-8px" }], { duration: M.DUR.rapido, easing: M.CURVA.entrada, fill: "forwards" });
        if (a) a.onfinish = fim; else fim();
    });
    $("#formEnquete").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const pergunta = f.pergunta.value.trim();
        const opcoes = $$("#respostasEnquete .resposta:not(.saindo) input").map(i => i.value.trim()).filter(Boolean);
        if (!pergunta) { $('[data-erro="texto"]', f).textContent = "Escreva a pergunta."; f.pergunta.focus(); return; }
        if (opcoes.length < 2) {
            $('[data-erro="opcoes"]', f).textContent = "Preencha pelo menos duas respostas.";
            const vazia = $$("#respostasEnquete .resposta:not(.saindo) input").find(i => !i.value.trim());
            if (vazia) { vazia.focus(); animar(vazia, [{ transform: "translateX(0)" }, { transform: "translateX(-6px)" }, { transform: "translateX(6px)" }, { transform: "translateX(0)" }], { duration: M.DUR.medio }); }
            return;
        }
        const botao = $("#publicarEnquete");
        botao.disabled = true;
        try {
            await publicar({ texto: pergunta, opcoes, duracao: Number($("#enqueteDuracao").value), canal: estado.canal });
            fecharModais();
            if (texto.value.trim() === pergunta) { texto.value = ""; ajustarAltura(); atualizarPublicar(); }
            toast("Enquete publicada.", "sucesso");
        } catch (err) {
            const d = err.dados || {};
            if (d.texto) $('[data-erro="texto"]', f).textContent = d.texto.join(" ");
            if (d.opcoes) $('[data-erro="opcoes"]', f).textContent = d.opcoes.join(" ");
            if (!d.texto && !d.opcoes) $('[data-erro="geral"]', f).textContent = mensagemErro(err, "Não foi possível publicar a enquete.");
        } finally {
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // Cartão da comunidade: editar e excluir
    // ------------------------------------------------------------------
    $("#configurarComunidade").addEventListener("click", e => abrirMenu(e.currentTarget, $("#menuComunidade")));
    $("#menuComunidade").addEventListener("click", e => {
        const op = e.target.closest("[data-config]");
        if (!op) return;
        fecharMenu();
        const c = comunidadeAtual();
        if (op.dataset.config === "editar") abrirEdicaoComunidade();
        else pedirConfirmacao("Excluir comunidade",
            `Tem certeza que deseja excluir a comunidade de ${c.nome}? Esta ação não pode ser desfeita.`,
            async () => {
                await api(`/api/social/comunidades/${c.id}/`, { method: "DELETE", headers: { "X-CSRFToken": csrf() } });
                estado.comunidades = estado.comunidades.filter(x => x.id !== c.id);
                estado.atual = null;
                toast(`Comunidade “${c.nome}” excluída.`, "sucesso");
                history.replaceState(null, "", "#social");
                abrir([]);
            });
    });

    // Editar comunidade (protótipo): ícone, nome, descrição e "Gerenciar membros (n)". Aparecem todos os
    // membros menos os administradores, com pesquisa; o modal mostra os 3 primeiros e "Ver tudo (mais n)" abre a
    // lista completa por cima, em ordem alfabética com as iniciais. "Remover" só marca a pessoa ("Desfazer"
    // volta atrás); a saída acontece ao salvar e "Cancelar" desfaz tudo. Um aluno do curso que sai volta pelo
    // "Adicionar membros".
    const edicao = { icone: null, urls: [], remover: new Set(), membros: [] };
    const VISIVEIS = 3;
    const sobreposicao = () => `<span class="enviar-sobreposicao"><img class="icone" src="${ICONE("midia")}" alt=""><span>Enviar</span></span>`;
    const chaveRemocao = r => (r.estudante ? `estudante:${r.estudante}` : `conta:${r.conta}`);
    const semAcento = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const filtrarGerenciar = termo => {
        const t = semAcento(termo.trim());
        return edicao.membros.filter(m => !t || semAcento(`${m.nome} ${m.papel}`).includes(t));
    };
    function linhaGerenciar(m) {
        const chave = chaveRemocao(m.removivel);
        const marcado = edicao.remover.has(chave);
        return `<div class="gerenciar-linha ${marcado ? "removido" : ""}" data-chave="${esc(chave)}">
            <div class="membro">${avatar(m)}<div class="textos"><span>${esc(m.nome)}</span><span class="papel">${esc(m.papel)}</span></div></div>
            <button class="botao" type="button" data-alternar-remocao aria-pressed="${marcado}"><span>${marcado ? "Desfazer" : "Remover"}</span></button></div>`;
    }
    function renderizarGerenciar() {
        const lista = filtrarGerenciar($("#buscaGerenciar").value);
        $("#gerenciarMembrosRotulo").textContent = `Gerenciar membros (${edicao.membros.length})`;
        $("#gerenciarMembros").innerHTML = lista.length ? lista.slice(0, VISIVEIS).map(linhaGerenciar).join("")
            : `<p class="vazio">${edicao.membros.length ? "Nenhum membro encontrado." : "Ainda não há membros além dos administradores."}</p>`;
        const resto = lista.length - VISIVEIS;
        $("#verTodosMembros").hidden = resto <= 0;
        $("#verTodosMembros span").textContent = `Ver tudo (mais ${resto})`;
    }
    function renderizarGerenciarTodos() {
        const lista = filtrarGerenciar($("#buscaGerenciarTodos").value);
        $("#gerenciarTodosTitulo").textContent = `Gerenciar membros (${edicao.membros.length})`;
        let letra = "";
        $("#gerenciarTodos").innerHTML = lista.length ? lista.map(m => {
            const inicial = semAcento(m.nome).charAt(0).toUpperCase() || "#";
            const cabecalho = inicial !== letra ? `<p class="letra">${esc(inicial)}</p>` : "";
            letra = inicial;
            return cabecalho + linhaGerenciar(m);
        }).join("") : `<p class="vazio">Nenhum membro encontrado.</p>`;
    }
    async function carregarGerenciarMembros(c) {
        edicao.membros = [];
        $("#gerenciarMembrosRotulo").textContent = "Gerenciar membros";
        $("#gerenciarMembros").innerHTML = `<p class="vazio">Carregando membros…</p>`;
        $("#verTodosMembros").hidden = true;
        try {
            const d = await api(`/api/social/comunidades/${c.id}/membros/`);
            edicao.membros = (d.alunos || []).filter(m => m.removivel)
                .sort((x, y) => semAcento(x.nome).localeCompare(semAcento(y.nome), "pt-BR"));
            renderizarGerenciar();
        } catch (err) {
            $("#gerenciarMembros").innerHTML = `<p class="vazio">${esc(mensagemErro(err, "Não foi possível carregar os membros."))}</p>`;
        }
    }
    // Marcar/desmarcar vale nas duas listas (as linhas das duas são redesenhadas)
    [$("#gerenciarMembros"), $("#gerenciarTodos")].forEach(caixa => caixa.addEventListener("click", e => {
        const b = e.target.closest("[data-alternar-remocao]");
        if (!b) return;
        const chave = b.closest("[data-chave]").dataset.chave;
        if (edicao.remover.has(chave)) edicao.remover.delete(chave); else edicao.remover.add(chave);
        renderizarGerenciar();
        if (!$("#modalGerenciarMembros").hidden) renderizarGerenciarTodos();
        const novo = $(`[data-chave="${CSS.escape(chave)}"] [data-alternar-remocao]`, caixa);
        if (novo) novo.focus();
    }));
    $("#buscaGerenciar").addEventListener("input", renderizarGerenciar);
    $("#buscaGerenciarTodos").addEventListener("input", renderizarGerenciarTodos);
    // "Ver tudo" abre por cima do Editar comunidade; o X, o Esc e o clique fora voltam para ele
    const subGerenciar = $("#modalGerenciarMembros");
    $("#verTodosMembros").addEventListener("click", () => {
        $("#buscaGerenciarTodos").value = $("#buscaGerenciar").value;
        renderizarGerenciarTodos();
        subGerenciar.hidden = false;
        animar(subGerenciar, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.rapido });
        animar($(".modal", subGerenciar), [{ opacity: 0, transform: "translateY(10px) scale(0.96)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        $("#buscaGerenciarTodos").focus();
    });
    function fecharGerenciarTodos() {
        subGerenciar.hidden = true;
        renderizarGerenciar();
        $("#verTodosMembros").focus();
    }
    document.addEventListener("click", e => {
        if (subGerenciar.hidden) return;
        if (e.target === subGerenciar || e.target.closest("[data-fechar-gerenciar]")) { e.stopPropagation(); fecharGerenciarTodos(); }
    }, true);
    window.addEventListener("keydown", e => {
        if (e.key === "Escape" && !subGerenciar.hidden && !$(".menu:not([hidden])")) { e.stopPropagation(); fecharGerenciarTodos(); }
    }, true);
    function abrirEdicaoComunidade() {
        const c = comunidadeAtual();
        if (!c || !c.pode_gerenciar) return;
        const f = $("#formEditarComunidade");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        edicao.icone = null;
        edicao.remover.clear();
        $("#buscaGerenciar").value = "";
        subGerenciar.hidden = true;
        edicao.urls.forEach(u => URL.revokeObjectURL(u)); edicao.urls = [];
        f.nome.value = c.nome;
        f.descricao.value = c.descricao || "";
        $("#editarIcone").innerHTML = iconeComunidade(c) + sobreposicao();
        $("#editarIcone").className = `icone-comunidade grande enviar-imagem ${classeCor(c)}`;
        carregarGerenciarMembros(c);
        abrirModal("#modalEditarComunidade");
    }
    $("#editarIcone").addEventListener("click", () => $("#arquivoIcone").click());
    $("#arquivoIcone").addEventListener("change", e => {
        const arquivo = e.target.files[0];
        e.target.value = "";
        if (!arquivo) return;
        if (!TIPOS_IMAGEM.includes(arquivo.type)) { toast("Envie uma imagem JPG, PNG, GIF ou WebP.", "erro"); return; }
        if (arquivo.size > MAX_IMAGEM) { toast("A imagem deve ter no máximo 5 MB.", "erro"); return; }
        edicao.icone = arquivo;
        const url = URL.createObjectURL(arquivo);
        edicao.urls.push(url);
        $("#editarIcone").innerHTML = `<img class="foto" src="${url}" alt="">` + sobreposicao();
    });
    $("#formEditarComunidade").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        const c = comunidadeAtual();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const nome = f.nome.value.trim();
        if (!nome) { $('[data-erro="nome"]', f).textContent = "Informe o nome da comunidade."; return; }
        const fd = new FormData();
        fd.append("nome", nome);
        fd.append("descricao", f.descricao.value.trim());
        if (edicao.icone) fd.append("icone", edicao.icone);
        const botao = $("#salvarEdicaoComunidade");
        botao.disabled = true;
        try {
            const nova = await api(`/api/social/comunidades/${c.id}/`, formulario(fd, "PATCH"));
            let removidos = 0;
            for (const chave of edicao.remover) {
                const [tipo, id] = chave.split(":");
                await api(`/api/social/comunidades/${c.id}/membros/`, json({ [tipo]: Number(id) }, "DELETE"));
                removidos += 1;
            }
            edicao.remover.clear();
            if (removidos) {
                await carregarComunidades(true);
                carregarMembros();
            }
            atualizarComunidade(removidos ? (comunidadeAtual() || nova) : nova);
            renderizarComunidades();
            fecharModais();
            toast(removidos ? `Comunidade atualizada. ${removidos} membro${removidos === 1 ? " removido" : "s removidos"}.` : "Comunidade atualizada.", "sucesso");
        } catch (err) {
            const d = err.dados || {};
            if (d.nome) $('[data-erro="nome"]', f).textContent = d.nome.join(" ");
            else $('[data-erro="geral"]', f).textContent = mensagemErro(err, "Não foi possível salvar.");
        } finally {
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // Painel lateral: comunidades e "Criar comunidade"
    // ------------------------------------------------------------------
    $("#listaComunidades").addEventListener("click", e => {
        const a = e.target.closest("[data-comunidade]");
        if (!a) return;
        e.preventDefault();
        // Vindo do Fórum, Turmas ou Avisos: troca de seção pelo endereço
        if (!location.hash.startsWith("#social")) { location.hash = `social/${a.dataset.comunidade}`; return; }
        if (location.hash !== "#social") history.replaceState(null, "", "#social");
        selecionar(Number(a.dataset.comunidade));
    });
    $("#criarComunidade").addEventListener("click", e => {
        e.preventDefault();
        const f = $("#formComunidade");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const sel = $("#comunidadeCurso");
        const cursos = U.estado.cursos || [];
        sel.innerHTML = `<option value="">Nenhum (só administradores)</option>` + cursos.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
        if (!sel.sincronizar) U.aprimorarSelecao(sel); else sel.sincronizar();
        abrirModal("#modalComunidade");
    });
    $("#formComunidade").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = { nome: f.nome.value.trim(), descricao: f.descricao.value.trim(), curso: $("#comunidadeCurso").value };
        if (!corpo.nome) { $('[data-erro="nome"]', f).textContent = "Informe o nome da comunidade."; return; }
        const botao = $("#salvarComunidade");
        botao.disabled = true;
        try {
            const nova = await api("/api/social/comunidades/", json(corpo));
            fecharModais();
            const d = await api("/api/social/comunidades/");
            estado.comunidades = d.comunidades;
            selecionar(nova.id);
            toast(`Comunidade “${nova.nome}” criada.`, "sucesso");
        } catch (err) {
            if (ehLogin(err)) $('[data-erro="geral"]', f).textContent = "Só professores e a equipe (staff) podem criar comunidades.";
            else if (err.dados && err.dados.nome) $('[data-erro="nome"]', f).textContent = err.dados.nome.join(" ");
            else $('[data-erro="geral"]', f).textContent = "Não foi possível criar a comunidade.";
        } finally {
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // "Adicionar membros": alunos cadastrados que ainda não participam
    // ------------------------------------------------------------------
    const escolhidosMembros = new Set();
    let buscaMembrosTimer = null;
    async function carregarCandidatos() {
        const lista = $("#listaCandidatos");
        const busca = $("#buscaMembros").value.trim();
        try {
            const d = await api(`/api/social/comunidades/${estado.atual}/candidatos/?${new URLSearchParams({ busca })}`);
            lista.innerHTML = d.alunos.length ? d.alunos.map(a => `
                <label class="item-aluno">
                    <span>
                        <input type="checkbox" class="caixa" data-membro="${a.id}" ${escolhidosMembros.has(a.id) ? "checked" : ""}>
                        <span class="avatar-aluno" aria-hidden="true">${esc(a.iniciais)}</span>
                        <span class="aluno-textos"><span class="aluno-nome-texto">${esc(a.nome)}</span><span class="aluno-ra">${esc(a.matricula)} · ${esc(a.curso)}</span></span>
                    </span>
                </label>`).join("")
                : `<p class="vazio">${!d.banco ? "Cadastre alunos no banco de dados (Alunos → Novo aluno) para adicioná-los a uma comunidade."
                    : busca ? `Nenhum aluno encontrado para “${esc(busca)}”.` : "Todos os alunos cadastrados já participam desta comunidade."}</p>`;
        } catch (err) {
            lista.innerHTML = `<p class="vazio">${ehLogin(err) ? "Só os administradores da comunidade e a equipe podem adicionar membros." : "Não foi possível carregar os alunos."}</p>`;
        }
    }
    function atualizarSalvarMembros() {
        const n = escolhidosMembros.size;
        $("#salvarMembros").disabled = !n;
        $("#salvarMembros span").textContent = n ? `Adicionar (${n})` : "Adicionar";
    }
    $("#adicionarMembros").addEventListener("click", () => {
        escolhidosMembros.clear();
        $("#formMembros").reset();
        $('#formMembros [data-erro="geral"]').textContent = "";
        $("#membrosModalTitulo").textContent = `Adicionar membros · ${comunidadeAtual().nome}`;
        $("#listaCandidatos").innerHTML = `<p class="vazio">Carregando alunos…</p>`;
        atualizarSalvarMembros();
        abrirModal("#modalMembros");
        carregarCandidatos();
    });
    $("#buscaMembros").addEventListener("input", () => { clearTimeout(buscaMembrosTimer); buscaMembrosTimer = setTimeout(carregarCandidatos, 200); });
    $("#buscaMembros").addEventListener("keydown", e => { if (e.key === "Enter") e.preventDefault(); });
    $("#listaCandidatos").addEventListener("change", e => {
        const c = e.target.closest("[data-membro]");
        if (!c) return;
        const id = Number(c.dataset.membro);
        if (c.checked) escolhidosMembros.add(id); else escolhidosMembros.delete(id);
        atualizarSalvarMembros();
    });
    $("#formMembros").addEventListener("submit", async e => {
        e.preventDefault();
        if (!escolhidosMembros.size) return;
        const botao = $("#salvarMembros");
        botao.disabled = true;
        try {
            const d = await api(`/api/social/comunidades/${estado.atual}/membros/`, json({ estudantes: [...escolhidosMembros] }));
            fecharModais();
            toast(d.adicionados === 1 ? "1 aluno adicionado à comunidade." : `${d.adicionados} alunos adicionados à comunidade.`, "sucesso");
            carregarMembros();
        } catch (err) {
            $('#formMembros [data-erro="geral"]').textContent = ehLogin(err)
                ? "Só os administradores da comunidade e a equipe podem adicionar membros." : "Não foi possível adicionar os alunos.";
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // Pedidos para entrar (cartão de membros)
    // ------------------------------------------------------------------
    $("#membrosLista").addEventListener("click", async e => {
        const b = e.target.closest("[data-responder-pedido]");
        if (!b) return;
        const linha = b.closest("[data-pedido]");
        $$("button", linha).forEach(x => { x.disabled = true; });
        const acao = b.dataset.responderPedido;
        try {
            await api(`/api/social/comunidades/${estado.atual}/pedidos/${linha.dataset.pedido}/`, json({ acao }));
            const nome = $(".membro .textos > span", linha).textContent;
            toast(acao === "aceitar" ? `${nome} agora participa da comunidade.` : `Pedido de ${nome} recusado.`, "sucesso");
            const sair = animar(linha, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(12px)" }], { duration: M.DUR.rapido, easing: M.CURVA.entrada, fill: "forwards" });
            const recarregar = () => { carregarMembros(); carregarComunidades(true).then(() => { renderizarCartao(); }); };
            if (sair) sair.onfinish = recarregar; else recarregar();
        } catch (err) {
            toast(mensagemErro(err, "Não foi possível responder o pedido."), "erro");
            $$("button", linha).forEach(x => { x.disabled = false; });
        }
    });

    // "Pedir para entrar" / "Cancelar pedido" (campo de mensagem da comunidade)
    async function alternarEntrada(id, botao) {
        if (!logado()) { toast(MSG_LOGIN); return; }
        const c = estado.comunidades.find(x => x.id === id);
        if (!c || c.membro) { location.hash = `social/${id}`; return; }
        if (botao) botao.disabled = true;
        try {
            const nova = await api(`/api/social/comunidades/${id}/entrar/`, c.pedido ? { method: "DELETE", headers: { "X-CSRFToken": csrf() } } : json({}));
            Object.assign(c, nova);
            if (nova.membro) toast(`Você entrou na comunidade ${c.nome}.`, "sucesso");
            else toast(nova.pedido ? "Pedido enviado. Um administrador da comunidade vai responder." : "Pedido cancelado.", nova.pedido ? "sucesso" : "info");
            renderizarComunidades();
            if (c.id === estado.atual) renderizarCartao();
        } catch (err) {
            toast(mensagemErro(err, "Não foi possível enviar o pedido."), "erro");
        } finally {
            if (botao && botao.isConnected) botao.disabled = false;
        }
    }
    form.addEventListener("click", e => {
        const b = e.target.closest("[data-entrar]");
        if (b) alternarEntrada(Number(b.dataset.entrar), b);
    });

    // Fórum, Turmas e Avisos também mostram a lista de comunidades no painel do Social
    async function listar() {
        if (await carregarComunidades()) renderizarComunidades();
    }
    window.SIMPA_SOCIAL = { abrir, buscar, listar };
    U.confirmar = pedirConfirmacao;  // usado também pelo Atlas
    if (location.hash.startsWith("#social")) abrir(location.hash.slice(1).split("/").slice(1));
    else if (/^#(duvidas|turmas|avisos)\b/.test(location.hash)) listar();
})();

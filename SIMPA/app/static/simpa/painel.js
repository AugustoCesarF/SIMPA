/* SIMPA — Painel: telas Dashboard, Alunos e Intervenções (protótipo do Figma). */
(function () {
    "use strict";

    // ------------------------------------------------------------------
    // Tokens e utilidades
    // ------------------------------------------------------------------
    const COR = {
        azul: "#2563EB", vermelho: "#EB2528", roxo: "#6366F1",
        cinzaClaro: "#8E9193", cinzaEscuro: "#2D3133", grafite: "#1E2123", branco: "#F8FAFC", noite: "#191C1E",
    };
    // Ordem fixa das séries por curso; do 4º curso em diante agrupa em "Outros".
    const PALETA_CURSOS = [COR.azul, COR.vermelho, COR.roxo];
    const COR_STATUS = { "Regular": COR.azul, "Atenção": COR.roxo, "Crítico": COR.vermelho, "Sem dados": COR.cinzaClaro };
    const CLASSE_STATUS = { "Regular": "azul", "Atenção": "roxo", "Crítico": "vermelho", "Sem dados": "neutro" };
    const ORDEM_STATUS = ["Regular", "Atenção", "Crítico", "Sem dados"];
    const SVG_NS = "http://www.w3.org/2000/svg";

    const METRICAS = {
        media: { rotulo: "Nota", rotuloCurto: "Média", dominio: [0, 10], ticks: [0, 2, 4, 6, 8, 10], fmt: v => v.toFixed(1), unidade: 1, faixa: "1,0 ponto" },
        frequencia: { rotulo: "Frequência", rotuloCurto: "Frequência", dominio: [0, 100], ticks: [0, 20, 40, 60, 80, 100], fmt: v => `${Math.round(v)}%`, unidade: 10, faixa: "10 p.p." },
        risco: { rotulo: "Risco", rotuloCurto: "Risco", dominio: [0, 100], ticks: [0, 20, 40, 60, 80, 100], fmt: v => `${Math.round(v)}%`, unidade: 10, faixa: "10 p.p." },
    };

    const $ = (sel, raiz = document) => raiz.querySelector(sel);
    const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));
    const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const num = (v, casas = 1) => (v === null || v === undefined) ? "—" : Number(v).toFixed(casas);
    const sinal = (v, casas) => (v > 0 ? "+" : v < 0 ? "−" : "±") + Math.abs(v).toFixed(casas);

    function el(tag, attrs = {}, pai) {
        const n = document.createElementNS(SVG_NS, tag);
        for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
        if (pai) pai.appendChild(n);
        return n;
    }

    // ------------------------------------------------------------------
    // Movimento: tudo vem de movimento.js (mesmas durações e curvas em todos os módulos).
    // ------------------------------------------------------------------
    const M = window.SIMPA_MOV;
    const { animar, cascata, cascataNovos, interpolar, mostrar, ocultar, semMovimento } = M;
    const QUADROS_MENU = [{ opacity: 0, transform: "translateY(-6px) scale(0.98)" }, { opacity: 1, transform: "none" }];
    const QUADROS_MENU_SAIDA = [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-4px) scale(0.98)" }];

    // Mensagens de registro: selo de status (Azul = concluído, Vermelho = erro, Cinza-claro = aviso),
    // texto e "Fechar"; somem sozinhas depois de alguns segundos (pausa com o mouse em cima)
    const SELOS_TOAST = {
        sucesso: '<path d="M13.333 4 6 11.333 2.667 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
        erro: '<path d="M8 3.5v5.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="8" cy="12.25" r="1.15" fill="currentColor"/>',
        info: '<path d="M8 7v5.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="8" cy="3.75" r="1.15" fill="currentColor"/>',
    };
    const ICONES_TOAST = (document.querySelector('link[rel="stylesheet"][href*="painel.css"]') || { getAttribute: () => "" }).getAttribute("href").replace(/painel\.css.*$/, "icons/");
    function toast(msg, tipo = "info") {
        if (!SELOS_TOAST[tipo]) tipo = "info";
        const t = document.createElement("div");
        t.className = `toast ${tipo}`;
        t.setAttribute("role", tipo === "erro" ? "alert" : "status");
        t.innerHTML = `<span class="toast-selo" aria-hidden="true"><svg viewBox="0 0 16 16" fill="none">${SELOS_TOAST[tipo]}</svg></span>
            <span class="toast-texto"></span>
            <button class="botao-fechar" type="button" aria-label="Fechar mensagem"><img class="icone" src="${ICONES_TOAST}fechar.svg" alt=""></button>`;
        $(".toast-texto", t).textContent = msg;
        $("#toasts").appendChild(t);
        animar(t, [{ opacity: 0, transform: "translateY(12px) scale(0.98)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        let restante = tipo === "erro" ? 6000 : 4000, inicio = Date.now(), timer = null;
        const fechar = () => {
            clearTimeout(timer);
            if (t._fechando) return;
            t._fechando = true;
            const saida = animar(t, [{ opacity: 1 }, { opacity: 0, transform: "translateX(16px)" }], { duration: M.DUR.rapido, easing: M.CURVA.entrada, fill: "forwards" });
            saida ? (saida.onfinish = () => t.remove()) : t.remove();
        };
        const agendar = () => { inicio = Date.now(); timer = setTimeout(fechar, restante); };
        t.addEventListener("mouseenter", () => { clearTimeout(timer); restante -= Date.now() - inicio; });
        t.addEventListener("mouseleave", () => { restante = Math.max(restante, 1500); agendar(); });
        $(".botao-fechar", t).addEventListener("click", fechar);
        agendar();
    }

    async function api(url, opcoes = {}) {
        const resp = await fetch(url, { credentials: "same-origin", ...opcoes });
        let dados = null;
        try { dados = await resp.json(); } catch (_) { /* sem corpo */ }
        if (!resp.ok) {
            const erro = new Error(`HTTP ${resp.status}`);
            erro.status = resp.status;
            erro.dados = dados;
            throw erro;
        }
        return dados;
    }

    function csrf() {
        const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (m) return decodeURIComponent(m[1]);
        const inp = $('input[name="csrfmiddlewaretoken"]');
        return inp ? inp.value : "";
    }

    function gerarCSV(linhas) {
        const csv = "\ufeff" + linhas.map(l => l.map(c => {
            const s = String(c ?? "");
            return /[";\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
        }).join(";")).join("\r\n");
        return new Blob([csv], { type: "text/csv;charset=utf-8" });
    }

    // Pasta escolhida no campo "Caminho" do modal Exportar (File System Access API,
    // disponível no Chrome/Edge). Sem ela, o arquivo vai para os Downloads do navegador.
    let pastaExportacao = null;
    async function salvarArquivo(blob, nome) {
        if (pastaExportacao) {
            const arquivo = await pastaExportacao.getFileHandle(nome, { create: true });
            const escrita = await arquivo.createWritable();
            await escrita.write(blob);
            await escrita.close();
            return `${pastaExportacao.name}/${nome}`;
        }
        const url = URL.createObjectURL(blob);
        const a = Object.assign(document.createElement("a"), { href: url, download: nome });
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        return `Downloads/${nome}`;
    }

    const scriptsCarregados = {};
    function carregarScript(url) {
        if (!scriptsCarregados[url]) {
            scriptsCarregados[url] = new Promise((ok, falha) => {
                const s = Object.assign(document.createElement("script"), { src: url, onload: ok, onerror: falha });
                document.head.appendChild(s);
            });
        }
        return scriptsCarregados[url];
    }

    // ------------------------------------------------------------------
    // Estado
    // ------------------------------------------------------------------
    const estado = {
        secao: "dashboard",
        curso: "",               // filtro compartilhado entre Dashboard e Alunos
        cursos: [],
        fonte: "banco",
        resumo: null,
        busca: "",
        status: "",
        ordenar: "-risco",
        lista: null,
        selecionados: new Map(), // id -> linha
    };

    function corCurso(curso) {
        const ordenados = [...estado.cursos].sort((a, b) => b.localeCompare(a, "pt-BR"));
        const i = ordenados.indexOf(curso);
        return i >= 0 && i < PALETA_CURSOS.length ? PALETA_CURSOS[i] : COR.cinzaClaro;
    }
    function serieDoCurso(curso) {
        const ordenados = [...estado.cursos].sort((a, b) => b.localeCompare(a, "pt-BR"));
        const i = ordenados.indexOf(curso);
        return i >= 0 && i < PALETA_CURSOS.length ? curso : "Outros cursos";
    }
    function seriesCursos(alunos) {
        const mapa = new Map();
        for (const a of alunos) {
            const s = serieDoCurso(a.curso);
            if (!mapa.has(s)) mapa.set(s, []);
            mapa.get(s).push(a);
        }
        const ordem = [...estado.cursos].sort((a, b) => b.localeCompare(a, "pt-BR"));
        return [...mapa.entries()]
            .sort((x, y) => (ordem.indexOf(x[0]) + 99) % 99 - (ordem.indexOf(y[0]) + 99) % 99)
            .map(([nome, itens]) => ({ nome, itens, cor: nome === "Outros cursos" ? COR.cinzaClaro : corCurso(nome) }));
    }

    // ------------------------------------------------------------------
    // Navegação entre seções
    // ------------------------------------------------------------------
    // Módulos do trilho: Início (Dashboard, Alunos e Intervenções no painel lateral),
    // Social (comunidades) e Mapa. O endereço pode trazer detalhes: #social/<comunidade>/<publicação>.
    const USUARIO = window.SIMPA_USUARIO || { eh_admin: true, eh_professor: false, eh_equipe: true, eh_aluno: false };
    const SECAO_PADRAO = USUARIO.eh_aluno ? "meu-painel" : "dashboard";
    const SECOES = ["meu-painel", "dashboard", "alunos", "intervencoes", "turmas", "avisos", "social", "duvidas", "atlas", "mapa"];
        let ultimaSecaoInicio = SECAO_PADRAO;
    function irPara(endereco) {
        const [inicio, ...detalhes] = String(endereco || "").split("/");
        let secao = inicio;
        if (secao === "gps") secao = "mapa";  // endereço antigo
        if (secao === "explorar") {  // o Explorar comunidades saiu do sistema: endereços antigos vão para o Social
            secao = "social";
            history.replaceState(null, "", "#social");
        }
        if (!SECOES.includes(secao)) secao = SECAO_PADRAO;
        if (USUARIO.eh_aluno && ["dashboard", "alunos", "intervencoes", "avisos"].includes(secao)) {
            secao = "meu-painel";
        }
        estado.secao = secao;
        // Fórum (dúvidas), Turmas e Avisos ficam no painel do Social, como no protótipo
        const modulo = ["mapa", "atlas"].includes(secao) ? secao : ["social", "duvidas", "turmas", "avisos"].includes(secao) ? "social" : "inicio";
        if (modulo === "inicio") ultimaSecaoInicio = secao;
        $$(".trilho-item[data-modulo]").forEach(item => {
            const ativo = item.dataset.modulo === modulo;
            item.classList.toggle("ativo", ativo);
            item.toggleAttribute("aria-current", ativo);
            const img = $("img[data-icone]", item);
            if (img) img.src = ativo ? img.dataset.iconeAtivo : img.dataset.icone;
        });
        // Cada módulo mostra o seu painel lateral; no Mapa ele fica vazio e o cabeçalho não tem a pesquisa
        $("#app").dataset.modulo = modulo;
        $("#app").dataset.secao = secao;
        $("#app").classList.toggle("modulo-mapa", modulo === "mapa");
        $("#app").classList.toggle("modulo-atlas", modulo === "atlas");
        $$("[data-secao-conteudo]").forEach(s => {
            const visivel = s.dataset.secaoConteudo === secao;
            if (visivel && s.hidden) animar(s, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
            s.hidden = !visivel;
        });
        $$('.painel-nav[data-nav="inicio"] a, .painel-nav[data-nav="social"] a[data-secao]').forEach(a => {
            const ativo = a.dataset.secao === secao;
            a.classList.toggle("ativo", ativo);
            a.toggleAttribute("aria-current", ativo);
            const img = $("img", a);
            if (img && img.dataset.icone) img.src = ativo ? img.dataset.iconeAtivo : img.dataset.icone;
        });
        document.title = `SIMPA — ${{"meu-painel": "Meu desempenho", dashboard: "Dashboard", alunos: "Alunos", intervencoes: "Intervenções", turmas: "Turmas", avisos: "Avisos", social: "Comunidades", duvidas: "Fórum", atlas: "Atlas", mapa: "Mapa do campus" }[secao]}`;
        if (secao === "dashboard" && USUARIO.eh_equipe) desenharGraficos(true);
        if (secao === "alunos" && USUARIO.eh_equipe && !estado.lista) carregarAlunos();
        if (secao === "intervencoes" && USUARIO.eh_equipe) carregarIntervencoes();
        if (secao === "mapa" && window.SIMPA_GPS) window.SIMPA_GPS.abrir();
        if (secao === "social" && window.SIMPA_SOCIAL) window.SIMPA_SOCIAL.abrir(detalhes);
        if (["duvidas", "turmas", "avisos"].includes(secao) && window.SIMPA_SOCIAL) window.SIMPA_SOCIAL.listar();
        if (secao === "atlas" && window.SIMPA_ATLAS) window.SIMPA_ATLAS.abrir(detalhes);
        if (window.SIMPA_EXTRAS) window.SIMPA_EXTRAS.abrir(secao, detalhes);
    }
    window.addEventListener("hashchange", () => irPara(location.hash.slice(1)));
    // "Início" no trilho volta para a última tela aberta do Início
    $('.trilho-item[data-modulo="inicio"]').addEventListener("click", e => {
        e.preventDefault();
        location.hash = ultimaSecaoInicio;
    });

    $("#recolherPainel").addEventListener("click", () => alternarPainel(true));
    $("#expandirPainel").addEventListener("click", () => alternarPainel(false));
    function alternarPainel(recolher) {
        $("#app").classList.toggle("painel-recolhido", recolher);
        $("#expandirPainel").hidden = !recolher;
        try { localStorage.setItem("simpa.painelRecolhido", recolher ? "1" : "0"); } catch (_) { /* indisponível */ }
        if (semMovimento()) requestAnimationFrame(() => desenharGraficos());
        else setTimeout(() => desenharGraficos(), 280);
    }

    $$("[data-em-breve]").forEach(b => b.addEventListener("click", () =>
        toast(`O módulo ${b.dataset.emBreve} ainda está em desenvolvimento.`)));

    // ------------------------------------------------------------------
    // Menus suspensos
    // ------------------------------------------------------------------
    let menuAberto = null;
    function trocarIcones(botao, ativo) {
        $$("img[data-icone-ativo]", botao).forEach(img => {
            if (!img.dataset.iconePadrao) img.dataset.iconePadrao = img.getAttribute("src");
            img.src = ativo ? img.dataset.iconeAtivo : img.dataset.iconePadrao;
        });
    }
    function abrirMenu(botao, menu) {
        if (menuAberto && menuAberto.menu === menu) { fecharMenu(); return; }
        fecharMenu();
        mostrar(menu, QUADROS_MENU);
        botao.setAttribute("aria-expanded", "true");
        if (botao.matches(".botao, .variavel")) botao.classList.add("ativo");
        trocarIcones(botao, true);
        menuAberto = { botao, menu };
    }
    function fecharMenu() {
        if (!menuAberto) return;
        const { botao, menu } = menuAberto;
        ocultar(menu, QUADROS_MENU_SAIDA);
        botao.setAttribute("aria-expanded", "false");
        botao.classList.remove("ativo");
        trocarIcones(botao, false);
        menuAberto = null;
    }

    // Componente "Variável": o <select> oculto guarda o valor e o JS desenha
    // o botão e a lista de opções do protótipo.
    const ICONES = $('link[rel="stylesheet"][href*="painel.css"]').getAttribute("href").replace(/painel\.css.*$/, "icons/");
    function aprimorarSelecao(select) {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "variavel";
        botao.setAttribute("aria-haspopup", "listbox");
        botao.setAttribute("aria-expanded", "false");
        botao.innerHTML = `<span></span><img class="icone" alt="" src="${ICONES}baixo.svg" data-icone-ativo="${ICONES}baixo-ativo.svg">`;
        const lista = document.createElement("div");
        lista.className = "opcoes";
        lista.setAttribute("role", "listbox");
        lista.hidden = true;
        select.after(botao, lista);
        const rotulo = select.closest("label");
        if (rotulo) {
            const texto = $(".rotulo", rotulo);
            if (texto) { texto.id = texto.id || `${select.id}Rotulo`; botao.setAttribute("aria-labelledby", texto.id); lista.setAttribute("aria-labelledby", texto.id); }
            // clicar no rótulo não deve abrir/fechar o menu duas vezes
            rotulo.addEventListener("click", e => { if (e.target === rotulo || e.target.classList.contains("rotulo")) e.preventDefault(); });
        }
        function sincronizar() {
            const atual = select.options[select.selectedIndex];
            $("span", botao).textContent = atual ? atual.text : "";
            lista.innerHTML = Array.from(select.options).map(o =>
                `<button type="button" role="option" class="opcao ${o.value === select.value ? "selecionada" : ""}" aria-selected="${o.value === select.value}" data-valor="${esc(o.value)}"><span>${esc(o.text)}</span></button>`).join("");
        }
        lista.addEventListener("click", e => {
            const op = e.target.closest(".opcao");
            if (!op) return;
            fecharMenu();
            if (select.value !== op.dataset.valor) {
                select.value = op.dataset.valor;
                sincronizar();
                select.dispatchEvent(new Event("change"));
            }
            botao.focus();
        });
        botao.addEventListener("click", () => { sincronizar(); abrirMenu(botao, lista); });
        select.sincronizar = sincronizar;
        sincronizar();
    }
    $$("select.selecao").forEach(aprimorarSelecao);
    document.addEventListener("click", e => {
        if (menuAberto && !menuAberto.menu.contains(e.target) && !menuAberto.botao.contains(e.target)) fecharMenu();
    });
    document.addEventListener("keydown", e => {
        // Esc fecha primeiro o menu aberto (inclusive dentro de um modal) e depois o modal
        if (e.key === "Escape") { if (menuAberto) fecharMenu(); else fecharModais(); }
    });
    $("#botaoPerfil").addEventListener("click", e => abrirMenu(e.currentTarget, $("#menuPerfil")));

    // Modo claro / Modo escuro: data-tema no <html>, salvo neste navegador (localStorage "simpa-tema").
    // O CSS troca os tokens; o evento "simpa:tema" avisa o mapa e o plano de fundo.
    const temaAtual = () => document.documentElement.dataset.tema === "claro" ? "claro" : "escuro";
    function mostrarOpcaoTema() {
        const botao = $("#alternarTema");
        if (!botao) return;
        const claro = temaAtual() === "claro";
        $("#alternarTemaTexto").textContent = claro ? "Modo escuro" : "Modo claro";
        $("#alternarTemaIcone").src = claro ? botao.dataset.iconeEscuro : botao.dataset.iconeClaro;
    }
    function aplicarTema(tema) {
        const raiz = document.documentElement;
        raiz.classList.add("tema-trocando");
        if (tema === "claro") raiz.dataset.tema = "claro"; else delete raiz.dataset.tema;
        try { localStorage.setItem("simpa-tema", tema); } catch (_) { /* sem armazenamento */ }
        mostrarOpcaoTema();
        document.dispatchEvent(new CustomEvent("simpa:tema", { detail: { tema } }));
        clearTimeout(aplicarTema._t);
        aplicarTema._t = setTimeout(() => raiz.classList.remove("tema-trocando"), 400);
    }
    mostrarOpcaoTema();
    $("#alternarTema")?.addEventListener("click", () => {
        fecharMenu();
        aplicarTema(temaAtual() === "claro" ? "escuro" : "claro");
    });

    function montarMenuCursos(menu, aoEscolher) {
        const opcoes = [["", "Todos"], ...[...estado.cursos].sort((x, y) => y.localeCompare(x, "pt-BR")).map(c => [c, c])];
        menu.innerHTML = `<p class="rotulo">Curso</p>` + opcoes.map(([v, r]) =>
            `<button type="button" role="menuitemradio" aria-checked="${v === estado.curso}" data-valor="${esc(v)}" class="opcao ${v === estado.curso ? "selecionada" : ""}"><span>${esc(r)}</span></button>`).join("");
        $$("button", menu).forEach(b => b.addEventListener("click", () => { fecharMenu(); aoEscolher(b.dataset.valor); }));
    }
    function definirCurso(curso) {
        estado.curso = curso;
        const texto = curso ? `Filtrar · ${curso}` : "Filtrar";
        $$("[data-filtrar-texto], #filtrarDashboardTexto").forEach(t => { t.textContent = texto; });
        carregarResumo();
        carregarAlunos();
        if (intervencoesCarregadas) carregarIntervencoes();
    }
    $("#filtrarDashboard").addEventListener("click", e => {
        montarMenuCursos($("#menuFiltroDashboard"), definirCurso);
        abrirMenu(e.currentTarget, $("#menuFiltroDashboard"));
    });
    // Botões "Filtrar" das tabelas (Alunos e os dois quadros de Intervenções)
    $$("[data-filtrar-curso]").forEach(b => b.addEventListener("click", () => {
        const menu = b.nextElementSibling;
        montarMenuCursos(menu, definirCurso);
        abrirMenu(b, menu);
    }));

    // ------------------------------------------------------------------
    // Dashboard — indicadores
    // ------------------------------------------------------------------
    async function carregarResumo() {
        const params = new URLSearchParams();
        if (estado.curso) params.set("curso", estado.curso);
        try {
            const dados = await api(`/api/painel/resumo/?${params}`);
            estado.resumo = dados;
            estado.cursos = dados.cursos;
            estado.fonte = dados.fonte;
            $("#listaCursos").innerHTML = dados.cursos.map(c => `<option value="${esc(c)}">`).join("");
            renderizarKpis(dados);
            desenharGraficos(true);
        } catch (e) {
            toast("Não foi possível carregar os indicadores do painel.", "erro");
        }
    }

    // Para média e frequência subir é bom (azul); para dispersão e risco, ruim (vermelho).
    const KPI = {
        media_geral: { fmt: v => num(v, 2), delta: v => sinal(v, 2), bomQuandoSobe: true },
        frequencia_media: { fmt: v => v === null ? "—" : `${num(v, 1)}%`, delta: v => `${sinal(v, 1)}%`, bomQuandoSobe: true },
        desvio_padrao: { fmt: v => num(v, 2), delta: v => sinal(v, 2), bomQuandoSobe: false },
        risco_critico: { fmt: v => v === null ? "—" : String(v), delta: v => (v > 0 ? "+" : v < 0 ? "−" : "±") + Math.abs(v), bomQuandoSobe: false },
    };
    function renderizarKpis(dados) {
        const descricao = dados.periodo_anterior
            ? `desde ${dados.periodo_anterior}`
            : "sem histórico";
        for (const [chave, cfg] of Object.entries(KPI)) {
            const cartao = $(`[data-kpi="${chave}"]`);
            const valor = dados.indicadores[chave];
            const delta = dados.variacao[chave];
            const caixaValor = $(".kpi-valor", cartao);
            const anterior = Number(caixaValor.dataset.valor);
            caixaValor.dataset.valor = valor ?? "";
            if (valor === null || valor === undefined) { caixaValor.textContent = cfg.fmt(valor); }
            else {
                const de = Number.isFinite(anterior) && caixaValor.dataset.valor !== "" && caixaValor.textContent !== "—" ? anterior : 0;
                const inteiro = Number.isInteger(valor);
                caixaValor._parar && caixaValor._parar();
                caixaValor._parar = interpolar(900, t => {
                    const v = de + (valor - de) * t;
                    caixaValor.textContent = cfg.fmt(t === 1 ? valor : (inteiro ? Math.round(v) : v));
                });
            }
            const selo = $(".selo", cartao);
            if (delta === null || delta === undefined) {
                selo.className = "selo neutro";
                $("span", selo).textContent = "—";
            } else {
                const bom = delta === 0 ? null : (delta > 0) === cfg.bomQuandoSobe;
                selo.className = `selo ${bom === null ? "neutro" : bom ? "azul" : "vermelho"}`;
                $("span", selo).textContent = cfg.delta(delta);
            }
            animar(selo, [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: 450 });
            const desc = $(".descricao", cartao);
            desc.textContent = descricao;
            desc.title = dados.periodo_anterior
                ? `Variação causada pelo período ${dados.periodo_atual} (comparado ao acumulado até ${dados.periodo_anterior}).`
                : (dados.fonte === "demo" ? "Dados de demonstração: não há períodos anteriores para comparar." : "Só existe um período letivo cadastrado.");
        }
    }

    function linhasCsvDashboard() {
        const r = estado.resumo;
        const linhas = [["Indicador", "Valor", "Variação no último período"]];
        linhas.push(["Média geral", num(r.indicadores.media_geral, 2), r.variacao.media_geral ?? ""]);
        linhas.push(["Frequência média (%)", num(r.indicadores.frequencia_media, 1), r.variacao.frequencia_media ?? ""]);
        linhas.push(["Desvio-padrão", num(r.indicadores.desvio_padrao, 2), r.variacao.desvio_padrao ?? ""]);
        linhas.push(["Sob risco crítico", r.indicadores.risco_critico, r.variacao.risco_critico ?? ""]);
        linhas.push([]);
        linhas.push(["Aluno", "Curso", "Média", "Frequência (%)", "Risco (%)", "Status"]);
        r.alunos.forEach(a => linhas.push([a.nome, a.curso, a.media ?? "", a.frequencia ?? "", a.risco, a.status]));
        return linhas;
    }

    // ------------------------------------------------------------------
    // Gráficos (SVG desenhado a partir dos dados de cada aluno)
    // ------------------------------------------------------------------
    const dica = $("#dica");
    function mostrarDica(html, x, y) {
        dica.innerHTML = html;
        if (dica.hidden) { dica.hidden = false; animar(dica, [{ opacity: 0 }, { opacity: 1 }], { duration: M.DUR.rapido }); }
        const r = dica.getBoundingClientRect();
        let left = x + 14, top = y + 14;
        if (left + r.width > innerWidth - 8) left = x - r.width - 14;
        if (top + r.height > innerHeight - 8) top = y - r.height - 14;
        dica.style.left = `${left}px`;
        dica.style.top = `${top}px`;
    }
    function esconderDica() { dica.hidden = true; }
    const linhaDica = (cor, texto) => `<div class="linha-dica"><span class="bolinha" style="background:${cor}"></span><span>${texto}</span></div>`;

    function niceTicks(max) {
        if (!(max > 0)) return [0, 1, 2, 3, 4, 5];
        const bruto = max / 5;
        const pot = Math.pow(10, Math.floor(Math.log10(bruto)));
        const passo = [1, 2, 2.5, 5, 10].map(m => m * pot).find(p => p >= bruto);
        const ticks = [];
        for (let v = 0; v <= max + passo * 0.999; v += passo) ticks.push(+v.toFixed(6));
        while (ticks.length < 6) ticks.push(+(ticks[ticks.length - 1] + passo).toFixed(6));
        return ticks;
    }
    const fmtTick = v => Number.isInteger(v) ? String(v) : v.toFixed(1);

    // Cria SVG com grade, rótulos e títulos dos eixos; devolve escalas e área útil.
    function eixos(container, { xDominio, xTicks, xFmt, xTitulo, yTicks, yFmt, yTitulo, xBandas }) {
        container.innerHTML = "";
        const L = container.clientWidth, A = container.clientHeight;
        const svg = el("svg", { viewBox: `0 0 ${L} ${A}`, role: "img" }, container);
        const m = { esq: 62, dir: 8, topo: 6, base: 42 };
        const w = Math.max(10, L - m.esq - m.dir), h = Math.max(10, A - m.topo - m.base);
        const yMax = yTicks[yTicks.length - 1];
        const sx = v => m.esq + (v - xDominio[0]) / (xDominio[1] - xDominio[0]) * w;
        const sy = v => m.topo + h - (v / yMax) * h;

        yTicks.forEach(t => {
            el("line", { x1: m.esq, x2: m.esq + w, y1: sy(t), y2: sy(t), class: "grade" }, svg);
            const tx = el("text", { x: m.esq - 12, y: sy(t), "text-anchor": "end", "dominant-baseline": "middle", class: "eixo-texto" }, svg);
            tx.textContent = yFmt(t);
        });
        xTicks.forEach((t, i) => {
            const anchor = i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle";
            const tx = el("text", { x: sx(t), y: m.topo + h + 16, "text-anchor": xBandas ? "middle" : anchor, "dominant-baseline": "middle", class: "eixo-texto" }, svg);
            tx.textContent = xFmt(t);
        });
        const xt = el("text", { x: m.esq + w / 2, y: m.topo + h + 36, "text-anchor": "middle", class: "eixo-texto" }, svg);
        xt.textContent = xTitulo;
        const yt = el("text", { transform: `translate(10 ${m.topo + h / 2}) rotate(-90)`, "text-anchor": "middle", class: "eixo-texto" }, svg);
        yt.textContent = yTitulo;
        return { svg, sx, sy, m, w, h };
    }

    function semDados(container, texto = "Sem dados para exibir") {
        container.innerHTML = `<div class="vazio">${esc(texto)}</div>`;
    }

    function renderizarLegendas(series) {
        const html = series.map(s => `<span class="legenda-item"><span class="bolinha" style="background:${s.cor}"></span><span class="small">${esc(s.nome)}</span></span>`).join("");
        $$("[data-legenda-cursos]").forEach(l => { l.innerHTML = html; });
    }

    // animarEntrada: true ao carregar dados, trocar de seção ou de eixo;
    // false ao redimensionar a janela (redesenho instantâneo).
    let animarGrafico = false;
    function desenharGraficos(animarEntrada = false, somente = null) {
        if (!estado.resumo || estado.secao !== "dashboard") return;
        $$("select.selecao").forEach(s => s.sincronizar && s.sincronizar());
        const series = seriesCursos(estado.resumo.alunos);
        renderizarLegendas(series);
        const graficos = { distribuicao: () => graficoDistribuicao(series), proporcao: graficoProporcao,
            histograma: () => graficoHistograma(series) };
        for (const [nome, desenhar] of Object.entries(graficos)) {
            animarGrafico = animarEntrada && (!somente || somente === nome);
            desenhar();
        }
        animarGrafico = false;
    }

    // Distribuição: densidade suavizada (kernel gaussiano) por curso.
    function graficoDistribuicao(series) {
        const box = $("#graficoDistribuicao");
        const chave = $("#distX").value, modo = $("#distY").value, met = METRICAS[chave];
        const total = series.reduce((s, x) => s + x.itens.filter(a => a[chave] !== null).length, 0);
        if (!total) return semDados(box);

        const [d0, d1] = met.dominio, passos = 120;
        const xs = Array.from({ length: passos + 1 }, (_, i) => d0 + (d1 - d0) * i / passos);
        const curvas = series.map(s => {
            const vals = s.itens.map(a => a[chave]).filter(v => v !== null);
            const n = vals.length;
            if (!n) return { ...s, n, ys: xs.map(() => 0) };
            const media = vals.reduce((a, b) => a + b, 0) / n;
            const dp = Math.sqrt(vals.reduce((a, b) => a + (b - media) ** 2, 0) / Math.max(1, n - 1));
            const bw = Math.max((d1 - d0) * 0.05, 1.06 * dp * Math.pow(n, -0.2));
            const ys = xs.map(x => {
                const dens = vals.reduce((acc, v) => acc + Math.exp(-0.5 * ((x - v) / bw) ** 2), 0) / (n * bw * Math.sqrt(2 * Math.PI));
                const porFaixa = dens * met.unidade; // fração dos alunos por faixa
                return modo === "percentual" ? porFaixa * 100 : porFaixa * n;
            });
            return { ...s, n, ys };
        });
        const yMax = Math.max(...curvas.flatMap(c => c.ys));
        const yTicks = niceTicks(yMax * 1.1);
        const { svg, sx, sy, m, h } = eixos(box, {
            xDominio: met.dominio, xTicks: met.ticks, xFmt: met.fmt, xTitulo: met.rotulo,
            yTicks, yFmt: v => modo === "percentual" ? `${fmtTick(v)}%` : fmtTick(v),
            yTitulo: modo === "percentual" ? "% dos alunos" : "Alunos",
        });
        const defs = el("defs", {}, svg);
        const camada = el("g", { class: "camada-serie" }, svg);
        curvas.forEach((c, i) => {
            if (!c.n) return;
            const id = `gradDist${i}`;
            const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
            el("stop", { offset: "0%", "stop-color": c.cor, "stop-opacity": 0.55 }, g);
            el("stop", { offset: "100%", "stop-color": c.cor, "stop-opacity": 0.02 }, g);
            const pts = xs.map((x, k) => `${sx(x).toFixed(1)},${sy(c.ys[k]).toFixed(1)}`);
            el("path", { d: `M${sx(d0)},${sy(0)} L${pts.join(" L")} L${sx(d1)},${sy(0)} Z`, fill: `url(#${id})` }, camada);
            el("path", { d: `M${pts.join(" L")}`, fill: "none", stroke: c.cor, "stroke-width": 1.5, "stroke-linejoin": "round" }, camada);
        });
        if (animarGrafico) {
            animar(camada, [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)" }], { duration: M.DUR.grafico, easing: M.CURVA.suave });
            animar(camada, [{ transform: "scaleY(0.15)", opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: M.DUR.grafico + 150 });
        }
        // Camada de interação: mira vertical + valores das séries
        const mira = el("line", { y1: m.topo, y2: m.topo + h, class: "mira", visibility: "hidden" }, svg);
        const area = el("rect", { x: m.esq, y: m.topo, width: sx(d1) - m.esq, height: h, fill: "transparent" }, svg);
        area.addEventListener("mousemove", ev => {
            const r = svg.getBoundingClientRect();
            const px = ev.clientX - r.left;
            const k = Math.max(0, Math.min(passos, Math.round((px - m.esq) / (sx(d1) - m.esq) * passos)));
            mira.setAttribute("x1", sx(xs[k])); mira.setAttribute("x2", sx(xs[k]));
            mira.setAttribute("visibility", "visible");
            const linhas = curvas.filter(c => c.n).map(c => linhaDica(c.cor,
                `${esc(c.nome)}: ${modo === "percentual" ? c.ys[k].toFixed(1) + "%" : "≈ " + c.ys[k].toFixed(1) + " alunos"}`)).join("");
            mostrarDica(`<strong>${met.rotulo} ${met.fmt(xs[k])}</strong><br><span class="small">por faixa de ${met.faixa}</span>${linhas}`, ev.clientX, ev.clientY);
        });
        area.addEventListener("mouseleave", () => { mira.setAttribute("visibility", "hidden"); esconderDica(); });
    }

    // Proporção: rosca com segmentos de pontas arredondadas.
    function graficoProporcao() {
        const box = $("#graficoProporcao"), legenda = $("#legendaProporcao");
        const modo = $("#proporcaoDados").value;
        const alunos = estado.resumo.alunos;
        let fatias;
        if (modo === "status") {
            fatias = ORDEM_STATUS.map(s => ({ nome: s, valor: alunos.filter(a => a.status === s).length, cor: COR_STATUS[s] }))
                .filter(f => f.valor > 0 || f.nome !== "Sem dados");
        } else {
            fatias = seriesCursos(alunos).map(s => ({ nome: s.nome, valor: s.itens.length, cor: s.cor }));
        }
        const total = fatias.reduce((s, f) => s + f.valor, 0);
        legenda.innerHTML = fatias.map(f => `
            <div class="legenda-item"><span class="bolinha" style="background:${f.cor}"></span>
                <div class="textos"><span class="small apara">${esc(f.nome)}</span>
                <span class="small apara valor">${f.valor} (${total ? (f.valor / total * 100).toFixed(2).replace(/\.?0+$/, "") : 0}%)</span></div>
            </div>`).join("");
        if (!total) return semDados(box);

        box.innerHTML = "";
        const svg = el("svg", { viewBox: "0 0 200 200", role: "img", "aria-label": "Proporção de alunos" }, box);
        const cx = 100, cy = 100, r = 88, esp = 16;
        const ativas = fatias.filter(f => f.valor > 0);
        const folga = ativas.length > 1 ? (esp + 6) / r : 0; // espaço para as pontas arredondadas
        let ang = -Math.PI / 2;
        if (animarGrafico) animar(svg, [{ transform: "rotate(-30deg) scale(0.92)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: M.DUR.grafico });
        if (ativas.length === 1) {
            el("circle", { cx, cy, r, fill: "none", stroke: ativas[0].cor, "stroke-width": esp, class: "segmento" }, svg)
                .addEventListener("mousemove", ev => mostrarDica(`${linhaDica(ativas[0].cor, `${esc(ativas[0].nome)}: ${ativas[0].valor} (100%)`)}`, ev.clientX, ev.clientY));
            svg.addEventListener("mouseleave", esconderDica);
            return;
        }
        const arco = (a0, a1) => a1 > a0 + 0.0001
            ? `M${cx + r * Math.cos(a0)},${cy + r * Math.sin(a0)} A${r},${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${cx + r * Math.cos(a1)},${cy + r * Math.sin(a1)}`
            : `M${cx + r * Math.cos(a0)},${cy + r * Math.sin(a0)} L${cx + r * Math.cos(a0) + 0.01},${cy + r * Math.sin(a0)}`;
        ativas.forEach((f, i) => {
            const varredura = f.valor / total * Math.PI * 2;
            const a0 = ang + folga / 2, a1 = ang + varredura - folga / 2;
            ang += varredura;
            const seg = el("path", { d: arco(a0, a1), fill: "none", stroke: f.cor, "stroke-width": esp, "stroke-linecap": "round", class: "segmento" }, svg);
            if (animarGrafico) {
                seg.style.opacity = 0;
                interpolar(M.DUR.grafico * Math.max(0.35, (a1 - a0) / (Math.PI * 2)) + 250, t => {
                    seg.style.opacity = t > 0 ? 1 : 0;
                    seg.setAttribute("d", arco(a0, a0 + (a1 - a0) * t));
                }, 120 * i);
            }
            seg.addEventListener("mousemove", ev => mostrarDica(linhaDica(f.cor, `${esc(f.nome)}: ${f.valor} (${(f.valor / total * 100).toFixed(1)}%)`), ev.clientX, ev.clientY));
            seg.addEventListener("mouseleave", esconderDica);
            seg.style.cursor = modo === "status" ? "pointer" : "default";
            if (modo === "status") seg.addEventListener("click", () => {
                const filtro = { "Regular": "regular", "Atenção": "atencao", "Crítico": "critico", "Sem dados": "sem_dados" }[f.nome];
                estado.status = filtro; location.hash = "alunos"; carregarAlunos();
            });
        });
    }

    // Histograma: barras agrupadas por curso em 5 faixas.
    function graficoHistograma(series) {
        const box = $("#graficoHistograma");
        const chave = $("#histX").value, modo = $("#histY").value, met = METRICAS[chave];
        const [d0, d1] = met.dominio, nFaixas = 5, largura = (d1 - d0) / nFaixas;
        const contagens = series.map(s => {
            const vals = s.itens.map(a => a[chave]).filter(v => v !== null);
            const c = Array(nFaixas).fill(0);
            vals.forEach(v => { c[Math.min(nFaixas - 1, Math.max(0, Math.floor((v - d0) / largura)))]++; });
            const ys = modo === "percentual" ? c.map(x => vals.length ? x / vals.length * 100 : 0) : c;
            return { ...s, c, ys, n: vals.length };
        });
        if (!contagens.some(c => c.n)) return semDados(box);
        const yTicks = niceTicks(Math.max(...contagens.flatMap(c => c.ys)) * 1.1);
        const { svg, sx, sy } = eixos(box, {
            xDominio: met.dominio, xTicks: met.ticks, xFmt: met.fmt, xTitulo: met.rotulo,
            yTicks, yFmt: v => modo === "percentual" ? `${fmtTick(v)}%` : fmtTick(v),
            yTitulo: modo === "percentual" ? "% dos alunos" : "Alunos",
        });
        const larguraBarra = 10;
        const ativas = contagens.filter(c => c.n);
        for (let f = 0; f < nFaixas; f++) {
            const centro = sx(d0 + largura * (f + 0.5));
            const inicio = centro - ativas.length * larguraBarra / 2;
            ativas.forEach((c, i) => {
                const y = sy(c.ys[f]), base = sy(0), alt = Math.max(0, base - y);
                const x = inicio + i * larguraBarra;
                let barra = null;
                if (alt > 0) {
                    const rr = Math.min(3, alt);
                    barra = el("path", {
                        d: `M${x},${base} L${x},${y + rr} Q${x},${y} ${x + rr},${y} L${x + larguraBarra - rr},${y} Q${x + larguraBarra},${y} ${x + larguraBarra},${y + rr} L${x + larguraBarra},${base} Z`,
                        fill: c.cor, class: "barra",
                    }, svg);
                    if (animarGrafico) animar(barra, [{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: M.DUR.grafico, delay: 70 * f + 30 * i });
                }
                // Alvo de hover maior que a barra
                const alvo = el("rect", { x, y: sy(yTicks[yTicks.length - 1]), width: larguraBarra, height: base - sy(yTicks[yTicks.length - 1]), fill: "transparent" }, svg);
                const faixaTxt = `${met.fmt(d0 + largura * f)} – ${met.fmt(d0 + largura * (f + 1))}`;
                if (barra) {
                    alvo.addEventListener("mouseenter", () => barra.classList.add("realce"));
                    alvo.addEventListener("mouseleave", () => barra.classList.remove("realce"));
                }
                alvo.addEventListener("mousemove", ev => mostrarDica(`<strong>${met.rotulo} ${faixaTxt}</strong>${linhaDica(c.cor,
                    `${esc(c.nome)}: ${c.c[f]} aluno${c.c[f] === 1 ? "" : "s"}${modo === "percentual" ? ` (${c.ys[f].toFixed(1)}%)` : ""}`)}`, ev.clientX, ev.clientY));
                alvo.addEventListener("mouseleave", esconderDica);
            });
        }
    }

    const GRAFICO_DO_SELETOR = { "#distX": "distribuicao", "#distY": "distribuicao", "#proporcaoDados": "proporcao",
        "#histX": "histograma", "#histY": "histograma" };
    Object.entries(GRAFICO_DO_SELETOR).forEach(([s, nome]) =>
        $(s) && $(s).addEventListener("change", () => desenharGraficos(true, nome)));
    let redimensionar;
    window.addEventListener("resize", () => { clearTimeout(redimensionar); redimensionar = setTimeout(() => desenharGraficos(false), 120); });

    // ------------------------------------------------------------------
    // Alunos — listagem
    // ------------------------------------------------------------------
    let requisicaoAlunos = 0;
    async function carregarAlunos() {
        const id = ++requisicaoAlunos;
        // Sem paginação: a lista inteira rola dentro do cartão (protótipo).
        const params = new URLSearchParams({ ordenar: estado.ordenar, por_pagina: 0 });
        if (estado.busca) params.set("busca", estado.busca);
        if (estado.status) params.set("status", estado.status);
        if (estado.curso) params.set("curso", estado.curso);
        $("#linhasAlunos").classList.add("carregando");
        try {
            const dados = await api(`/api/painel/alunos/?${params}`);
            if (id !== requisicaoAlunos) return;
            estado.lista = dados;
            if (!estado.cursos.length) estado.cursos = dados.cursos;
            renderizarAlunos(dados);
        } catch (e) {
            if (id === requisicaoAlunos) toast("Não foi possível carregar a lista de alunos.", "erro");
        } finally {
            if (id === requisicaoAlunos) $("#linhasAlunos").classList.remove("carregando");
        }
    }

    function renderizarChips(contagens) {
        const chips = [["", "Todos", contagens.todos], ["critico", "Crítico", contagens.critico],
            ["atencao", "Atenção", contagens.atencao], ["regular", "Regular", contagens.regular]];
        if (contagens.sem_dados) chips.push(["sem_dados", "Sem dados", contagens.sem_dados]);
        $("#chipsStatus").innerHTML = chips.map(([v, r, n]) =>
            `<button type="button" role="tab" class="chip ${estado.status === v ? "ativo" : ""}" aria-selected="${estado.status === v}" data-status="${v}"><span>${r} · ${n}</span></button>`).join("");
        $$("#chipsStatus .chip").forEach(c => c.addEventListener("click", () => {
            estado.status = c.dataset.status; carregarAlunos();
        }));
    }

    function iniciais(nome) { return (String(nome).trim()[0] || "?").toUpperCase(); }

    function renderizarAlunos(d) {
        renderizarChips(d.contagens);
        // Cabeçalho ordenável
        const campo = estado.ordenar.replace("-", ""), desc = estado.ordenar.startsWith("-");
        $$("#tabelaAlunos .ordenavel").forEach(b => {
            const ativo = b.dataset.ordenar === campo;
            b.classList.toggle("ativo", ativo);
            b.classList.toggle("crescente", ativo && !desc);
            b.setAttribute("aria-sort", ativo ? (desc ? "descending" : "ascending") : "none");
        });

        const linhas = $("#linhasAlunos");
        if (!d.resultados.length) {
            linhas.innerHTML = `<p class="tabela-vazia">Nenhum aluno encontrado${estado.busca ? ` para “${esc(estado.busca)}”` : ""}.</p>`;
        } else {
            linhas.innerHTML = d.resultados.map((a, i) => {
                const cor = COR_STATUS[a.status];
                const sel = estado.selecionados.has(a.id);
                return `${i ? '<div class="separador" style="margin:16px 0"></div>' : ""}
                <div class="tabela-linha" role="row" data-id="${a.id}">
                    <span><input type="checkbox" class="caixa" data-selecionar="${a.id}" ${sel ? "checked" : ""} aria-label="Selecionar ${esc(a.nome)}"></span>
                    <div class="aluno-celula">
                        <span class="avatar-aluno" aria-hidden="true">${esc(iniciais(a.nome))}</span>
                        <div class="aluno-textos">
                            <button type="button" class="aluno-nome" data-risco="${a.id}" title="Ver análise de risco">${esc(a.nome)}</button>
                            <span class="aluno-ra">${esc(a.matricula)}</span>
                        </div>
                    </div>
                    <span class="celula" title="${esc(a.curso)}">${esc(a.curso)}</span>
                    <span class="celula ${a.media === null ? "vazia" : ""}">${a.media === null ? "—" : num(a.media, 1)}</span>
                    <span class="celula ${a.frequencia === null ? "vazia" : ""}">${a.frequencia === null ? "—" : Math.round(a.frequencia) + "%"}</span>
                    <span class="risco-celula">
                        <span class="barra-risco" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${a.risco}" aria-label="Risco"><i style="width:${a.risco}%;background:${cor}"></i></span>
                        <span>${a.nivel === "SEM DADOS" ? "—" : a.risco + "%"}</span>
                    </span>
                    <span><span class="selo ${CLASSE_STATUS[a.status]}"><span>${esc(a.status)}</span></span></span>
                    <span class="acoes-celula"><button type="button" class="botao-acoes" data-acoes="${a.id}" aria-label="Ações para ${esc(a.nome)}" aria-haspopup="menu" aria-expanded="false">
                        ${iconeAcoes()}</button></span>
                </div>`;
            }).join("") + '<div class="separador" style="margin-top:16px"></div>';
        }
        atualizarSelecao();
        animarLinhas(linhas);
    }

    // Entrada escalonada das linhas (só as primeiras, para listas longas não demorarem)
    function animarLinhas(container) {
        const linhas = $$(":scope > .tabela-linha", container);
        cascata(linhas, { passo: 35, max: 12 });
        linhas.forEach((linha, i) => {
            const atraso = 35 * Math.min(i, 12);
            const barra = $(".barra-risco > i", linha);
            if (barra) animar(barra, [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }], { duration: M.DUR.grafico, delay: 120 + atraso });
        });
    }

    // Caminhos dos ícones vêm do template (respeitam STATIC_URL)
    const iconeAcoes = () => `<img class="icone" src="${ICONES}acoes.svg" data-icone-ativo="${ICONES}acoes-ativo.svg" alt="">`;

    // Clique no cabeçalho: alterna crescente/decrescente; texto começa em A→Z, números do maior
    function proximaOrdem(atual, campo) {
        if (atual.replace("-", "") === campo) return atual.startsWith("-") ? campo : `-${campo}`;
        return ["nome", "curso"].includes(campo) ? campo : `-${campo}`;
    }
    $$("#tabelaAlunos .ordenavel").forEach(b => b.addEventListener("click", () => {
        estado.ordenar = proximaOrdem(estado.ordenar, b.dataset.ordenar);
        carregarAlunos();
    }));

    // Seleção (checkboxes) usada pela exportação
    function atualizarSelecao() {
        const daPagina = (estado.lista?.resultados || []);
        const marcados = daPagina.filter(a => estado.selecionados.has(a.id)).length;
        const todos = $("#selecionarPagina");  // "Selecionar todos" da lista
        todos.checked = daPagina.length > 0 && marcados === daPagina.length;
        todos.indeterminate = marcados > 0 && marcados < daPagina.length;
        const n = estado.selecionados.size;
        $("#exportarAlunosTexto").textContent = n ? `Exportar (${n})` : "Exportar";
    }
    $("#linhasAlunos").addEventListener("change", e => {
        const id = Number(e.target.dataset.selecionar);
        if (!id) return;
        const linha = estado.lista.resultados.find(a => a.id === id);
        if (e.target.checked) estado.selecionados.set(id, linha); else estado.selecionados.delete(id);
        atualizarSelecao();
    });
    $("#selecionarPagina").addEventListener("change", e => {
        (estado.lista?.resultados || []).forEach(a => {
            if (e.target.checked) estado.selecionados.set(a.id, a); else estado.selecionados.delete(a.id);
        });
        $$("[data-selecionar]").forEach(c => { c.checked = e.target.checked; });
        atualizarSelecao();
    });

    async function linhasCsvAlunos() {
        let dados;
        if (estado.selecionados.size) {
            dados = [...estado.selecionados.values()];
        } else {
            const params = new URLSearchParams({ ordenar: estado.ordenar, por_pagina: 0 });
            if (estado.busca) params.set("busca", estado.busca);
            if (estado.status) params.set("status", estado.status);
            if (estado.curso) params.set("curso", estado.curso);
            dados = (await api(`/api/painel/alunos/?${params}`)).resultados;
        }
        const linhas = [["Aluno", "Matrícula", "E-mail", "Curso", "Média", "Frequência (%)", "Risco (%)", "Status"]];
        dados.forEach(a => linhas.push([a.nome, a.matricula, a.email, a.curso, a.media ?? "", a.frequencia ?? "", a.risco, a.status]));
        return linhas;
    }

    // ------------------------------------------------------------------
    // Exportar (modal do protótipo: formato CSV, PDF, PNG ou JPEG + caminho)
    // ------------------------------------------------------------------
    let origemExportacao = "dashboard";
    function abrirExportacao(origem) {
        origemExportacao = origem;
        $("#exportarErro").textContent = "";
        $("#caminhoTexto").textContent = pastaExportacao ? pastaExportacao.name : "Downloads";
        abrirModal("#modalExportar");
    }
    $("#exportarDashboard").addEventListener("click", () => abrirExportacao("dashboard"));
    $("#exportarAlunos").addEventListener("click", () => abrirExportacao("alunos"));

    $("#escolherPasta").addEventListener("click", async () => {
        if (!window.showDirectoryPicker) {
            toast("Este navegador não permite escolher a pasta. O arquivo será salvo em Downloads.");
            return;
        }
        try {
            pastaExportacao = await window.showDirectoryPicker({ id: "simpa-exportacao", mode: "readwrite", startIn: "downloads" });
            $("#caminhoTexto").textContent = pastaExportacao.name;
        } catch (e) {
            if (e.name !== "AbortError") toast("Não foi possível acessar a pasta escolhida.", "erro");
        }
    });

    async function capturarImagem(alvo, formato) {
        await carregarScript(window.SIMPA_VENDOR.htmlToImage);
        const fundo = getComputedStyle(document.documentElement).getPropertyValue("--noite").trim() || COR.noite;
        const opcoes = { backgroundColor: fundo, pixelRatio: 2, cacheBust: true,
            filter: n => !(n.classList && (n.classList.contains("opcoes") || n.classList.contains("zona-soltar"))) };
        const gerar = formato === "jpeg" ? window.htmlToImage.toJpeg : window.htmlToImage.toPng;
        try {
            return await gerar(alvo, { ...opcoes, quality: 0.95 });
        } catch (_) {
            // Fontes de outro domínio podem impedir a incorporação; tenta sem elas.
            return await gerar(alvo, { ...opcoes, quality: 0.95, skipFonts: true });
        }
    }

    $("#confirmarExportacao").addEventListener("click", async () => {
        const botao = $("#confirmarExportacao");
        const formato = $("#exportarFormato").value;
        const sufixo = estado.curso ? `-${estado.curso.toLowerCase().replace(/\s+/g, "-")}` : "";
        const nomes = { livres: "intervencoes-seus-alunos", ativos: "em-intervencao" };
        const base = `simpa-${nomes[origemExportacao] || origemExportacao}${sufixo}`;
        botao.disabled = true;
        $("#exportarErro").textContent = "";
        try {
            let blob;
            if (formato === "csv") {
                blob = gerarCSV(origemExportacao === "dashboard" ? linhasCsvDashboard()
                    : origemExportacao === "alunos" ? await linhasCsvAlunos()
                    : linhasCsvIntervencao(origemExportacao));
            } else {
                const alvo = origemExportacao === "dashboard" ? $("#secao-dashboard > div")
                    : origemExportacao === "alunos" ? $(".cartao-alunos")
                    : $(`[data-quadro="${origemExportacao}"]`);
                // Tabelas com rolagem própria saem inteiras na imagem.
                alvo.classList.add("exportando");
                let imagem;
                // O PDF recebe a captura em JPEG: com fundo escuro fica nítida e muito menor que PNG.
                try { imagem = await capturarImagem(alvo, formato === "png" ? "png" : "jpeg"); }
                finally { alvo.classList.remove("exportando"); }
                if (formato === "pdf") {
                    await carregarScript(window.SIMPA_VENDOR.jspdf);
                    const { jsPDF } = window.jspdf;
                    const w = alvo.offsetWidth, h = alvo.offsetHeight;
                    const pdf = new jsPDF({ orientation: w > h ? "landscape" : "portrait", unit: "px", format: [w + 48, h + 48], hotfixes: ["px_scaling"], compress: true });
                    pdf.setFillColor(25, 28, 30);
                    pdf.rect(0, 0, w + 48, h + 48, "F");
                    pdf.addImage(imagem, "JPEG", 24, 24, w, h);
                    blob = pdf.output("blob");
                } else {
                    blob = await (await fetch(imagem)).blob();
                }
            }
            const extensao = formato === "jpeg" ? "jpg" : formato;
            const destino = await salvarArquivo(blob, `${base}.${extensao}`);
            fecharModais();
            toast(`Arquivo exportado: ${destino}`, "sucesso");
        } catch (e) {
            $("#exportarErro").textContent = e && e.name === "NotAllowedError"
                ? "Sem permissão para gravar na pasta escolhida. Escolha a pasta novamente."
                : "Não foi possível exportar. Tente outro formato ou tente novamente.";
        } finally {
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // Excluir aluno
    // ------------------------------------------------------------------
    let alunoEmExclusao = null;
    function abrirExclusao(aluno) {
        if (estado.fonte === "demo") {
            toast("Os alunos de demonstração não podem ser excluídos. Cadastre ou importe alunos reais.", "erro");
            return;
        }
        alunoEmExclusao = aluno;
        $("#excluirTexto").textContent = `Tem certeza que deseja excluir o aluno ${aluno.nome}? Esta ação não pode ser desfeita.`;
        $("#excluirErro").textContent = "";
        abrirModal("#modalExcluir");
    }
    $("#confirmarExclusao").addEventListener("click", async () => {
        if (!alunoEmExclusao) return;
        const botao = $("#confirmarExclusao");
        botao.disabled = true;
        try {
            await api(`/api/estudantes/${alunoEmExclusao.id}/`, { method: "DELETE", headers: { "X-CSRFToken": csrf() } });
            estado.selecionados.delete(alunoEmExclusao.id);
            fecharModais();
            toast(`${alunoEmExclusao.nome} foi excluído.`, "sucesso");
            await Promise.all([carregarResumo(), carregarAlunos()]);
        } catch (err) {
            $("#excluirErro").textContent = (err.status === 401 || err.status === 403)
                ? "Entre com uma conta autorizada (Django Admin) para excluir alunos."
                : "Não foi possível excluir o aluno. Tente novamente.";
        } finally {
            botao.disabled = false;
        }
    });

    // Menu de ações das linhas (Alunos e Intervenções): as opções dependem da tabela.
    const menuLinha = $("#menuLinha");
    let acoesDoMenu = [];
    function abrirMenuLinha(botao, opcoes) {
        acoesDoMenu = opcoes;
        menuLinha.classList.toggle("largo", opcoes.some(o => o.rotulo.length > 14));
        menuLinha.innerHTML = opcoes.map((o, i) =>
            `<button type="button" class="opcao" data-indice="${i}" role="menuitem"><span>${esc(o.rotulo)}</span></button>`).join("");
        abrirMenu(botao, menuLinha);
        if (menuLinha.hidden) return;  // clique no mesmo botão fechou o menu
        const r = botao.getBoundingClientRect();
        const w = menuLinha.offsetWidth, h = menuLinha.offsetHeight;
        const abaixo = r.bottom + 8 + h <= innerHeight - 8;
        menuLinha.style.top = `${abaixo ? r.bottom + 8 : Math.max(8, r.top - 8 - h)}px`;
        menuLinha.style.left = `${Math.max(8, r.right - w)}px`;
    }
    menuLinha.addEventListener("click", e => {
        const b = e.target.closest("[data-indice]");
        if (!b) return;
        const acao = acoesDoMenu[Number(b.dataset.indice)];
        fecharMenu();
        acao && acao.executar();
    });
    // O menu é fixo na tela: fecha ao rolar a página ou uma das listas
    document.addEventListener("scroll", () => { if (menuAberto && menuAberto.menu === menuLinha) fecharMenu(); }, { passive: true, capture: true });

    $("#linhasAlunos").addEventListener("click", e => {
        const nome = e.target.closest("[data-risco]");
        if (nome) { abrirRisco(acharAluno(nome.dataset.risco)); return; }
        const botao = e.target.closest("[data-acoes]");
        if (!botao) return;
        const aluno = acharAluno(botao.dataset.acoes);
        const opcoes = [
            { rotulo: "Ver análise de risco", executar: () => abrirRisco(aluno) },
            { rotulo: "Enviar aviso no WhatsApp", executar: () => window.SIMPA_EXTRAS?.abrirWhatsapp(aluno) },
            { rotulo: "Editar aluno", executar: () => abrirFormularioAluno(aluno) },
        ];
        if (USUARIO.eh_admin) {
            opcoes.push({ rotulo: "Excluir aluno", executar: () => abrirExclusao(aluno) });
        }
        abrirMenuLinha(botao, opcoes);
    });
    const acharAluno = id => estado.lista.resultados.find(a => a.id === Number(id));

    // ------------------------------------------------------------------
    // Pesquisa e sincronização
    // ------------------------------------------------------------------
    let atrasoBusca;
    $("#pesquisa").addEventListener("input", e => {
        clearTimeout(atrasoBusca);
        atrasoBusca = setTimeout(() => {
            // Na tela GPS, a pesquisa do cabeçalho busca blocos, cursos e serviços do campus.
            if (estado.secao === "social" && window.SIMPA_SOCIAL) { window.SIMPA_SOCIAL.buscar(e.target.value.trim()); return; }
            if (["turmas", "avisos", "duvidas"].includes(estado.secao) && window.SIMPA_EXTRAS) { window.SIMPA_EXTRAS.buscar(e.target.value.trim()); return; }
            if (estado.secao === "mapa" && window.SIMPA_GPS) { window.SIMPA_GPS.buscar(e.target.value.trim()); return; }
            // Pergunta para o Atlas: espera o Enter em vez de filtrar alunos
            if (PERGUNTA.test(e.target.value.trim()) && !["alunos", "intervencoes"].includes(estado.secao)) return;
            if (USUARIO.eh_aluno) return;
            estado.busca = e.target.value.trim();
            // Em Intervenções a pesquisa filtra os dois quadros; nas demais telas, leva para Alunos.
            if (estado.busca && !["alunos", "intervencoes"].includes(estado.secao)) location.hash = "alunos";
            carregarAlunos();
            if (intervencoesCarregadas) carregarIntervencoes();
        }, 250);
    });
    // "Pesquise ou pergunte ao Atlas": perguntas (com "?" ou que começam como pergunta) vão para o Atlas.
    const PERGUNTA = /\?\s*$|^(como|qual|quais|quem|onde|quando|por ?que|o que|quanto|analise|fa[cç]a|me (diga|mostre|ajude)|explique)\b/i;
    $("#pesquisa").addEventListener("keydown", e => {
        if (e.key !== "Enter") return;
        const texto = e.target.value.trim();
        if (texto && PERGUNTA.test(texto) && window.SIMPA_ATLAS) {
            e.preventDefault();
            clearTimeout(atrasoBusca);
            e.target.value = "";
            if (estado.busca) { estado.busca = ""; if (USUARIO.eh_equipe) { carregarAlunos(); if (intervencoesCarregadas) carregarIntervencoes(); } }
            location.hash = "atlas";
            window.SIMPA_ATLAS.perguntar(texto);
            return;
        }
        if (USUARIO.eh_equipe && !["alunos", "intervencoes", "turmas", "avisos", "duvidas", "social", "mapa"].includes(estado.secao)) location.hash = "alunos";
    });

    // ------------------------------------------------------------------
    // "Pergunte ao Atlas" (menu ⋮ de cada gráfico do Dashboard)
    // ------------------------------------------------------------------
    const rotuloSelecao = id => { const s = $(`#${id}`); return s ? s.options[s.selectedIndex].text : ""; };
    function perguntaDoGrafico(grafico) {
        const curso = estado.curso ? ` do curso de ${estado.curso}` : "";
        const minus = t => t.charAt(0).toLowerCase() + t.slice(1);
        switch (grafico) {
            case "distribuicao":
                return `Analise o gráfico de distribuição de ${minus(rotuloSelecao("distX"))} dos alunos${curso}: como eles estão distribuídos e o que isso indica sobre o risco de evasão?`;
            case "proporcao":
                return `Analise a proporção de alunos por ${$("#proporcaoDados").value === "curso" ? "curso" : "nível de risco"}${curso}. Quais grupos pedem mais atenção?`;
            case "histograma":
                return `Analise o histograma de ${minus(rotuloSelecao("histX"))} dos alunos${curso}: onde eles se concentram e quais faixas preocupam?`;
        }
        return "";
    }
    document.addEventListener("click", e => {
        const botao = e.target.closest("[data-acoes-grafico]");
        if (botao) {
            e.stopPropagation();
            abrirMenu(botao, botao.parentElement.querySelector(".menu-grafico"));
            return;
        }
        const opcao = e.target.closest("[data-perguntar-atlas]");
        if (!opcao) return;
        fecharMenu();
        const pergunta = perguntaDoGrafico(opcao.dataset.perguntarAtlas);
        if (!pergunta || !window.SIMPA_ATLAS) return;
        location.hash = "atlas";
        window.SIMPA_ATLAS.perguntar(pergunta);
    });

    $("#sincronizar").addEventListener("click", async e => {
        const b = e.currentTarget;
        b.classList.add("girando");
        await Promise.all([
            USUARIO.eh_equipe ? carregarResumo() : null,
            USUARIO.eh_equipe ? carregarAlunos() : null,
            USUARIO.eh_equipe && intervencoesCarregadas ? carregarIntervencoes() : null,
            window.SIMPA_EXTRAS ? window.SIMPA_EXTRAS.atualizar() : null,
        ]);
        b.classList.remove("girando");
        toast("Dados sincronizados.", "sucesso");
    });

    // ------------------------------------------------------------------
    // Modais
    // ------------------------------------------------------------------
    let focoAnterior = null;
    function abrirModal(id) {
        focoAnterior = document.activeElement;
        const fundo = $(id);
        const jaAberto = !fundo.hidden && !fundo._saida;
        if (!jaAberto) $(".modal", fundo).getAnimations().forEach(anim => anim.cancel());
        mostrar(fundo, [{ opacity: 0 }, { opacity: 1 }]);
        if (!jaAberto) animar($(".modal", fundo), [{ opacity: 0, transform: "translateY(10px) scale(0.96)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        const alvo = $(`${id} input:not([type=hidden])`) || $(`${id} [data-fechar]`);
        if (alvo) alvo.focus();
    }
    function fecharModais() {
        if (!$("#modalRisco").hidden) encerrarAtlasNoRisco();
        $$(".modal-fundo").forEach(m => {
            if (m.hidden || m._saida) return;
            animar($(".modal", m), [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(6px) scale(0.97)" }], { duration: M.DUR.rapido, easing: M.CURVA.entrada, fill: "forwards" });
            ocultar(m, [{ opacity: 1 }, { opacity: 0 }], () => { const mod = $(".modal", m); mod && mod.getAnimations().forEach(a => a.cancel()); });
        });
        if (focoAnterior) focoAnterior.focus();
    }
    $$(".modal-fundo").forEach(m => m.addEventListener("click", e => {
        if (e.target === m || e.target.closest("[data-fechar]")) fecharModais();
    }));

    // Análise de risco (componente "Opção" do protótipo): aluno, status e motivos coloridos
    // pela gravidade — vermelho para crítico, roxo para atenção.
    let requisicaoRisco = 0;
    async function abrirRisco(aluno) {
        if (!aluno) return;
        const id = ++requisicaoRisco;
        $("#riscoAvatar").textContent = iniciais(aluno.nome);
        $("#riscoNome").textContent = aluno.nome;
        $("#riscoRa").textContent = aluno.matricula || "";
        const selo = $("#riscoStatus");
        selo.className = `selo ${CLASSE_STATUS[aluno.status] || "neutro"}`;
        $("span", selo).textContent = aluno.status || "—";
        const lista = $("#riscoMotivos");
        lista.innerHTML = `<li class="neutro"><span>Calculando análise de risco…</span></li>`;
        encerrarAtlasNoRisco();
        riscoAtlas.aluno = aluno;
        riscoAtlas.motivos = [];
        riscoAtlas.recomendacoes = [];
        $("#riscoDica").hidden = true;
        abrirModal("#modalRisco");
        try {
            const r = await api(`/api/risco/${aluno.id}/`);
            if (id !== requisicaoRisco) return;
            const alertas = r.alertas || (r.motivos || []).map(texto => ({ texto, gravidade: "atencao" }));
            riscoAtlas.motivos = r.motivos || alertas.map(a => a.texto);
            riscoAtlas.recomendacoes = r.recomendacoes || [];
            lista.innerHTML = alertas.length
                ? alertas.map(a => `<li class="${esc(a.gravidade)}"><span>${esc(a.texto)}</span></li>`).join("")
                : `<li class="neutro"><span>Sem alertas</span></li>`;
            cascata($$("li", lista));
            $("#riscoDica").hidden = !(alertas.length && window.SIMPA_ATLAS && window.SIMPA_ATLAS.consultar);
        } catch (_) {
            if (id === requisicaoRisco) lista.innerHTML = `<li class="critico"><span>Não foi possível carregar a análise de risco.</span></li>`;
        }
    }
    $("#riscoWhatsapp")?.addEventListener("click", () => {
        if (!riscoAtlas.aluno) return;
        const aluno = riscoAtlas.aluno;
        const motivo = (riscoAtlas.motivos || []).join("; ");
        const rec = (riscoAtlas.recomendacoes || [])[0] || "";
        fecharModais();
        window.SIMPA_EXTRAS?.abrirWhatsapp(aluno, { motivo, recomendacao: rec });
    });

    // "Pergunte ao Atlas" na análise de risco: ao selecionar o texto de um motivo, um popover oferece
    // perguntar ao Atlas ou copiar o trecho. A resposta aparece ali mesmo, abaixo dos motivos, e a
    // conversa fica salva no módulo Atlas ("Continuar no Atlas").
    const riscoAtlas = { aluno: null, consulta: null, token: 0, trecho: "" };
    const popoverRisco = $("#popoverRisco");
    const caixaAtlas = $("#riscoAtlas");
    const textoAtlas = $(".msg-texto", caixaAtlas);
    const pararAtlas = $("[data-parar]", caixaAtlas);
    const continuarAtlas = $("[data-continuar]", caixaAtlas);
    const notaAtlas = $("[data-nota]", caixaAtlas);

    function trechoNosMotivos() {
        const sel = window.getSelection();
        if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
        const range = sel.getRangeAt(0);
        if (!$("#riscoMotivos").contains(range.commonAncestorContainer)) return null;
        const texto = sel.toString().replace(/\s+/g, " ").trim();
        return texto ? { texto, range } : null;
    }
    function mostrarPopoverRisco(trecho) {
        const modal = $("#modalRisco .modal");
        const r = trecho.range.getBoundingClientRect();
        const m = modal.getBoundingClientRect();
        const aparecendo = popoverRisco.hidden;
        riscoAtlas.trecho = trecho.texto;
        popoverRisco.hidden = false;
        const largura = popoverRisco.offsetWidth;
        const x = Math.max(8, Math.min(r.left - m.left - 6, m.width - largura - 8));
        popoverRisco.style.left = `${x}px`;
        popoverRisco.style.top = `${r.top - m.top + modal.scrollTop - popoverRisco.offsetHeight - 10}px`;
        if (aparecendo) animar(popoverRisco, [{ opacity: 0, transform: "translateY(8px) scale(0.9)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.rapido });
    }
    const esconderPopoverRisco = () => { popoverRisco.hidden = true; };

    $("#riscoMotivos").addEventListener("mouseup", e => {
        setTimeout(() => {
            let trecho = trechoNosMotivos();
            const span = e.target.closest("li:not(.neutro) > span");
            if (!trecho && span) {
                // Um clique sem arrastar seleciona o motivo inteiro
                const range = document.createRange();
                range.selectNodeContents(span);
                const sel = window.getSelection();
                sel.removeAllRanges();
                sel.addRange(range);
                trecho = trechoNosMotivos();
            }
            if (trecho && window.SIMPA_ATLAS) mostrarPopoverRisco(trecho);
            else esconderPopoverRisco();
        }, 0);
    });
    document.addEventListener("selectionchange", () => {
        if (!popoverRisco.hidden && !trechoNosMotivos()) esconderPopoverRisco();
    });
    popoverRisco.addEventListener("mousedown", e => e.preventDefault());  // não desfaz a seleção
    window.addEventListener("keydown", e => {
        if (e.key === "Escape" && !popoverRisco.hidden) {
            e.stopPropagation();  // o primeiro Esc só fecha o popover
            esconderPopoverRisco();
            window.getSelection().removeAllRanges();
        }
    }, true);
    window.addEventListener("resize", esconderPopoverRisco);
    popoverRisco.addEventListener("click", async e => {
        const trecho = riscoAtlas.trecho;
        if (e.target.closest("[data-copiar]")) {
            esconderPopoverRisco();
            try {
                await navigator.clipboard.writeText(trecho);
                toast("Trecho copiado.", "sucesso");
            } catch (_) {
                toast("Não foi possível copiar o trecho.", "erro");
            }
        } else if (e.target.closest("[data-perguntar]")) {
            perguntarAoAtlasNoRisco(trecho);
        }
    });

    function statusAtlasNoRisco(texto) {
        const s = $(".atlas-status", caixaAtlas);
        if (texto === null) { s.hidden = true; return; }
        $(".atlas-status-texto", s).textContent = texto;
        s.hidden = false;
    }
    function rodapeAtlasNoRisco({ nota = "", parar = false, conversa = null } = {}) {
        notaAtlas.textContent = nota;
        pararAtlas.hidden = !parar;
        pararAtlas.disabled = false;
        continuarAtlas.hidden = !conversa;
        if (conversa) continuarAtlas.dataset.conversa = conversa;
    }
    // Para a resposta (se houver) e esconde a caixa: ao fechar o modal ou trocar de aluno
    function encerrarAtlasNoRisco() {
        riscoAtlas.token += 1;
        if (riscoAtlas.consulta) riscoAtlas.consulta.parar();
        riscoAtlas.consulta = null;
        esconderPopoverRisco();
        caixaAtlas.hidden = true;
    }

    function perguntarAoAtlasNoRisco(trecho) {
        const atlas = window.SIMPA_ATLAS;
        const aluno = riscoAtlas.aluno;
        esconderPopoverRisco();
        window.getSelection().removeAllRanges();
        if (!trecho || !aluno) return;
        if (!atlas || !atlas.consultar) { toast("O Atlas não está disponível agora.", "erro"); return; }
        encerrarAtlasNoRisco();
        $("#riscoDica").hidden = true;
        const token = riscoAtlas.token;
        const atual = () => token === riscoAtlas.token;
        const pergunta = `Na análise de risco de ${aluno.nome}${aluno.matricula ? ` (matrícula ${aluno.matricula})` : ""}, ` +
            `aparece: "${trecho}". O que isso indica e qual intervenção você recomenda? Responda em poucas linhas.`;
        let texto = "";
        textoAtlas.innerHTML = "";
        rodapeAtlasNoRisco({ parar: true });
        statusAtlasNoRisco(`Analisando ${aluno.nome}`);
        caixaAtlas.hidden = false;
        if (!semMovimento()) {
            const altura = caixaAtlas.offsetHeight;
            animar(caixaAtlas, [{ opacity: 0, height: "0px", marginTop: "-24px", overflow: "hidden" },
                                { opacity: 1, height: `${altura}px`, marginTop: "0px", overflow: "hidden" }], { duration: M.DUR.medio, easing: M.CURVA.saida });
        }
        riscoAtlas.consulta = atlas.consultar(pergunta, {
            aoTexto: trechoNovo => {
                if (!atual()) return;
                if (!texto) statusAtlasNoRisco(null);
                const noFim = textoAtlas.scrollHeight - textoAtlas.scrollTop - textoAtlas.clientHeight < 40;
                texto += trechoNovo;
                atlas.renderizar(textoAtlas, texto, true);
                if (noFim) textoAtlas.scrollTop = textoAtlas.scrollHeight;
            },
            aoFim: (mensagem, conversa) => {
                if (!atual()) return;
                riscoAtlas.consulta = null;
                statusAtlasNoRisco(null);
                if (typeof mensagem.texto === "string") texto = mensagem.texto;
                atlas.renderizar(textoAtlas, texto || "_Você parou a resposta antes de o Atlas escrever._", false);
                rodapeAtlasNoRisco({ nota: mensagem.interrompida ? "Resposta interrompida" : "", conversa: conversa && conversa.id });
            },
            aoErro: motivo => {
                if (!atual()) return;
                riscoAtlas.consulta = null;
                statusAtlasNoRisco(null);
                atlas.renderizar(textoAtlas, `_${motivo}_`, false);
                rodapeAtlasNoRisco();
            },
        });
    }
    pararAtlas.addEventListener("click", () => {
        if (!riscoAtlas.consulta) return;
        riscoAtlas.consulta.parar();
        pararAtlas.disabled = true;
        notaAtlas.textContent = "Parando…";
    });
    continuarAtlas.addEventListener("click", () => {
        const id = continuarAtlas.dataset.conversa;
        fecharModais();
        location.hash = id ? `atlas/${id}` : "atlas";
    });

    // Novo / editar aluno (API REST /api/estudantes/, requer usuário autenticado)
    let alunoEmEdicao = null;
    function abrirFormularioAluno(aluno = null) {
        if (aluno && estado.fonte === "demo") {
            toast("Os alunos de demonstração não podem ser editados. Cadastre ou importe alunos reais.", "erro");
            return;
        }
        alunoEmEdicao = aluno;
        const f = $("#formAluno");
        f.reset();
        $$("[data-erro]", f).forEach(e => { e.textContent = ""; });
        $("#alunoTitulo").textContent = aluno ? "Editar aluno" : "Novo aluno";
        $("#alunoSubtitulo").textContent = aluno
            ? "Os dados serão atualizados no banco de dados."
            : "Os dados serão registrados no banco de dados.";
        if (aluno) {
            f.nome.value = aluno.nome; f.matricula.value = aluno.matricula;
            f.email.value = aluno.email || "";
            if (f.telefone) f.telefone.value = aluno.telefone || "";
            f.curso.value = aluno.curso;
        } else if (estado.curso) {
            f.curso.value = estado.curso;
        }
        abrirModal("#modalAluno");
    }
    $("#novoAluno").addEventListener("click", () => abrirFormularioAluno());

    $("#formAluno").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            nome: f.nome.value.trim(), matricula: f.matricula.value.trim(),
            email: f.email.value.trim(), curso: f.curso.value.trim(),
        };
        let valido = true;
        for (const [k, v] of Object.entries(corpo)) {
            if (!v) { $(`[data-erro="${k}"]`, f).textContent = "Campo obrigatório."; valido = false; }
        }
        if (f.telefone) corpo.telefone = f.telefone.value.trim();
        if (corpo.email && !f.email.checkValidity()) { $('[data-erro="email"]', f).textContent = "Informe um e-mail válido."; valido = false; }
        if (!valido) return;

        const botao = $("#salvarAluno");
        botao.disabled = true;
        try {
            const url = alunoEmEdicao ? `/api/estudantes/${alunoEmEdicao.id}/` : "/api/estudantes/";
            await api(url, {
                method: alunoEmEdicao ? "PATCH" : "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
                body: JSON.stringify(corpo),
            });
            fecharModais();
            toast(alunoEmEdicao ? "Dados do aluno atualizados." : "Aluno cadastrado com sucesso.", "sucesso");
            await Promise.all([carregarResumo(), carregarAlunos()]);
        } catch (err) {
            if (err.status === 401 || err.status === 403) {
                $('[data-erro="geral"]', f).textContent = "Entre com uma conta autorizada (Django Admin) para cadastrar ou editar alunos.";
            } else if (err.dados && typeof err.dados === "object") {
                for (const [k, v] of Object.entries(err.dados)) {
                    const alvo = $(`[data-erro="${k}"]`, f) || $('[data-erro="geral"]', f);
                    alvo.textContent = Array.isArray(v) ? v.join(" ") : String(v);
                }
            } else {
                $('[data-erro="geral"]', f).textContent = "Não foi possível salvar. Tente novamente.";
            }
        } finally {
            botao.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // Intervenções — quadros SEUS ALUNOS (sem intervenção) e EM INTERVENÇÃO
    // ------------------------------------------------------------------
    const QUADROS = {
        livres: { filtro: "sem", status: "", ordenar: "-risco", lista: null, selecionados: new Map(), req: 0 },
        ativos: { filtro: "com", status: "", ordenar: "-risco", lista: null, selecionados: new Map(), req: 0 },
    };
    let intervencoesCarregadas = false;
    const cartaoQuadro = q => $(`[data-quadro="${q}"]`);
    const linhasQuadro = q => $("[data-linhas]", cartaoQuadro(q));
    const MSG_LOGIN_INTERVENCAO = "Entre com uma conta autorizada (Django Admin) para registrar intervenções.";

    async function carregarQuadro(q, animarEntrada = true) {
        const cfg = QUADROS[q], linhas = linhasQuadro(q);
        const id = ++cfg.req;
        const params = new URLSearchParams({ intervencao: cfg.filtro, ordenar: cfg.ordenar, por_pagina: 0 });
        if (estado.busca) params.set("busca", estado.busca);
        if (cfg.status) params.set("status", cfg.status);
        if (estado.curso) params.set("curso", estado.curso);
        linhas.classList.add("carregando");
        try {
            const dados = await api(`/api/painel/alunos/?${params}`);
            if (id !== cfg.req) return;
            cfg.lista = dados;
            estado.fonte = dados.fonte;
            if (!estado.cursos.length) estado.cursos = dados.cursos;
            // A seleção só guarda quem continua no quadro
            const presentes = new Set(dados.resultados.map(a => a.id));
            for (const k of [...cfg.selecionados.keys()]) if (!presentes.has(k)) cfg.selecionados.delete(k);
            renderizarQuadro(q, animarEntrada);
        } catch (_) {
            if (id === cfg.req) toast("Não foi possível carregar as intervenções.", "erro");
        } finally {
            if (id === cfg.req) linhas.classList.remove("carregando");
        }
    }
    function carregarIntervencoes(animarEntrada = true) {
        intervencoesCarregadas = true;
        return Promise.all(Object.keys(QUADROS).map(q => carregarQuadro(q, animarEntrada)));
    }

    const dataCurta = iso => { const [a, m, d] = String(iso).split("-"); return d ? `${d}/${m}/${a}` : iso; };
    function celulaQuadro(q, a) {
        if (q === "livres") {
            const an = a.analise || { texto: "Sem alertas", gravidade: "neutro" };
            return `<span class="analise ${esc(an.gravidade)}" title="${esc(an.texto)}">${esc(an.texto)}</span>`;
        }
        const i = a.intervencao || {};
        if (!i.tipo) return `<span class="intervencao-celula"><span class="pendente">Não registrada</span></span>`;
        const detalhe = [i.responsavel, i.prazo ? `até ${dataCurta(i.prazo)}` : ""].filter(Boolean).join(" · ");
        return `<span class="intervencao-celula" title="${esc([i.tipo, detalhe].filter(Boolean).join(" — "))}">
            <span>${esc(i.tipo)}</span>${detalhe ? `<span class="detalhe">${esc(detalhe)}</span>` : ""}</span>`;
    }

    function renderizarQuadro(q, animarEntrada = true) {
        const cfg = QUADROS[q], d = cfg.lista, cartao = cartaoQuadro(q);
        // Chips de status
        const c = d.contagens;
        const chips = [["", "Todos", c.todos], ["critico", "Crítico", c.critico], ["atencao", "Atenção", c.atencao], ["regular", "Regular", c.regular]];
        if (c.sem_dados) chips.push(["sem_dados", "Sem dados", c.sem_dados]);
        $("[data-chips]", cartao).innerHTML = chips.map(([v, r, n]) =>
            `<button type="button" role="tab" class="chip ${cfg.status === v ? "ativo" : ""}" aria-selected="${cfg.status === v}" data-status="${v}"><span>${r} · ${n}</span></button>`).join("");
        // Cabeçalho ordenável
        const campo = cfg.ordenar.replace("-", ""), desc = cfg.ordenar.startsWith("-");
        $$(".ordenavel", cartao).forEach(b => {
            const ativo = b.dataset.ordenar === campo;
            b.classList.toggle("ativo", ativo);
            b.classList.toggle("crescente", ativo && !desc);
            b.setAttribute("aria-sort", ativo ? (desc ? "descending" : "ascending") : "none");
        });
        // Linhas
        const linhas = linhasQuadro(q);
        if (!d.resultados.length) {
            const filtrado = estado.busca || cfg.status || estado.curso;
            linhas.innerHTML = `<p class="tabela-vazia">${filtrado ? "Nenhum aluno encontrado com os filtros atuais."
                : q === "ativos" ? "Nenhum aluno em intervenção."
                : "Todos os alunos estão em intervenção."}</p>`;
        } else {
            linhas.innerHTML = d.resultados.map((a, i) => `${i ? '<div class="separador" style="margin:16px 0"></div>' : ""}
                <div class="tabela-linha linha-intervencao" role="row" data-id="${a.id}">
                    <span><input type="checkbox" class="caixa" data-selecionar="${a.id}" ${cfg.selecionados.has(a.id) ? "checked" : ""} aria-label="Selecionar ${esc(a.nome)}"></span>
                    <div class="aluno-celula">
                        <span class="avatar-aluno" aria-hidden="true">${esc(iniciais(a.nome))}</span>
                        <div class="aluno-textos">
                            <button type="button" class="aluno-nome" data-risco="${a.id}" title="Ver análise de risco">${esc(a.nome)}</button>
                            <span class="aluno-ra">${esc(a.matricula)}</span>
                        </div>
                    </div>
                    ${celulaQuadro(q, a)}
                    <span class="risco-celula">
                        <span class="barra-risco" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${a.risco}" aria-label="Risco"><i style="width:${a.risco}%;background:${COR_STATUS[a.status]}"></i></span>
                        <span>${a.nivel === "SEM DADOS" ? "—" : a.risco + "%"}</span>
                    </span>
                    <span><span class="selo ${CLASSE_STATUS[a.status]}"><span>${esc(a.status)}</span></span></span>
                    <span class="acoes-celula"><button type="button" class="botao-acoes" data-acoes="${a.id}" aria-label="Ações para ${esc(a.nome)}" aria-haspopup="menu" aria-expanded="false">${iconeAcoes()}</button></span>
                </div>`).join("") + '<div class="separador" style="margin-top:16px"></div>';
        }
        atualizarSelecaoQuadro(q);
        if (animarEntrada) animarLinhas(linhas);
    }

    function atualizarSelecaoQuadro(q) {
        const cfg = QUADROS[q], cartao = cartaoQuadro(q), itens = cfg.lista ? cfg.lista.resultados : [];
        const marcados = itens.filter(a => cfg.selecionados.has(a.id)).length;
        const todos = $("[data-selecionar-todos]", cartao);
        todos.checked = itens.length > 0 && marcados === itens.length;
        todos.indeterminate = marcados > 0 && marcados < itens.length;
        const n = cfg.selecionados.size;
        $("[data-exportar-texto]", cartao).textContent = n ? `Exportar (${n})` : "Exportar";
    }

    const alunoDoQuadro = (q, id) => (QUADROS[q].lista?.resultados || []).find(a => a.id === Number(id));

    Object.keys(QUADROS).forEach(q => {
        const cfg = QUADROS[q], cartao = cartaoQuadro(q), linhas = linhasQuadro(q);
        $("[data-chips]", cartao).addEventListener("click", e => {
            const chip = e.target.closest(".chip");
            if (!chip) return;
            cfg.status = chip.dataset.status;
            carregarQuadro(q);
        });
        $$(".ordenavel", cartao).forEach(b => b.addEventListener("click", () => {
            cfg.ordenar = proximaOrdem(cfg.ordenar, b.dataset.ordenar);
            carregarQuadro(q);
        }));
        $("[data-selecionar-todos]", cartao).addEventListener("change", e => {
            (cfg.lista?.resultados || []).forEach(a => { if (e.target.checked) cfg.selecionados.set(a.id, a); else cfg.selecionados.delete(a.id); });
            $$("[data-selecionar]", linhas).forEach(c => { c.checked = e.target.checked; });
            atualizarSelecaoQuadro(q);
        });
        linhas.addEventListener("change", e => {
            const id = Number(e.target.dataset.selecionar);
            if (!id) return;
            if (e.target.checked) cfg.selecionados.set(id, alunoDoQuadro(q, id)); else cfg.selecionados.delete(id);
            atualizarSelecaoQuadro(q);
        });
        linhas.addEventListener("click", e => {
            const nome = e.target.closest("[data-risco]");
            if (nome) { abrirRisco(alunoDoQuadro(q, nome.dataset.risco)); return; }
            const botao = e.target.closest("[data-acoes]");
            if (!botao) return;
            const aluno = alunoDoQuadro(q, botao.dataset.acoes);
            const opcoes = [
                { rotulo: "Ver análise de risco", executar: () => abrirRisco(aluno) },
                { rotulo: "Enviar aviso no WhatsApp", executar: () => window.SIMPA_EXTRAS?.abrirWhatsapp(aluno) },
            ];
            if (q === "livres") {
                opcoes.push({ rotulo: "Colocar em intervenção", executar: () => colocarEmIntervencao(aluno) });
            } else {
                opcoes.push({ rotulo: aluno.intervencao?.tipo ? "Editar intervenção" : "Registrar intervenção", executar: () => abrirNovaIntervencao([aluno.id], aluno.intervencao) });
                opcoes.push({ rotulo: "Encerrar intervenção", executar: () => encerrarIntervencao(aluno) });
            }
            abrirMenuLinha(botao, opcoes);
        });
        $("[data-exportar]", cartao).addEventListener("click", () => abrirExportacao(q));
    });

    function linhasCsvIntervencao(q) {
        const cfg = QUADROS[q];
        const dados = cfg.selecionados.size ? [...cfg.selecionados.values()] : (cfg.lista?.resultados || []);
        if (q === "livres") {
            const linhas = [["Aluno", "Matrícula", "Curso", "Análise", "Risco (%)", "Status"]];
            dados.forEach(a => linhas.push([a.nome, a.matricula, a.curso, a.analise?.texto ?? "", a.risco, a.status]));
            return linhas;
        }
        const linhas = [["Aluno", "Matrícula", "Curso", "Intervenção", "Responsável", "Prazo", "Risco (%)", "Status"]];
        dados.forEach(a => {
            const i = a.intervencao || {};
            linhas.push([a.nome, a.matricula, a.curso, i.tipo || "Não registrada", i.responsavel || "", i.prazo ? dataCurta(i.prazo) : "", a.risco, a.status]);
        });
        return linhas;
    }

    // Recarrega os dois quadros e destaca as linhas que mudaram de lugar.
    async function recarregarDestacando(q, ids) {
        await carregarIntervencoes(false);
        ids.forEach(id => {
            const linha = $(`.tabela-linha[data-id="${id}"]`, linhasQuadro(q));
            if (!linha) return;
            animar(linha, [{ backgroundColor: "rgba(37, 99, 235, 0.2)" }, { backgroundColor: "rgba(37, 99, 235, 0)" }], { duration: M.DUR.grafico, easing: M.CURVA.saida });
            if (ids.length === 1) linha.scrollIntoView({ block: "nearest", behavior: semMovimento() ? "auto" : "smooth" });
        });
    }

    // Grava (ou atualiza) intervenções.
    async function registrarIntervencao(corpo) {
        await api("/api/painel/intervencoes/", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify(corpo),
        });
        corpo.alunos.forEach(id => QUADROS.livres.selecionados.delete(id));
        await recarregarDestacando("ativos", corpo.alunos);
    }

    // Encerra intervenções: os alunos voltam para SEUS ALUNOS.
    async function encerrarIntervencoes(ids) {
        await api("/api/painel/intervencoes/encerrar/", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify({ alunos: ids }),
        });
        ids.forEach(id => QUADROS.ativos.selecionados.delete(id));
        await recarregarDestacando("livres", ids);
    }

    async function encerrarIntervencao(aluno) {
        try {
            await encerrarIntervencoes([aluno.id]);
            toast(`A intervenção de ${aluno.nome} foi encerrada.`, "sucesso");
        } catch (err) {
            toast(err.status === 401 || err.status === 403 ? MSG_LOGIN_INTERVENCAO : "Não foi possível encerrar a intervenção.", "erro");
        }
    }

    async function colocarEmIntervencao(aluno) {
        try {
            await registrarIntervencao({ alunos: [aluno.id] });
            toast(`${aluno.nome} foi colocado sob intervenção.`, "sucesso");
        } catch (err) {
            toast(err.status === 401 || err.status === 403 ? MSG_LOGIN_INTERVENCAO : "Não foi possível colocar o aluno sob intervenção.", "erro");
        }
    }

    // ---- Arrastar e soltar entre os quadros -------------------------------------------
    // SEUS ALUNOS → EM INTERVENÇÃO coloca o aluno sob intervenção ("Não registrada");
    // EM INTERVENÇÃO → SEUS ALUNOS encerra a intervenção. Arrasta a linha sob o
    // ponteiro ou, se ela estiver marcada, todas as marcadas do mesmo quadro.
    const OUTRO_QUADRO = { livres: "ativos", ativos: "livres" };
    const zonaDoQuadro = q => $("[data-zona]", cartaoQuadro(q));
    let arraste = null;
    Object.keys(QUADROS).forEach(q => linhasQuadro(q).addEventListener("pointerdown", e => {
        if (e.button !== 0 || e.pointerType === "touch") return;  // no toque, o menu da linha substitui o arraste
        if (e.target.closest("input, button, a")) return;
        const linha = e.target.closest(".tabela-linha[data-id]");
        if (!linha) return;
        arraste = { de: q, para: OUTRO_QUADRO[q], linha, id: Number(linha.dataset.id), x0: e.clientX, y0: e.clientY, ativo: false };
    }));
    document.addEventListener("pointermove", e => {
        if (!arraste) return;
        if (!arraste.ativo) {
            if (Math.hypot(e.clientX - arraste.x0, e.clientY - arraste.y0) < 6) return;
            iniciarArraste();
        }
        e.preventDefault();
        moverArraste(e.clientX, e.clientY);
    });
    document.addEventListener("pointerup", () => { if (arraste) (arraste.ativo ? soltarArraste() : (arraste = null)); });
    document.addEventListener("pointercancel", () => { if (arraste) (arraste.ativo ? soltarArraste(true) : (arraste = null)); });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && arraste && arraste.ativo) soltarArraste(true); });

    function iniciarArraste() {
        const cfg = QUADROS[arraste.de];
        arraste.ids = cfg.selecionados.has(arraste.id) ? [...cfg.selecionados.keys()] : [arraste.id];
        arraste.ativo = true;
        fecharMenu();
        getSelection && getSelection().removeAllRanges();
        document.body.classList.add("arrastando");
        const r = arraste.linha.getBoundingClientRect();
        // Cópia da linha com a largura exata da original: o respiro de 12px do
        // protótipo fica igual dos dois lados (caixa de seleção e botão de ações).
        const copia = arraste.linha.cloneNode(true);
        copia.removeAttribute("data-id");
        copia.style.width = `${r.width}px`;
        const caixa = $("input.caixa", copia);
        if (caixa) caixa.checked = true;
        const fantasma = document.createElement("div");
        fantasma.className = "linha-fantasma";
        fantasma.setAttribute("aria-hidden", "true");
        fantasma.appendChild(copia);
        if (arraste.ids.length > 1) fantasma.insertAdjacentHTML("beforeend", `<span class="contador">${arraste.ids.length}</span>`);
        document.body.appendChild(fantasma);
        arraste.dx = arraste.x0 - r.left + 13;  // 12px de respiro + 1px de borda
        arraste.dy = arraste.y0 - r.top + 13;
        arraste.origem = { x: r.left - 13, y: r.top - 13 };
        arraste.fantasma = fantasma;
        arraste.ids.forEach(id => { const l = $(`.tabela-linha[data-id="${id}"]`, linhasQuadro(arraste.de)); l && l.classList.add("origem-arraste"); });
        animar(fantasma, [{ opacity: 0.6, boxShadow: "0 0 0 rgba(0, 0, 0, 0)" }, { opacity: 1, boxShadow: "0 16px 40px rgba(0, 0, 0, 0.45)" }], { duration: M.DUR.rapido });
        mostrarZonaSoltar(arraste.para);
        rolarDuranteArraste();
    }

    function mostrarZonaSoltar(q) {
        // A área cobre toda a lista do quadro de destino, com fundo translúcido (protótipo)
        const zona = zonaDoQuadro(q);
        zona.style.top = "0px";
        mostrar(zona, [{ opacity: 0, transform: "scale(0.98)" }, { opacity: 1, transform: "none" }]);
    }

    function moverArraste(x, y) {
        arraste.x = x; arraste.y = y;
        arraste.fantasma.style.transform = `translate(${x - arraste.dx}px, ${y - arraste.dy}px)`;
        const r = cartaoQuadro(arraste.para).getBoundingClientRect();
        arraste.sobre = x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
        zonaDoQuadro(arraste.para).classList.toggle("sobre", arraste.sobre);
    }

    // Rola a página quando o ponteiro chega perto das bordas da janela
    function rolarDuranteArraste() {
        const passo = () => {
            if (!arraste || !arraste.ativo) return;
            const margem = 72, y = arraste.y ?? arraste.y0;
            const v = y > innerHeight - margem ? (y - (innerHeight - margem)) / 4 : y < margem ? -(margem - y) / 4 : 0;
            if (v) { scrollBy(0, v); moverArraste(arraste.x ?? arraste.x0, y); }
            arraste.quadro = requestAnimationFrame(passo);
        };
        arraste.quadro = requestAnimationFrame(passo);
    }

    async function soltarArraste(cancelar = false) {
        const { fantasma, ids, origem, quadro, para } = arraste;
        const soltou = !cancelar && arraste.sobre;
        cancelAnimationFrame(quadro);
        arraste = null;
        const zona = zonaDoQuadro(para);
        const atual = fantasma.style.transform;
        const encerrar = () => {
            fantasma.remove();
            $$(".origem-arraste").forEach(l => l.classList.remove("origem-arraste"));
            document.body.classList.remove("arrastando");
            zona.classList.remove("sobre");
            ocultar(zona, [{ opacity: 1 }, { opacity: 0 }]);
        };
        if (!soltou) {
            // Volta para o lugar de origem
            const anim = animar(fantasma, [{ transform: atual }, { transform: `translate(${origem.x}px, ${origem.y}px)` }], { duration: M.DUR.medio, fill: "forwards" });
            anim ? (anim.onfinish = encerrar) : encerrar();
            return;
        }
        animar(fantasma, [{ transform: atual, opacity: 1 }, { transform: `${atual} scale(0.94)`, opacity: 0 }], { duration: M.DUR.rapido, easing: M.CURVA.entrada, fill: "forwards" });
        setTimeout(() => { fantasma.remove(); }, semMovimento() ? 0 : 200);
        try {
            if (para === "ativos") {
                await registrarIntervencao({ alunos: ids });
                toast(ids.length === 1 ? "Aluno colocado sob intervenção." : `${ids.length} alunos colocados sob intervenção.`, "sucesso");
            } else {
                await encerrarIntervencoes(ids);
                toast(ids.length === 1 ? "Intervenção encerrada." : `Intervenção encerrada para ${ids.length} alunos.`, "sucesso");
            }
        } catch (err) {
            toast(err.status === 401 || err.status === 403 ? MSG_LOGIN_INTERVENCAO
                : para === "ativos" ? "Não foi possível colocar o aluno sob intervenção." : "Não foi possível encerrar a intervenção.", "erro");
        } finally {
            encerrar();
        }
    }

    // ---- Modal "Nova intervenção" ---------------------------------------------------
    const formIntervencao = $("#formIntervencao");
    const listaAlunosModal = $("#listaAlunosIntervencao");
    let alunosDoModal = [];
    const escolhidos = new Set();
    let intervencaoEmEdicao = false;

    function hojeMais(dias) {
        const d = new Date();
        d.setDate(d.getDate() + dias);
        return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    }

    function atualizarEscolhidos() {
        const nomes = alunosDoModal.filter(a => escolhidos.has(a.id)).map(a => a.nome);
        $("#escolherAlunosTexto").textContent = !nomes.length ? "Selecione os alunos"
            : nomes.length === 1 ? nomes[0] : `${nomes[0]} e +${nomes.length - 1}`;
        $("#escolherAlunos").classList.toggle("vazia", !nomes.length);
        const todos = $("#selecionarTodosIntervencao");
        todos.checked = alunosDoModal.length > 0 && escolhidos.size === alunosDoModal.length;
        todos.indeterminate = escolhidos.size > 0 && escolhidos.size < alunosDoModal.length;
        $$("[data-escolher]", listaAlunosModal).forEach(c => {
            c.checked = escolhidos.has(Number(c.dataset.escolher));
            c.closest(".item-aluno").setAttribute("aria-selected", c.checked);
        });
    }

    function renderizarAlunosDoModal() {
        $("#itensAlunosIntervencao").innerHTML = alunosDoModal.length ? alunosDoModal.map(a => `
            <label class="item-aluno" role="option" aria-selected="false">
                <span>
                    <input type="checkbox" class="caixa" data-escolher="${a.id}">
                    <span class="avatar-aluno" aria-hidden="true">${esc(iniciais(a.nome))}</span>
                    <span class="aluno-textos"><span class="aluno-nome-texto">${esc(a.nome)}</span><span class="aluno-ra">${esc(a.matricula)}</span></span>
                </span>
                <span class="selo ${CLASSE_STATUS[a.status]}"><span>${esc(a.status)}</span></span>
            </label>`).join("") : `<p class="vazio">Nenhum aluno em intervenção. Arraste alunos de SEUS ALUNOS até EM INTERVENÇÃO para registrar a intervenção deles aqui.</p>`;
        cascata($$("#itensAlunosIntervencao > .item-aluno"), { passo: 35, max: 8, recipiente: $("#itensAlunosIntervencao"),
            assinatura: alunosDoModal.map(a => a.id).join(",") });
        atualizarEscolhidos();
    }

    // Só quem já está EM INTERVENÇÃO pode ser escolhido: a intervenção é registrada
    // (tipo, responsável e prazo) para alunos que foram arrastados até o quadro.
    function preSelecionar(ids) {
        escolhidos.clear();
        if (ids) ids.forEach(id => escolhidos.add(id));
        else if (QUADROS.ativos.selecionados.size) QUADROS.ativos.selecionados.forEach((_, id) => escolhidos.add(id));
        else alunosDoModal.filter(a => !a.intervencao?.tipo).forEach(a => escolhidos.add(a.id));  // os "Não registrada"
        const presentes = new Set(alunosDoModal.map(a => a.id));
        [...escolhidos].forEach(id => { if (!presentes.has(id)) escolhidos.delete(id); });
    }

    async function abrirNovaIntervencao(ids = null, existente = null) {
        intervencaoEmEdicao = Boolean(existente && existente.tipo);
        formIntervencao.reset();
        $$("[data-erro]", formIntervencao).forEach(e => { e.textContent = ""; });
        $("#intervencaoTitulo").textContent = intervencaoEmEdicao ? "Editar intervenção" : "Nova intervenção";
        const tipo = $("#tipoIntervencao");
        tipo.value = existente && existente.tipo && [...tipo.options].some(o => o.value === existente.tipo) ? existente.tipo : tipo.options[0].value;
        tipo.sincronizar();
        formIntervencao.responsavel.value = (existente && existente.responsavel) || formIntervencao.dataset.responsavel || "";
        definirPrazo((existente && existente.prazo) || hojeMais(30));
        alunosDoModal = QUADROS.ativos.lista ? QUADROS.ativos.lista.resultados.slice() : [];
        preSelecionar(ids);
        delete $("#itensAlunosIntervencao").dataset.cascata;
        renderizarAlunosDoModal();
        abrirModal("#modalIntervencao");
        $("#escolherAlunos").focus();
        try {
            // Todos os alunos em intervenção (no curso filtrado), do maior risco para o menor
            const params = new URLSearchParams({ intervencao: "com", ordenar: "-risco", por_pagina: 0 });
            if (estado.curso) params.set("curso", estado.curso);
            alunosDoModal = (await api(`/api/painel/alunos/?${params}`)).resultados;
            preSelecionar(ids);
            renderizarAlunosDoModal();
        } catch (_) {
            $('[data-erro="alunos"]', formIntervencao).textContent = "Não foi possível carregar a lista de alunos.";
        }
    }
    $("#novaIntervencao").addEventListener("click", () => abrirNovaIntervencao());
    $("#escolherAlunos").addEventListener("click", e => abrirMenu(e.currentTarget, listaAlunosModal));
    listaAlunosModal.addEventListener("change", e => {
        if (e.target.id === "selecionarTodosIntervencao") {
            alunosDoModal.forEach(a => { if (e.target.checked) escolhidos.add(a.id); else escolhidos.delete(a.id); });
        } else if (e.target.dataset.escolher) {
            const id = Number(e.target.dataset.escolher);
            if (e.target.checked) escolhidos.add(id); else escolhidos.delete(id);
        }
        $('[data-erro="alunos"]', formIntervencao).textContent = "";
        atualizarEscolhidos();
    });

    // ---- Calendário do prazo de acompanhamento ------------------------------------
    const calendario = $("#calendarioPrazo");
    const botaoPrazo = $("#escolherPrazo");
    const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
    const isoDe = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const dataDe = iso => { const [a, m, d] = iso.split("-").map(Number); return new Date(a, m - 1, d); };
    let mesVisivel = new Date();

    function definirPrazo(iso) {
        formIntervencao.prazo.value = iso || "";
        $("#prazoTexto").textContent = iso ? dataCurta(iso) : "dd/mm/aaaa";
        botaoPrazo.classList.toggle("vazia", !iso);
        $('[data-erro="prazo"]', formIntervencao).textContent = "";
    }

    function desenharCalendario(focoIso = null) {
        const ano = mesVisivel.getFullYear(), mes = mesVisivel.getMonth();
        $("#calendarioMes").textContent = `${MESES[mes][0].toUpperCase()}${MESES[mes].slice(1)} de ${ano}`;
        const hoje = isoDe(new Date()), escolhido = formIntervencao.prazo.value;
        const vazios = new Date(ano, mes, 1).getDay(), total = new Date(ano, mes + 1, 0).getDate();
        const dias = Array.from({ length: total }, (_, i) => isoDe(new Date(ano, mes, i + 1)));
        const alvo = [focoIso, escolhido, hoje].find(d => d && dias.includes(d) && d >= hoje) || dias.find(d => d >= hoje) || dias[0];
        let html = "";
        for (let i = 0; i < vazios + total; i += 7) {
            html += '<div class="calendario-linha" role="row">';
            for (let j = i; j < i + 7; j++) {
                const iso = dias[j - vazios];
                if (!iso) { html += '<span role="gridcell"></span>'; continue; }
                const passado = iso < hoje;
                html += `<span role="gridcell"><button type="button" class="dia ${iso === hoje ? "hoje" : ""} ${iso === escolhido ? "selecionado" : ""}"
                    data-dia="${iso}" tabindex="${iso === alvo ? 0 : -1}" aria-pressed="${iso === escolhido}" ${passado ? "disabled" : ""}
                    aria-label="${Number(iso.slice(8))} de ${MESES[mes]} de ${ano}${iso === hoje ? " (hoje)" : ""}"><span>${Number(iso.slice(8))}</span></button></span>`;
            }
            html += "</div>";
        }
        $("#calendarioDias").innerHTML = html;
        // Não deixa voltar para meses inteiramente no passado
        $('[data-mes="-1"]', calendario).disabled = isoDe(new Date(ano, mes, 0)) < hoje;
        return $(`[data-dia="${alvo}"]`, calendario);
    }

    function posicionarCalendario() {
        // Abre abaixo do campo ou, se não couber na janela, acima dele.
        const campo = botaoPrazo.parentElement;
        calendario.style.top = `${botaoPrazo.offsetTop + botaoPrazo.offsetHeight + 8}px`;
        calendario.style.bottom = "auto";
        if (calendario.getBoundingClientRect().bottom > innerHeight - 8) {
            calendario.style.top = "auto";
            calendario.style.bottom = `${campo.offsetHeight - botaoPrazo.offsetTop + 8}px`;
        }
    }

    botaoPrazo.addEventListener("click", () => {
        const atual = formIntervencao.prazo.value;
        mesVisivel = atual ? dataDe(atual) : new Date();
        mesVisivel.setDate(1);
        const foco = desenharCalendario();
        abrirMenu(botaoPrazo, calendario);
        if (calendario.hidden) return;
        posicionarCalendario();
        foco && foco.focus();
    });
    calendario.addEventListener("click", e => {
        const navegar = e.target.closest("[data-mes]");
        if (navegar) {
            mesVisivel = new Date(mesVisivel.getFullYear(), mesVisivel.getMonth() + Number(navegar.dataset.mes), 1);
            desenharCalendario();
            return;
        }
        const dia = e.target.closest("[data-dia]");
        const atalho = e.target.closest("[data-prazo]");
        if (!dia && !atalho) return;
        definirPrazo(dia ? dia.dataset.dia : atalho.dataset.prazo === "hoje" ? isoDe(new Date()) : "");
        fecharMenu();
        botaoPrazo.focus();
    });
    // Teclado: setas (dia/semana), PageUp/PageDown (mês), Home/End (início/fim da semana)
    $("#calendarioDias").addEventListener("keydown", e => {
        const atual = e.target.closest("[data-dia]");
        if (!atual) return;
        const d = dataDe(atual.dataset.dia);
        const passos = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -d.getDay(), End: 6 - d.getDay() };
        if (e.key in passos) d.setDate(d.getDate() + passos[e.key]);
        else if (e.key === "PageUp" || e.key === "PageDown") d.setMonth(d.getMonth() + (e.key === "PageUp" ? -1 : 1));
        else return;
        e.preventDefault();
        if (isoDe(d) < isoDe(new Date())) return;
        mesVisivel = new Date(d.getFullYear(), d.getMonth(), 1);
        const foco = desenharCalendario(isoDe(d));
        foco && foco.focus();
    });

    formIntervencao.addEventListener("submit", async e => {
        e.preventDefault();
        $$("[data-erro]", formIntervencao).forEach(x => { x.textContent = ""; });
        if (!escolhidos.size) { $('[data-erro="alunos"]', formIntervencao).textContent = "Selecione ao menos um aluno."; return; }
        const corpo = {
            alunos: [...escolhidos],
            tipo: $("#tipoIntervencao").value,
            responsavel: formIntervencao.responsavel.value.trim(),
            prazo: formIntervencao.prazo.value || null,
        };
        const botao = $("#salvarIntervencao");
        botao.disabled = true;
        try {
            await registrarIntervencao(corpo);
            fecharModais();
            const n = corpo.alunos.length;
            toast(intervencaoEmEdicao ? "Intervenção atualizada."
                : n === 1 ? "Intervenção registrada." : `Intervenção registrada para ${n} alunos.`, "sucesso");
            if (estado.secao !== "intervencoes") location.hash = "intervencoes";
        } catch (err) {
            if (err.status === 401 || err.status === 403) {
                $('[data-erro="geral"]', formIntervencao).textContent = MSG_LOGIN_INTERVENCAO;
            } else if (err.dados && typeof err.dados === "object") {
                for (const [k, v] of Object.entries(err.dados)) {
                    const alvo = $(`[data-erro="${k}"]`, formIntervencao) || $('[data-erro="geral"]', formIntervencao);
                    alvo.textContent = Array.isArray(v) ? v.join(" ") : String(v);
                }
            } else {
                $('[data-erro="geral"]', formIntervencao).textContent = "Não foi possível salvar a intervenção. Tente novamente.";
            }
        } finally {
            botao.disabled = false;
        }
    });

    // Utilidades compartilhadas com a tela GPS (gps.js) e Extras (extras.js)
    window.SIMPA_UTIL = { $, $$, esc, toast, api, csrf, iniciais, animar, cascata, cascataNovos, mostrar, ocultar, semMovimento, trocarIcones, M, entrar: M.entrar, sair: M.sair, trocar: M.trocar,
        abrirMenu, fecharMenu, abrirMenuLinha, abrirModal, fecharModais, aprimorarSelecao, estado };

    // Gráficos com o mesmo visual do Dashboard (o Atlas desenha os seus cartões com estas peças)
    window.SIMPA_GRAFICO = { COR, PALETA_CURSOS, COR_STATUS, ORDEM_STATUS, METRICAS, el, eixos, niceTicks, fmtTick,
        mostrarDica, esconderDica, linhaDica, semDados, abrirRisco };

    // Ganchos usados pelo Atlas (atlas.js)
    window.SIMPA_PAINEL = {
        // "Ver no Dashboard" de um gráfico do Atlas: mesmos eixos e curso do cartão
        focarGrafico(g) {
            const valor = (id, v) => { const s = $(id); if (s && v && [...s.options].some(o => o.value === v)) { s.value = v; s.sincronizar && s.sincronizar(); } };
            const nome = { distribuicao: "distribuicao", comparacao: "distribuicao", proporcao: "proporcao" }[g.grafico];
            if (!nome) return;
            if (nome === "distribuicao") valor("#distX", g.metrica);
            if (nome === "proporcao") valor("#proporcaoDados", g.agrupar);
            if ((g.curso || "") !== estado.curso && g.grafico !== "comparacao") definirCurso(g.curso || "");
            location.hash = "dashboard";
            const alvo = $(`#grafico${nome[0].toUpperCase()}${nome.slice(1)}`)?.closest(".cartao");
            setTimeout(() => {  // depois da troca de seção (hashchange)
                if (!alvo) return;
                alvo.scrollIntoView({ block: "center", behavior: semMovimento() ? "auto" : "smooth" });
                animar(alvo, [{ boxShadow: "0 0 0 2px rgba(37, 99, 235, 0.9)" }, { boxShadow: "0 0 0 2px rgba(37, 99, 235, 0)" }], { duration: 1400, delay: 300, easing: M.CURVA.saida });
            }, 80);
        },
    };

    // ------------------------------------------------------------------
    // Inicialização
    // ------------------------------------------------------------------
    try { if (localStorage.getItem("simpa.painelRecolhido") === "1") alternarPainel(true); } catch (_) { /* indisponível */ }
    irPara(location.hash.slice(1) || SECAO_PADRAO);
    if (USUARIO.eh_equipe) {
        carregarResumo();
        if (estado.secao !== "alunos") carregarAlunos();
    }
})();

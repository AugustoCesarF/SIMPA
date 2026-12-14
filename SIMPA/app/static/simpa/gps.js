/* SIMPA — Mapa do campus (módulo "Mapa" do trilho): mapa 3D (Mapbox GL JS) com localização em tempo real,
   blocos e serviços do Guia Acadêmico da UniEVANGÉLICA (campus Anápolis). */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
    const M = window.SIMPA_MOV;
    const CFG = window.SIMPA_MAPBOX || {};
    if (!U) return;
    const { $, $$, esc, toast, api, csrf, animar, semMovimento, trocarIcones } = U;

    const ESTILO = { mapa: "mapbox://styles/mapbox/standard", satelite: "mapbox://styles/mapbox/standard-satellite" };
    // Chips do protótipo: Todos, Cursos, Blocos e Serviços (serviços = tudo o que não é curso)
    const CATEGORIAS = [["todos", "Todos"], ["cursos", "Cursos"], ["blocos", "Blocos"], ["servicos", "Serviços"]];
    const ehServico = l => l.categoria !== "cursos";

    const estado = {
        dados: null,          // resposta de /api/campus/
        pontos: [],
        mapa: null,
        marcadores: new Map(), // id do ponto -> mapboxgl.Marker
        categoria: "todos",
        busca: "",
        selecionado: null,     // { ponto, local }
        tres_d: true,
        satelite: false,
        ajustando: false,
        // GPS
        observador: null,
        posicao: null,         // { lon, lat, precisao, direcao, velocidade, quando }
        seguir: false,
        direcaoBussola: null,
        usuario: null,         // marcador do usuário
        rota: null,            // { ponto, destino, partida, origem: [lon, lat], quando }
        partida: null,         // última origem escolhida (null = minha localização)
    };
    let carregando = null;

    // ------------------------------------------------------------------
    // Utilidades
    // ------------------------------------------------------------------
    const norm = t => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    function distancia(a, b) {  // metros (haversine)
        const R = 6371000, rad = x => x * Math.PI / 180;
        const dLat = rad(b[1] - a[1]), dLon = rad(b[0] - a[0]);
        const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dLon / 2) ** 2;
        return 2 * R * Math.asin(Math.sqrt(h));
    }
    const fmtDist = m => m < 1000 ? `${Math.round(m / 5) * 5} m` : `${(m / 1000).toFixed(1).replace(".", ",")} km`;
    const fmtTempo = s => s < 60 ? "menos de 1 min" : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
    const coord = p => [p.longitude, p.latitude];
    const noCampus = ([lon, lat]) => {
        const [o, s, l, n] = estado.dados.limites;
        return lon >= o && lon <= l && lat >= s && lat <= n;
    };
    // Estado do GPS: lido por leitores de tela e mostrado no título do botão "Centralizar"
    function definirEstado(texto, tipo = "") {
        const el = $("#gpsEstado");
        el.dataset.tipo = tipo;
        $("span", el).textContent = texto;
        $("#gpsLocalizar").title = `Minha localização — ${texto}`;
    }
    // "1" → "Piso 01"; mantém o que não for número (ex.: "Térreo")
    const piso = v => /^\d$/.test(String(v)) ? `0${v}` : v;
    function endereco(l, p, comBloco = true) {
        return [comBloco && p.nome, l.piso && `Piso ${piso(l.piso)}`, l.sala && `Sala ${l.sala}`].filter(Boolean).join(", ")
            || (comBloco ? p.nome : estado.dados.categorias[l.categoria]);
    }
    function aviso(html) {
        const el = $("#gpsAviso");
        if (html === null) { el.hidden = true; return; }
        el.innerHTML = `<p>${html}</p>`;
        el.hidden = false;
    }
    function alternarBotao(botao, ligado) {
        botao.setAttribute("aria-pressed", String(ligado));
        trocarIcones(botao, ligado);
    }
    function carregarRecurso(url, tipo) {
        return new Promise((ok, falha) => {
            const el = tipo === "css"
                ? Object.assign(document.createElement("link"), { rel: "stylesheet", href: url })
                : Object.assign(document.createElement("script"), { src: url });
            el.onload = ok; el.onerror = falha;
            document.head.appendChild(el);
        });
    }

    // ------------------------------------------------------------------
    // Abertura (carrega a biblioteca e os dados só quando a tela é aberta)
    // ------------------------------------------------------------------
    function abrir() {
        if (estado.mapa) { requestAnimationFrame(() => estado.mapa.resize()); return carregando; }
        if (!carregando) carregando = iniciar().catch(erro => {
            console.error(erro);
            carregando = null;
            aviso(erro && erro.message === "token"
                ? "O token do Mapbox não foi configurado. Defina <code>MAPBOX_TOKEN</code> no arquivo .env."
                : "Não foi possível carregar o mapa. Verifique a conexão com a internet e tente abrir a tela de novo.");
        });
        return carregando;
    }

    async function iniciar() {
        if (!CFG.token) throw new Error("token");
        const [dados] = await Promise.all([
            api("/api/campus/"),
            window.mapboxgl ? null : Promise.all([carregarRecurso(CFG.css, "css"), carregarRecurso(CFG.js, "js")]),
        ]);
        estado.dados = dados;
        estado.pontos = dados.pontos;
        $("#gpsAjustar").hidden = !dados.pode_ajustar;
        renderizarCategorias();
        renderizarLista();
        criarMapa();
    }

    // ------------------------------------------------------------------
    // Mapa 3D
    // ------------------------------------------------------------------
    // Mapa noturno no Modo escuro e diurno no Modo claro
    const presetDoTema = () => document.documentElement.dataset.tema === "claro" ? "day" : "night";
    document.addEventListener("simpa:tema", () => {
        try { estado.mapa && estado.mapa.setConfigProperty("basemap", "lightPreset", presetDoTema()); } catch (_) { /* estilo carregando */ }
    });

    function configEstilo() {
        return { basemap: { lightPreset: presetDoTema(), show3dObjects: estado.tres_d, showPointOfInterestLabels: false, showTransitLabels: false } };
    }

    function criarMapa() {
        const mapboxgl = window.mapboxgl;
        mapboxgl.accessToken = CFG.token;
        if (mapboxgl.supported && !mapboxgl.supported()) {
            aviso("Este navegador não tem suporte a WebGL 2, necessário para o mapa 3D.");
            return;
        }
        const c = estado.dados.centro;
        const mapa = new mapboxgl.Map({
            container: "mapaCampus",
            style: ESTILO.mapa,
            config: configEstilo(),
            center: [c.longitude, c.latitude],
            zoom: 16.5, pitch: 58, bearing: -18,
            language: "pt",
            attributionControl: { compact: true },
        });
        estado.mapa = mapa;
        // Bússola: a agulha acompanha a rotação do mapa
        const agulha = $("#gpsBussolaAgulha");
        const girarBussola = () => { agulha.style.transform = `rotate(${-mapa.getBearing()}deg)`; };
        mapa.on("rotate", girarBussola);
        girarBussola();
        mapa.on("style.load", () => { adicionarCamadas(); aviso(null); });
        mapa.on("error", e => {
            if (e && e.error && /access token|401|Unauthorized/i.test(String(e.error.message || e.error.status)))
                aviso("O Mapbox recusou o token de acesso. Confira o valor de <code>MAPBOX_TOKEN</code>.");
        });
        // Mexer no mapa com o mouse/dedo para de seguir a localização
        ["dragstart", "rotatestart", "pitchstart"].forEach(ev => mapa.on(ev, e => {
            if (e.originalEvent && estado.seguir) { estado.seguir = false; atualizarBotaoLocalizar(); }
        }));
        criarMarcadores();
        new ResizeObserver(() => mapa.resize()).observe($("#mapaCampus"));
        mapa.on("click", () => { if (estado.selecionado && !estado.rota) fecharDetalhe(true); });
    }

    // Camadas próprias: círculo de precisão do GPS e linha da rota.
    // São recriadas a cada troca de estilo (mapa ↔ satélite).
    function adicionarCamadas() {
        const mapa = estado.mapa;
        if (!mapa.getSource("precisao")) {
            mapa.addSource("precisao", { type: "geojson", data: circulo(null) });
            mapa.addLayer({ id: "precisao", type: "fill", source: "precisao", slot: "middle",
                paint: { "fill-color": "#2563EB", "fill-opacity": 0.14, "fill-emissive-strength": 1 } });
            mapa.addLayer({ id: "precisao-borda", type: "line", source: "precisao", slot: "middle",
                paint: { "line-color": "#2563EB", "line-opacity": 0.5, "line-width": 1, "line-emissive-strength": 1 } });
        }
        if (!mapa.getSource("rota")) {
            mapa.addSource("rota", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
            mapa.addLayer({ id: "rota", type: "line", source: "rota", slot: "middle",
                layout: { "line-cap": "round", "line-join": "round" },
                paint: { "line-color": "#2563EB", "line-width": 6, "line-border-width": 2, "line-border-color": "#F8FAFC", "line-emissive-strength": 1 } });
        }
        if (estado.posicao) atualizarPrecisao();
        if (estado.rota && estado.rota.geometria) mapa.getSource("rota").setData(estado.rota.geometria);
    }

    function circulo(posicao) {
        if (!posicao) return { type: "FeatureCollection", features: [] };
        const pontos = [], raio = Math.max(posicao.precisao, 3);
        const lat = posicao.lat * Math.PI / 180;
        for (let i = 0; i <= 64; i++) {
            const a = (i / 64) * 2 * Math.PI;
            pontos.push([
                posicao.lon + (raio * Math.cos(a)) / (111320 * Math.cos(lat)),
                posicao.lat + (raio * Math.sin(a)) / 110540,
            ]);
        }
        return { type: "Feature", geometry: { type: "Polygon", coordinates: [pontos] } };
    }

    function criarMarcadores() {
        const mapboxgl = window.mapboxgl;
        estado.pontos.forEach(p => {
            const el = document.createElement("button");
            el.type = "button";
            el.className = `pino ${p.tipo === "referencia" ? "referencia" : ""} ${p.codigo.length > 1 ? "compacto" : ""}`;
            el.title = p.nome;
            el.setAttribute("aria-label", p.nome);
            el.innerHTML = `<span>${esc(p.codigo)}</span>`;
            el.addEventListener("click", e => { e.stopPropagation(); selecionar(p); });
            const marcador = new mapboxgl.Marker({ element: el, anchor: "bottom" }).setLngLat(coord(p)).addTo(estado.mapa);
            marcador.on("dragend", () => salvarPosicao(p, marcador));
            estado.marcadores.set(p.id, marcador);
        });
    }

    function verCampus() {
        const [o, s, l, n] = estado.dados.limites;
        estado.seguir = false;
        atualizarBotaoLocalizar();
        estado.mapa.fitBounds([[o, s], [l, n]], { padding: 48, pitch: estado.tres_d ? 58 : 0, bearing: -18, duration: semMovimento() ? 0 : 1200 });
    }

    // ------------------------------------------------------------------
    // Lista e busca
    // ------------------------------------------------------------------
    function renderizarCategorias() {
        $("#gpsCategorias").innerHTML = CATEGORIAS.map(([v, r]) =>
            `<button type="button" role="tab" class="chip ${estado.categoria === v ? "ativo" : ""}" aria-selected="${estado.categoria === v}" data-categoria="${v}"><span>${r}</span></button>`).join("");
    }
    $("#gpsCategorias").addEventListener("click", e => {
        const chip = e.target.closest("[data-categoria]");
        if (!chip) return;
        estado.categoria = chip.dataset.categoria;
        renderizarCategorias();
        fecharDetalhe();
        renderizarLista();
    });
    let atrasoBusca;
    $("#gpsBusca").addEventListener("input", e => {
        clearTimeout(atrasoBusca);
        atrasoBusca = setTimeout(() => buscar(e.target.value), 150);
    });
    function buscar(termo) {
        estado.busca = termo.trim();
        if ($("#gpsBusca").value !== termo) $("#gpsBusca").value = termo;
        if (!estado.dados) return;
        fecharDetalhe();
        renderizarLista();
    }

    const distanciaAte = p => estado.posicao ? ` · ${fmtDist(distancia([estado.posicao.lon, estado.posicao.lat], coord(p)))}` : "";
    function itemPonto(p) {
        const sub = p.descricao || (p.tipo === "referencia" ? "Ponto de referência"
            : p.locais.length ? `${p.locais.length} ${p.locais.length === 1 ? "local" : "locais"}` : "Bloco do campus");
        return `<button type="button" class="gps-item" data-ponto="${p.id}">
            <span class="gps-item-titulo">${esc(p.nome)}</span><span class="gps-item-sub">${esc(sub)}${distanciaAte(p)}</span></button>`;
    }
    function itemLocal(p, l) {
        return `<button type="button" class="gps-item" data-ponto="${p.id}" data-local="${l.id}">
            <span class="gps-item-titulo">${esc(l.nome)}</span><span class="gps-item-sub">${esc(endereco(l, p))}${distanciaAte(p)}</span></button>`;
    }
    const grupo = (titulo, itens) => itens ? `<section class="gps-grupo"><p class="rotulo">${esc(titulo)}</p><div class="gps-itens">${itens}</div></section>` : "";

    function renderizarLista() {
        const lista = $("#gpsLista");
        const termo = norm(estado.busca);
        const cat = estado.categoria;
        const aqui = estado.posicao && [estado.posicao.lon, estado.posicao.lat];
        const porDistancia = arr => aqui ? arr.slice().sort((a, b) => distancia(aqui, coord(a.p || a)) - distancia(aqui, coord(b.p || b))) : arr;
        const porNome = arr => arr.slice().sort((a, b) => a.l.nome.localeCompare(b.l.nome, "pt-BR"));
        const confere = texto => !termo || norm(texto).includes(termo);

        const blocos = estado.pontos.filter(p => p.tipo === "bloco" && (confere(`${p.codigo} ${p.nome} ${p.descricao}`) || norm(`bloco ${p.codigo}`) === termo));
        const refs = estado.pontos.filter(p => p.tipo === "referencia" && confere(`${p.nome} ${p.descricao}`));
        const locais = estado.pontos.flatMap(p => p.locais.map(l => ({ p, l })))
            .filter(({ p, l }) => confere(`${l.nome} ${p.nome} ${endereco(l, p)}`));
        const cursos = porNome(locais.filter(({ l }) => l.categoria === "cursos"));
        const servicos = porNome(locais.filter(({ l }) => ehServico(l)));

        let html = "";
        if (cat === "todos" || cat === "blocos") {
            html += grupo("Blocos", porDistancia(blocos).map(itemPonto).join(""));
        }
        if (cat === "todos" || cat === "cursos") html += grupo("Cursos", cursos.map(({ p, l }) => itemLocal(p, l)).join(""));
        if (cat === "todos" && servicos.length) html += grupo("Serviços", servicos.map(({ p, l }) => itemLocal(p, l)).join(""));
        if (cat === "servicos") {
            const nomes = estado.dados.categorias;
            const grupos = {};
            servicos.forEach(x => { (grupos[x.l.categoria] = grupos[x.l.categoria] || []).push(x); });
            html += Object.keys(nomes).filter(c => grupos[c]).map(c => grupo(nomes[c], grupos[c].map(({ p, l }) => itemLocal(p, l)).join(""))).join("");
        }
        if (cat === "todos" || cat === "blocos") html += grupo("Pontos de referência", porDistancia(refs).map(itemPonto).join(""));
        lista.innerHTML = html || `<p class="gps-vazio">${termo ? `Nada encontrado para “${esc(estado.busca)}”.` : "Nenhum local nesta categoria."}</p>`;
        // Cadeia só quando a categoria ou a busca mudam (a lista também é redesenhada a cada posição do GPS)
        U.cascata($$(".gps-grupo > .rotulo, .gps-item", lista), { passo: 30, max: 16, recipiente: lista, assinatura: `${cat}|${termo}` });
    }
    $("#gpsLista").addEventListener("click", e => {
        const item = e.target.closest("[data-ponto]");
        if (!item) return;
        const p = estado.pontos.find(x => x.id === Number(item.dataset.ponto));
        const l = item.dataset.local ? p.locais.find(x => x.id === Number(item.dataset.local)) : null;
        selecionar(p, l);
    });

    // ------------------------------------------------------------------
    // Detalhe do bloco
    // ------------------------------------------------------------------
    function selecionar(p, local = null) {
        estado.selecionado = { ponto: p, local };
        estado.marcadores.forEach((m, id) => m.getElement().classList.toggle("selecionado", id === p.id));
        const det = $("#gpsDetalhe");
        const descricao = p.descricao || (p.tipo === "referencia" ? "Ponto de referência" : "Bloco do campus");
        det.innerHTML = `
            <button type="button" class="botao-acoes gps-voltar" data-voltar aria-label="Voltar para a lista" title="Voltar">
                <img class="icone" src="${CFG.icones}chevron-esquerda.svg" alt=""></button>
            <div class="gps-cabeca">
                <h3>${esc(p.nome)}</h3>
                <p>${esc(descricao)}${distanciaAte(p)}</p>
            </div>
            <div class="gps-botoes-detalhe">
                <button type="button" class="botao botao-primario" data-rota><img class="icone" src="${CFG.icones}curva-direita.svg" alt=""><span>Como chegar</span></button>
                <button type="button" class="botao" data-centralizar><img class="icone" src="${CFG.icones}ver-no-mapa.svg" alt=""><span>Ver no mapa</span></button>
            </div>
            ${p.locais.length ? grupo(p.tipo === "referencia" ? "Neste local" : "Neste bloco",
                p.locais.map(l => `<div class="gps-item estatico ${local && l.id === local.id ? "destaque" : ""}">
                    <span class="gps-item-titulo">${esc(l.nome)}</span><span class="gps-item-sub">${esc(endereco(l, p, false))}</span></div>`).join("")) : ""}`;
        const lista = $("#gpsLista");
        if (!lista.hidden) {
            lista.hidden = true;
            det.hidden = false;
            animar(det, [{ opacity: 0, transform: "translateX(12px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        } else {
            animar(det, [{ opacity: 0.4 }, { opacity: 1 }], { duration: M.DUR.rapido });
        }
        $(".gps-conteudo").scrollTop = 0;
        U.cascata($$(".gps-grupo > .rotulo, .gps-item", det), { passo: 35, max: 12, atraso: 80 });
        const destaque = $(".destaque", det);
        if (destaque) destaque.scrollIntoView({ block: "nearest" });
        voarPara(p);
    }
    function fecharDetalhe(animado = false) {
        estado.selecionado = null;
        estado.marcadores.forEach(m => m.getElement().classList.remove("selecionado"));
        const det = $("#gpsDetalhe"), lista = $("#gpsLista");
        if (det.hidden) return;
        det.hidden = true;
        lista.hidden = false;
        // Ao voltar do detalhe, a lista entra de novo em cadeia
        if (animado) U.cascata($$(".gps-grupo > .rotulo, .gps-item", lista), { passo: 30, max: 16 });
    }
    $("#gpsDetalhe").addEventListener("click", e => {
        if (e.target.closest("[data-voltar]")) { fecharDetalhe(true); renderizarLista(); return; }
        if (e.target.closest("[data-centralizar]")) { voarPara(estado.selecionado.ponto); return; }
        if (e.target.closest("[data-rota]")) tracarRota(lugarDe(estado.selecionado.ponto, estado.selecionado.local));
    });
    function voarPara(p) {
        if (!estado.mapa) return;
        estado.seguir = false;
        atualizarBotaoLocalizar();
        estado.mapa.flyTo({ center: coord(p), zoom: 18, pitch: estado.tres_d ? 62 : 0, bearing: estado.mapa.getBearing(), duration: semMovimento() ? 0 : 1400, essential: true });
    }

    // ------------------------------------------------------------------
    // Localização em tempo real
    // ------------------------------------------------------------------
    function atualizarBotaoLocalizar() {
        const b = $("#gpsLocalizar");
        const ligado = Boolean(estado.observador !== null);
        alternarBotao(b, ligado);
        b.classList.toggle("seguindo", ligado && estado.seguir);
        b.setAttribute("aria-label", !ligado ? "Minha localização" : estado.seguir ? "Seguindo você (clique para desligar)" : "Centralizar em mim");
    }

    $("#gpsLocalizar").addEventListener("click", () => {
        if (estado.observador === null) { ligarGPS(); return; }
        if (!estado.seguir) {  // já ligado: volta a seguir
            estado.seguir = true;
            atualizarBotaoLocalizar();
            if (estado.posicao) seguirCamera(true);
            return;
        }
        desligarGPS();
    });

    function ligarGPS() {
        if (!("geolocation" in navigator)) { definirEstado("Sem suporte a GPS", "erro"); toast("Este navegador não oferece localização.", "erro"); return; }
        if (!window.isSecureContext) {
            definirEstado("Requer HTTPS", "erro");
            toast("A localização em tempo real só funciona em HTTPS (ou em localhost). Publique o SIMPA com HTTPS para usar no celular.", "erro");
            return;
        }
        pedirBussola();
        estado.seguir = true;
        definirEstado("Localizando…", "aviso");
        estado.observador = navigator.geolocation.watchPosition(novaPosicao, erroGPS, { enableHighAccuracy: true, maximumAge: 2000, timeout: 20000 });
        atualizarBotaoLocalizar();
    }

    // `manterRota`: sem permissão de localização, a navegação continua aberta para a pessoa escolher a origem
    function desligarGPS(manterRota = false) {
        if (estado.observador !== null) navigator.geolocation.clearWatch(estado.observador);
        estado.observador = null;
        estado.seguir = false;
        estado.posicao = null;
        window.removeEventListener("deviceorientationabsolute", aoGirar);
        window.removeEventListener("deviceorientation", aoGirar);
        if (estado.usuario) { estado.usuario.remove(); estado.usuario = null; }
        if (estado.mapa && estado.mapa.getSource("precisao")) estado.mapa.getSource("precisao").setData(circulo(null));
        if (estado.rota && !estado.rota.partida) {
            if (manterRota) atualizarPasso(null, "Escolha em “Saindo de” onde você está", "Sem acesso à sua localização");
            else limparRota();
        }
        definirEstado("GPS desligado");
        atualizarBotaoLocalizar();
        if (!estado.selecionado) renderizarLista();
    }

    function erroGPS(erro) {
        const msg = { 1: "Permissão de localização negada. Libere o acesso à localização para o site nas configurações do navegador.",
            2: "Não foi possível obter a localização. Verifique se o GPS do aparelho está ligado.",
            3: "A localização demorou para responder. Tentando de novo…" }[erro.code] || "Erro de localização.";
        if (erro.code === 3 && estado.posicao) return;  // já temos uma posição; segue aguardando
        definirEstado(erro.code === 1 ? "Permissão negada" : erro.code === 3 ? "Aguardando sinal…" : "Sem sinal de GPS", erro.code === 3 ? "aviso" : "erro");
        if (erro.code !== 3) { toast(msg, "erro"); if (erro.code === 1) desligarGPS(true); }
    }

    // Bússola do aparelho (celular): indica para onde a pessoa está virada
    function pedirBussola() {
        const D = window.DeviceOrientationEvent;
        if (!D) return;
        const ligar = () => {
            window.addEventListener("ondeviceorientationabsolute" in window ? "deviceorientationabsolute" : "deviceorientation", aoGirar);
        };
        if (typeof D.requestPermission === "function") {  // iOS pede permissão no clique
            D.requestPermission().then(r => { if (r === "granted") ligar(); }).catch(() => {});
        } else ligar();
    }
    function aoGirar(e) {
        let direcao = null;
        if (typeof e.webkitCompassHeading === "number") direcao = e.webkitCompassHeading;
        else if (e.absolute && typeof e.alpha === "number") direcao = (360 - e.alpha) % 360;
        if (direcao === null) return;
        estado.direcaoBussola = direcao;
        atualizarDirecao();
    }
    function atualizarDirecao() {
        if (!estado.usuario) return;
        const p = estado.posicao;
        const emMovimento = p && typeof p.direcao === "number" && !Number.isNaN(p.direcao) && (p.velocidade || 0) > 0.6;
        const direcao = emMovimento ? p.direcao : estado.direcaoBussola;
        const el = estado.usuario.getElement();
        el.classList.toggle("com-direcao", direcao !== null && direcao !== undefined);
        if (direcao !== null && direcao !== undefined) estado.usuario.setRotation(direcao);
    }

    function novaPosicao(pos) {
        const c = pos.coords;
        const primeira = !estado.posicao;
        estado.posicao = { lon: c.longitude, lat: c.latitude, precisao: c.accuracy || 0, direcao: c.heading, velocidade: c.speed, quando: pos.timestamp };
        const aqui = [c.longitude, c.latitude];
        if (!estado.usuario) {
            const el = document.createElement("div");
            el.className = "marcador-usuario";
            el.innerHTML = '<span class="cone"></span><span class="ponto"></span>';
            el.setAttribute("aria-label", "Você está aqui");
            estado.usuario = new window.mapboxgl.Marker({ element: el, rotationAlignment: "map", pitchAlignment: "map" }).setLngLat(aqui).addTo(estado.mapa);
        } else {
            estado.usuario.setLngLat(aqui);
        }
        atualizarDirecao();
        atualizarPrecisao();
        const precisao = `±${Math.round(estado.posicao.precisao)} m`;
        if (noCampus(aqui)) definirEstado(`No campus · ${precisao}`, "ativo");
        else {
            const c0 = estado.dados.centro;
            definirEstado(`A ${fmtDist(distancia(aqui, [c0.longitude, c0.latitude]))} do campus`, "aviso");
            if (primeira) toast("Você está fora do campus. O mapa mostra sua posição e as rotas até os blocos.");
        }
        if (estado.seguir) seguirCamera(primeira);
        if (estado.rota && !estado.rota.partida) {
            const pendente = estado.rota.pendente;  // "Como chegar" pedido antes do GPS achar a pessoa
            estado.rota.pendente = false;
            atualizarRota(Boolean(pendente));
        }
        if (!estado.selecionado) renderizarLista();
    }

    function atualizarPrecisao() {
        const fonte = estado.mapa && estado.mapa.getSource("precisao");
        if (fonte) fonte.setData(circulo(estado.posicao));
    }

    let ultimoMovimento = 0;
    function seguirCamera(imediato) {
        const agora = Date.now();
        if (!imediato && agora - ultimoMovimento < 900) return;
        ultimoMovimento = agora;
        const p = estado.posicao;
        estado.mapa.easeTo({
            center: [p.lon, p.lat],
            zoom: Math.max(estado.mapa.getZoom(), 17.6),
            pitch: estado.tres_d ? 60 : 0,
            duration: semMovimento() ? 0 : imediato ? 1200 : 900,
            essential: true,
        });
    }

    // ------------------------------------------------------------------
    // Rota a pé (Mapbox Directions, perfil walking) com navegação passo a passo
    // ------------------------------------------------------------------
    function iconeManobra(m) {
        if (!m) return "seta-cima.svg";
        if (m.type === "arrive") return "ver-no-mapa.svg";
        const mod = m.modifier || "";
        if (mod === "uturn") return "retorno.svg";
        if (mod.includes("left")) return "curva-esquerda.svg";
        if (mod.includes("right")) return "curva-direita.svg";
        return "seta-cima.svg";
    }
    function mostrarNavegacao(ligar) {
        const nav = $("#gpsNavegacao"), painel = $("#gpsPainel");
        if (ligar === !nav.hidden) return;
        if (ligar) {
            painel.hidden = true;
            nav.hidden = false;
            $$(".gps-cartao", nav).forEach((c, i) => animar(c, [{ opacity: 0, transform: "translateY(-8px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio, delay: i * 60 }));
        } else {
            nav.hidden = true;
            painel.hidden = false;
            animar(painel, [{ opacity: 0, transform: "translateX(-12px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
        }
    }
    function atualizarPasso(m, texto, dist) {
        const icone = $("#gpsPassoIcone");
        const novo = `${CFG.icones}${iconeManobra(m)}`;
        const mudou = $("#gpsPassoTexto").textContent !== texto;
        if (icone.getAttribute("src") !== novo) icone.setAttribute("src", novo);
        $("#gpsPassoTexto").textContent = texto;
        $("#gpsPassoDistancia").textContent = dist;
        if (mudou) animar($(".gps-passo-textos"), [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: M.DUR.medio });
    }
    function atualizarResumo(rota, metros, segundos) {
        $("#gpsNavTitulo").textContent = rota.partida ? `${rota.partida.nome} → ${rota.destino.nome}` : `Indo para ${rota.destino.nome}`;
        $("#gpsNavTempo").textContent = segundos == null ? "—" : fmtTempo(segundos);
        const chegada = segundos == null ? "" : new Date(Date.now() + segundos * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
        $("#gpsNavChegada").textContent = [chegada && `Chegada ${chegada}`, metros != null && fmtDist(metros)].filter(Boolean).join(" · ");
    }
    // Passo atual: "Siga em frente" até perto da próxima manobra; aí mostra a manobra
    function passoAtual(rota) {
        const passos = rota.passos || [];
        if (!passos.length) return;
        const aqui = [estado.posicao.lon, estado.posicao.lat];
        // A próxima manobra é a primeira (depois da saída) que ainda está à frente
        let i = 1;
        while (i < passos.length - 1 && distancia(aqui, passos[i].maneuver.location) < 8) i++;
        const prox = passos[i];
        const falta = prox ? distancia(aqui, prox.maneuver.location) : distancia(aqui, coord(rota.ponto));
        if (!prox || prox.maneuver.type === "arrive") {
            atualizarPasso({ type: falta < 40 ? "arrive" : "" }, falta < 40 ? `Chegando a ${rota.destino.nome}` : "Siga em frente", fmtDist(falta));
        } else if (falta <= 35) {
            atualizarPasso(prox.maneuver, prox.maneuver.instruction || "Vire", fmtDist(falta));
        } else {
            atualizarPasso(null, "Siga em frente", fmtDist(falta));
        }
    }

    // ------------------------------------------------------------------
    // Origem e destino: minha localização, blocos, pontos de referência e serviços.
    // Um "lugar" é { chave, nome, ponto, local }: o serviço (local) é levado ao bloco onde fica.
    // ------------------------------------------------------------------
    function lugarDe(p, l = null) {
        return l ? { chave: `l${l.id}`, nome: l.nome, ponto: p, local: l } : { chave: `p${p.id}`, nome: p.nome, ponto: p, local: null };
    }
    function lugares() {
        const porNome = (a, b) => a.nome.localeCompare(b.nome, "pt-BR", { numeric: true });
        const blocos = estado.pontos.filter(p => p.tipo === "bloco").map(p => lugarDe(p)).sort(porNome);
        const refs = estado.pontos.filter(p => p.tipo === "referencia").map(p => lugarDe(p)).sort(porNome);
        const servicos = estado.pontos.flatMap(p => p.locais.filter(ehServico).map(l => lugarDe(p, l))).sort(porNome);
        return [...blocos, ...refs, ...servicos];
    }
    const rotuloLugar = x => x.local ? `${x.nome} (${x.ponto.nome})` : x.nome;
    function acharLugar(chave) {
        if (!chave || chave === "gps") return null;
        const id = Number(chave.slice(1));
        if (chave[0] === "p") { const p = estado.pontos.find(x => x.id === id); return p ? lugarDe(p) : null; }
        for (const p of estado.pontos) { const l = p.locais.find(x => x.id === id); if (l) return lugarDe(p, l); }
        return null;
    }
    function preencherTrajeto(rota) {
        const lista = lugares();
        // O destino pode ser um curso (que não está entre os serviços): entra na lista para aparecer selecionado
        if (!lista.some(x => x.chave === rota.destino.chave)) lista.push(rota.destino);
        const opcoes = itens => itens.map(x => `<option value="${x.chave}">${esc(rotuloLugar(x))}</option>`).join("");
        const origem = $("#gpsOrigem"), destino = $("#gpsDestino");
        origem.innerHTML = `<option value="gps">Minha localização</option>${opcoes(lista)}`;
        destino.innerHTML = opcoes(lista);
        origem.value = rota.partida ? rota.partida.chave : "gps";
        destino.value = rota.destino.chave;
        [origem, destino].forEach(s => s.sincronizar && s.sincronizar());
    }
    $("#gpsOrigem").addEventListener("change", e => {
        if (!estado.rota) return;
        estado.partida = acharLugar(e.target.value);
        tracarRota(estado.rota.destino, estado.partida);
    });
    $("#gpsDestino").addEventListener("change", e => {
        const destino = acharLugar(e.target.value);
        if (estado.rota && destino) tracarRota(destino, estado.rota.partida);
    });
    function mostrarPassos(lista, aviso = "") {
        const ol = $("#gpsPassos");
        $(".gps-passo-atual").hidden = true;
        ol.hidden = false;
        ol.innerHTML = aviso ? `<li><img class="icone" src="${CFG.icones}ver-no-mapa.svg" alt=""><span><span>${esc(aviso)}</span></span></li>`
            : lista.map(s => {
                const ultimo = s.maneuver.type === "arrive";
                const texto = ultimo ? `Chegada: ${estado.rota.destino.nome}` : s.maneuver.instruction || "Siga em frente";
                return `<li><img class="icone" src="${CFG.icones}${iconeManobra(s.maneuver)}" alt=""><span><span>${esc(texto)}</span>${!ultimo && s.distance ? `<small>${fmtDist(s.distance)}</small>` : ""}</span></li>`;
            }).join("");
        ol.scrollTop = 0;
        U.cascata($$("li", ol), { passo: 30, max: 10 });
    }
    function mostrarPassoAtual() {
        $("#gpsPassos").hidden = true;
        $(".gps-passo-atual").hidden = false;
    }

    // `destino` e `partida` são lugares; sem partida, a rota sai da localização em tempo real
    async function tracarRota(destino, partida = estado.partida) {
        if (partida && partida.ponto.id === destino.ponto.id && partida.chave === destino.chave) partida = null;
        estado.rota = { ponto: destino.ponto, destino, partida: partida || null, pendente: !partida && !estado.posicao };
        const fonte = estado.mapa && estado.mapa.getSource("rota");
        if (fonte) fonte.setData({ type: "FeatureCollection", features: [] });
        preencherTrajeto(estado.rota);
        atualizarResumo(estado.rota, null, null);
        if (partida) {
            mostrarPassos([], "Calculando a rota…");
        } else {
            mostrarPassoAtual();
            atualizarPasso(null, estado.posicao ? "Calculando a rota…" : "Procurando sua localização…", "");
        }
        mostrarNavegacao(true);
        if (!partida && !estado.posicao) {
            if (estado.observador === null) ligarGPS();
            return;
        }
        await atualizarRota(true);
    }

    async function atualizarRota(forcar = false) {
        const rota = estado.rota;
        if (!rota) return;
        const fixa = Boolean(rota.partida);  // de um lugar do campus até outro (não depende do GPS)
        if (!fixa && !estado.posicao) return;
        const aqui = fixa ? coord(rota.partida.ponto) : [estado.posicao.lon, estado.posicao.lat];
        const alvo = coord(rota.ponto);
        const falta = distancia(aqui, alvo);
        if (fixa) {
            if (rota.partida.ponto.id === rota.ponto.id) {
                // Os dois ficam no mesmo bloco (ex.: Biblioteca e Bloco B): não há trajeto a pé
                atualizarResumo(rota, null, null);
                $("#gpsNavTempo").textContent = "Mesmo prédio";
                $("#gpsNavChegada").textContent = "Sem trajeto a pé";
                const local = rota.destino.local || rota.partida.local;
                mostrarPassos([], local ? `${local.nome} fica em ${endereco(local, rota.ponto)}.` : `Você já está em ${rota.ponto.nome}.`);
                voarPara(rota.ponto);
                return;
            }
            if (!forcar && rota.geometria) return;
        } else {
            if (falta < 20) {
                toast(`Você chegou: ${rota.destino.nome}.`, "sucesso");
                limparRota();
                return;
            }
            // Recalcula só se a pessoa andou o bastante desde o último cálculo
            if (!forcar && rota.origem && distancia(aqui, rota.origem) < 15 && Date.now() - rota.quando < 30000) {
                passoAtual(rota);
                return;
            }
        }
        if (rota.buscando) return;
        rota.buscando = true;
        try {
            const url = `https://api.mapbox.com/directions/v5/mapbox/walking/${aqui.join(",")};${alvo.join(",")}`
                + `?geometries=geojson&overview=full&steps=true&language=pt-BR&access_token=${encodeURIComponent(CFG.token)}`;
            const resp = await fetch(url);
            const dados = await resp.json();
            if (estado.rota !== rota) return;
            const r = dados.routes && dados.routes[0];
            if (!r) throw new Error(dados.message || "sem rota");
            rota.origem = aqui;
            rota.quando = Date.now();
            rota.geometria = { type: "Feature", geometry: r.geometry };
            rota.passos = (r.legs && r.legs[0] && r.legs[0].steps) || [];
            estado.mapa.getSource("rota") && estado.mapa.getSource("rota").setData(rota.geometria);
            atualizarResumo(rota, r.distance, r.duration);
            if (fixa) {
                // Sem GPS, o horário de chegada não faz sentido: só a distância
                $("#gpsNavChegada").textContent = `${fmtDist(r.distance)} a pé`;
                mostrarPassos(rota.passos);
            } else passoAtual(rota);
            if (forcar) {
                const coords = r.geometry.coordinates;
                const lons = coords.map(c => c[0]), lats = coords.map(c => c[1]);
                estado.seguir = false;
                atualizarBotaoLocalizar();
                estado.mapa.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
                    { padding: { top: 240, bottom: 80, left: 400, right: 100 }, pitch: estado.tres_d ? 50 : 0, duration: semMovimento() ? 0 : 1200, maxZoom: 18.5 });
            }
        } catch (_) {
            if (forcar) {
                toast("Não foi possível calcular a rota agora.", "erro");
                if (fixa) mostrarPassos([], `Rota indisponível · ${fmtDist(falta)} em linha reta`);
                else atualizarPasso(null, "Rota indisponível", `${fmtDist(falta)} em linha reta`);
            }
        } finally {
            rota.buscando = false;
        }
    }

    function limparRota() {
        estado.rota = null;
        mostrarNavegacao(false);
        const fonte = estado.mapa && estado.mapa.getSource("rota");
        if (fonte) fonte.setData({ type: "FeatureCollection", features: [] });
    }
    $("#gpsRotaFechar").addEventListener("click", limparRota);

    // ------------------------------------------------------------------
    // Controles: camadas (satélite), 3D, zoom, bússola e ajuste dos pontos
    // ------------------------------------------------------------------
    $("#gps3d").addEventListener("click", e => {
        if (!estado.mapa) return;
        estado.tres_d = !estado.tres_d;
        // Como no protótipo, o ícone do 3D fica branco no estado padrão (3D ligado) e azul no 2D
        e.currentTarget.setAttribute("aria-pressed", String(estado.tres_d));
        trocarIcones(e.currentTarget, !estado.tres_d);
        e.currentTarget.setAttribute("aria-label", estado.tres_d ? "3D (ligado)" : "2D (clique para voltar ao 3D)");
        try { estado.mapa.setConfigProperty("basemap", "show3dObjects", estado.tres_d); } catch (_) { /* estilo carregando */ }
        estado.mapa.easeTo({ pitch: estado.tres_d ? 58 : 0, duration: semMovimento() ? 0 : 800 });
    });
    $("#gpsSatelite").addEventListener("click", e => {
        if (!estado.mapa) return;
        estado.satelite = !estado.satelite;
        alternarBotao(e.currentTarget, estado.satelite);
        estado.mapa.setStyle(estado.satelite ? ESTILO.satelite : ESTILO.mapa, { config: configEstilo() });
    });
    $("#gpsZoomMais").addEventListener("click", () => estado.mapa && estado.mapa.zoomIn({ duration: semMovimento() ? 0 : 300 }));
    $("#gpsZoomMenos").addEventListener("click", () => estado.mapa && estado.mapa.zoomOut({ duration: semMovimento() ? 0 : 300 }));
    $("#gpsBussola").addEventListener("click", () => estado.mapa && estado.mapa.easeTo({ bearing: 0, duration: semMovimento() ? 0 : 600 }));
    $("#gpsBussola").addEventListener("dblclick", () => { if (estado.mapa) verCampus(); });

    $("#gpsAjustar").addEventListener("click", e => {
        estado.ajustando = !estado.ajustando;
        alternarBotao(e.currentTarget, estado.ajustando);
        e.currentTarget.setAttribute("aria-label", estado.ajustando ? "Concluir ajuste" : "Ajustar pontos");
        $("#gps").classList.toggle("ajustando", estado.ajustando);
        estado.marcadores.forEach(m => m.setDraggable(estado.ajustando));
        if (estado.ajustando) toast("Arraste os pinos até o local certo de cada bloco. A posição é salva ao soltar.");
    });
    async function salvarPosicao(p, marcador) {
        const { lng, lat } = marcador.getLngLat();
        try {
            const novo = await api(`/api/campus/pontos/${p.id}/`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
                body: JSON.stringify({ latitude: lat.toFixed(6), longitude: lng.toFixed(6) }),
            });
            p.latitude = novo.latitude; p.longitude = novo.longitude;
            toast(`Posição de ${p.nome} salva.`, "sucesso");
        } catch (err) {
            marcador.setLngLat(coord(p));
            toast(err.status === 403 || err.status === 401 ? "Só a equipe (usuários staff) pode ajustar os pontos." : "Não foi possível salvar a posição.", "erro");
        }
    }

    // Usado pelo Atlas: abre a tela no ponto pedido e, se for o caso, traça a rota
    async function focar(codigo, comRota = false) {
        await abrir();
        const p = estado.pontos.find(x => x.codigo === codigo);
        if (!p) return;
        selecionar(p);
        if (comRota) tracarRota(lugarDe(p), null);
    }

    window.SIMPA_GPS = { abrir, buscar, focar };
    if (location.hash === "#mapa" || location.hash === "#gps") abrir();
})();

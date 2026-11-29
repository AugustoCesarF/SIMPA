/* SIMPA — Mapa do campus (módulo "Mapa" do trilho): mapa 3D (Mapbox GL JS) com localização em tempo real,
   blocos e serviços do Guia Acadêmico da UniEVANGÉLICA (campus Anápolis). */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
    const CFG = window.SIMPA_MAPBOX || {};
    if (!U) return;
    const { $, $$, esc, toast, api, csrf, animar, semMovimento, trocarIcones } = U;

    const ESTILO = { mapa: "mapbox://styles/mapbox/standard", satelite: "mapbox://styles/mapbox/standard-satellite" };
    const CATEGORIAS = [
        ["todos", "Todos"], ["blocos", "Blocos"], ["cursos", "Cursos"],
        ["alimentacao", "Alimentação"], ["servicos", "Serviços"],
    ];
    const SERVICOS = ["administrativo", "apoio", "academico", "financas", "pos", "auditorios", "outros"];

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
        rota: null,            // { ponto, origem: [lon, lat], quando }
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
    function definirEstado(texto, tipo = "") {
        const el = $("#gpsEstado");
        el.className = `gps-estado ${tipo}`;
        $("span", el).textContent = texto;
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
    function configEstilo() {
        return { basemap: { lightPreset: "night", show3dObjects: estado.tres_d, showPointOfInterestLabels: false, showTransitLabels: false } };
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
            attributionControl: true,
        });
        estado.mapa = mapa;
        mapa.addControl(new mapboxgl.NavigationControl({ visualizePitch: true }), "bottom-right");
        mapa.addControl(new mapboxgl.ScaleControl({ unit: "metric" }), "bottom-left");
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

    function itemPonto(p) {
        const d = estado.posicao ? fmtDist(distancia([estado.posicao.lon, estado.posicao.lat], coord(p))) : "";
        const sub = p.descricao || (p.locais.length ? `${p.locais.length} ${p.locais.length === 1 ? "local" : "locais"}` : "Bloco do campus");
        return `<button type="button" class="gps-item" data-ponto="${p.id}">
            <span class="selo-bloco ${p.tipo === "referencia" ? "referencia" : ""}" aria-hidden="true">${esc(p.codigo)}</span>
            <span class="textos"><span>${esc(p.nome)}</span><span class="secundario">${esc(sub)}</span></span>
            ${d ? `<span class="distancia">${d}</span>` : ""}</button>`;
    }
    function itemLocal(p, l) {
        const d = estado.posicao ? fmtDist(distancia([estado.posicao.lon, estado.posicao.lat], coord(p))) : "";
        return `<button type="button" class="gps-item" data-ponto="${p.id}" data-local="${l.id}">
            <span class="selo-bloco ${p.tipo === "referencia" ? "referencia" : ""}" aria-hidden="true">${esc(p.codigo)}</span>
            <span class="textos"><span>${esc(l.nome)}</span><span class="secundario">${esc(l.endereco)}</span></span>
            ${d ? `<span class="distancia">${d}</span>` : ""}</button>`;
    }

    function renderizarLista() {
        const lista = $("#gpsLista");
        const termo = norm(estado.busca);
        const cat = estado.categoria;
        const locais = estado.pontos.flatMap(p => p.locais.map(l => ({ p, l })));
        const ordenarPorDistancia = arr => {
            if (!estado.posicao) return arr;
            const aqui = [estado.posicao.lon, estado.posicao.lat];
            return arr.slice().sort((a, b) => distancia(aqui, coord(a.p || a)) - distancia(aqui, coord(b.p || b)));
        };
        let html = "";
        if (termo) {
            // A busca respeita a categoria escolhida nos chips
            const filtroLocal = cat === "servicos" ? (l => SERVICOS.includes(l.categoria))
                : ["cursos", "alimentacao"].includes(cat) ? (l => l.categoria === cat) : () => cat !== "blocos";
            const pontos = ["todos", "blocos"].includes(cat)
                ? estado.pontos.filter(p => norm(`${p.codigo} ${p.nome} ${p.descricao}`).includes(termo) || norm(`bloco ${p.codigo}`) === termo) : [];
            const achados = locais.filter(({ p, l }) => filtroLocal(l) && (norm(`${l.nome} ${l.endereco}`).includes(termo) || norm(p.nome).includes(termo)));
            if (pontos.length) html += `<p class="rotulo gps-grupo">Blocos e pontos</p>` + ordenarPorDistancia(pontos).map(itemPonto).join("");
            if (achados.length) html += `<p class="rotulo gps-grupo">Cursos e serviços</p>` + achados.map(({ p, l }) => itemLocal(p, l)).join("");
            if (!html) html = `<p class="gps-vazio">Nada encontrado para “${esc(estado.busca)}”.</p>`;
        } else if (cat === "todos" || cat === "blocos") {
            const blocos = estado.pontos.filter(p => p.tipo === "bloco");
            const refs = estado.pontos.filter(p => p.tipo === "referencia");
            html = `<p class="rotulo gps-grupo">Blocos</p>` + ordenarPorDistancia(blocos).map(itemPonto).join("");
            if (cat === "todos") html += `<p class="rotulo gps-grupo">Pontos de referência</p>` + ordenarPorDistancia(refs).map(itemPonto).join("");
        } else {
            const filtro = cat === "servicos" ? (l => SERVICOS.includes(l.categoria)) : (l => l.categoria === cat);
            const nomes = estado.dados.categorias;
            const grupos = {};
            locais.filter(({ l }) => filtro(l)).forEach(x => { (grupos[x.l.categoria] = grupos[x.l.categoria] || []).push(x); });
            html = Object.entries(grupos).map(([c, itens]) =>
                `<p class="rotulo gps-grupo">${esc(nomes[c] || c)}</p>` + itens.map(({ p, l }) => itemLocal(p, l)).join("")).join("")
                || `<p class="gps-vazio">Nenhum local nesta categoria.</p>`;
        }
        lista.innerHTML = html;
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
        const d = estado.posicao ? ` · a ${fmtDist(distancia([estado.posicao.lon, estado.posicao.lat], coord(p)))}` : "";
        const det = $("#gpsDetalhe");
        det.innerHTML = `
            <button type="button" class="gps-voltar" data-voltar><img class="icone" src="${CFG.icones}esquerda.svg" alt=""><span>Voltar</span></button>
            <div class="gps-cabeca">
                <span class="selo-bloco ${p.tipo === "referencia" ? "referencia" : ""}" aria-hidden="true">${esc(p.codigo)}</span>
                <div class="textos"><h3>${esc(p.nome)}</h3><p>${esc(p.descricao || (p.tipo === "referencia" ? "Ponto de referência" : "Bloco do campus"))}${d}</p></div>
            </div>
            <div class="gps-acoes">
                <button type="button" class="botao botao-primario raio-10" data-rota><img class="icone" src="${CFG.icones}rota.svg" alt=""><span>Como chegar</span></button>
                <button type="button" class="botao raio-10" data-centralizar><img class="icone" src="${CFG.icones}gps.svg" alt=""><span>Ver no mapa</span></button>
            </div>
            ${p.locais.length ? `<p class="rotulo">Neste ${p.tipo === "referencia" ? "local" : "bloco"}</p>
            <ul class="gps-locais">${p.locais.map(l => `<li class="${local && l.id === local.id ? "destaque" : ""}">
                <span>${esc(l.nome)}</span><span class="secundario">${esc([l.piso && `Piso ${l.piso}`, l.sala && `Sala ${l.sala}`].filter(Boolean).join(" · ") || estado.dados.categorias[l.categoria])}</span></li>`).join("")}</ul>` : ""}`;
        $("#gpsLista").hidden = true;
        det.hidden = false;
        animar(det, [{ opacity: 0, transform: "translateX(8px)" }, { opacity: 1, transform: "none" }], { duration: 220 });
        const destaque = $(".destaque", det);
        if (destaque) destaque.scrollIntoView({ block: "nearest" });
        voarPara(p);
    }
    function fecharDetalhe() {
        estado.selecionado = null;
        estado.marcadores.forEach(m => m.getElement().classList.remove("selecionado"));
        $("#gpsDetalhe").hidden = true;
        $("#gpsLista").hidden = false;
    }
    $("#gpsDetalhe").addEventListener("click", e => {
        if (e.target.closest("[data-voltar]")) { fecharDetalhe(); renderizarLista(); return; }
        if (e.target.closest("[data-centralizar]")) { voarPara(estado.selecionado.ponto); return; }
        if (e.target.closest("[data-rota]")) tracarRota(estado.selecionado.ponto);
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
        alternarBotao(b, ligado && estado.seguir);
        $("span", b).textContent = !ligado ? "Minha localização" : estado.seguir ? "Seguindo você" : "Centralizar em mim";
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

    function desligarGPS() {
        if (estado.observador !== null) navigator.geolocation.clearWatch(estado.observador);
        estado.observador = null;
        estado.seguir = false;
        estado.posicao = null;
        window.removeEventListener("deviceorientationabsolute", aoGirar);
        window.removeEventListener("deviceorientation", aoGirar);
        if (estado.usuario) { estado.usuario.remove(); estado.usuario = null; }
        if (estado.mapa && estado.mapa.getSource("precisao")) estado.mapa.getSource("precisao").setData(circulo(null));
        limparRota();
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
        if (erro.code !== 3) { toast(msg, "erro"); if (erro.code === 1) desligarGPS(); }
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
        if (estado.rota) {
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
    // Rota a pé (Mapbox Directions, perfil walking)
    // ------------------------------------------------------------------
    async function tracarRota(destino) {
        if (!estado.posicao) {
            if (estado.observador === null) ligarGPS();
            estado.rota = { ponto: destino, pendente: true };
            toast("Ative a localização para traçar a rota. Ela aparece assim que o GPS encontrar você.");
            return;
        }
        estado.rota = { ponto: destino };
        await atualizarRota(true);
    }

    async function atualizarRota(forcar = false) {
        const rota = estado.rota;
        if (!rota || !estado.posicao) return;
        const aqui = [estado.posicao.lon, estado.posicao.lat];
        const alvo = coord(rota.ponto);
        const falta = distancia(aqui, alvo);
        if (falta < 20) {
            toast(`Você chegou: ${rota.ponto.nome}.`, "sucesso");
            limparRota();
            return;
        }
        // Recalcula só se a pessoa andou o bastante desde o último cálculo
        if (!forcar && rota.origem && distancia(aqui, rota.origem) < 20 && Date.now() - rota.quando < 30000) {
            $("#gpsRotaTexto").textContent = `${rota.ponto.nome} · ${fmtDist(falta)} em linha reta`;
            return;
        }
        if (rota.buscando) return;
        rota.buscando = true;
        try {
            const url = `https://api.mapbox.com/directions/v5/mapbox/walking/${aqui.join(",")};${alvo.join(",")}`
                + `?geometries=geojson&overview=full&language=pt-BR&access_token=${encodeURIComponent(CFG.token)}`;
            const resp = await fetch(url);
            const dados = await resp.json();
            if (estado.rota !== rota) return;
            const r = dados.routes && dados.routes[0];
            if (!r) throw new Error(dados.message || "sem rota");
            rota.origem = aqui;
            rota.quando = Date.now();
            rota.geometria = { type: "Feature", geometry: r.geometry };
            estado.mapa.getSource("rota") && estado.mapa.getSource("rota").setData(rota.geometria);
            $("#gpsRotaTexto").textContent = `${rota.ponto.nome} · ${fmtDist(r.distance)} · ${fmtTempo(r.duration)} a pé`;
            const caixa = $("#gpsRota");
            if (caixa.hidden) { caixa.hidden = false; animar(caixa, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 240 }); }
            if (forcar) {
                const coords = r.geometry.coordinates;
                const lons = coords.map(c => c[0]), lats = coords.map(c => c[1]);
                estado.seguir = false;
                atualizarBotaoLocalizar();
                estado.mapa.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
                    { padding: { top: 90, bottom: 110, left: 60, right: 60 }, pitch: estado.tres_d ? 50 : 0, duration: semMovimento() ? 0 : 1200, maxZoom: 18.5 });
            }
        } catch (_) {
            if (forcar) toast("Não foi possível calcular a rota agora.", "erro");
        } finally {
            rota.buscando = false;
        }
    }

    function limparRota() {
        estado.rota = null;
        $("#gpsRota").hidden = true;
        const fonte = estado.mapa && estado.mapa.getSource("rota");
        if (fonte) fonte.setData({ type: "FeatureCollection", features: [] });
    }
    $("#gpsRotaFechar").addEventListener("click", limparRota);

    // ------------------------------------------------------------------
    // Controles: 3D, satélite, campus e ajuste dos pontos
    // ------------------------------------------------------------------
    $("#gps3d").addEventListener("click", e => {
        if (!estado.mapa) return;
        estado.tres_d = !estado.tres_d;
        alternarBotao(e.currentTarget, estado.tres_d);
        try { estado.mapa.setConfigProperty("basemap", "show3dObjects", estado.tres_d); } catch (_) { /* estilo carregando */ }
        estado.mapa.easeTo({ pitch: estado.tres_d ? 58 : 0, duration: semMovimento() ? 0 : 800 });
    });
    $("#gpsSatelite").addEventListener("click", e => {
        if (!estado.mapa) return;
        estado.satelite = !estado.satelite;
        alternarBotao(e.currentTarget, estado.satelite);
        estado.mapa.setStyle(estado.satelite ? ESTILO.satelite : ESTILO.mapa, { config: configEstilo() });
    });
    $("#gpsCampus").addEventListener("click", () => { if (estado.mapa) verCampus(); });

    $("#gpsAjustar").addEventListener("click", e => {
        estado.ajustando = !estado.ajustando;
        alternarBotao(e.currentTarget, estado.ajustando);
        $("span", e.currentTarget).textContent = estado.ajustando ? "Concluir ajuste" : "Ajustar pontos";
        $(".gps-mapa").classList.toggle("ajustando", estado.ajustando);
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

    window.SIMPA_GPS = { abrir, buscar };
    if (location.hash === "#mapa" || location.hash === "#gps") abrir();
})();

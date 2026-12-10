/* SIMPA — Integrações Entrega 2/3 no Design System do Figma:
   Avisos WhatsApp (IE03), Turmas e Locais (IE04), Fórum de Dúvidas (IE02) e Perfil (IE01). */
(function () {
    "use strict";

    const U = window.SIMPA_UTIL;
    if (!U) return;
    const { $, $$, esc, toast, api, csrf, iniciais, cascata, abrirModal, fecharModais, estado } = U;

    const jsonOpts = (corpo, method = "POST") => ({
        method,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
        body: JSON.stringify(corpo),
    });

    const erroMsg = (err, padrao) => {
        if (err && (err.status === 401 || err.status === 403)) {
            return "Entre com uma conta autorizada para realizar esta ação.";
        }
        if (err && err.dados && typeof err.dados === "object") {
            return err.dados.error || err.dados.detail || Object.values(err.dados).flat().join(" ") || padrao;
        }
        return padrao;
    };

    const limparTel = tel => {
        const d = String(tel || "").replace(/\D/g, "");
        return (d.length === 10 || d.length === 11) && !d.startsWith("55") ? `55${d}` : d;
    };
    const linkWa = (tel, msg) => `https://api.whatsapp.com/send?phone=${limparTel(tel)}&text=${encodeURIComponent(msg || "")}`;
    const fmtDataHora = iso => {
        if (!iso) return "—";
        const d = new Date(iso);
        return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    };
    // Status do aviso na tabela (protótipo): Pendente, Concluído ou Erro
    const statusAviso = st => (st === "ENVIADO" || st === "CONCLUIDO_MANUAL") ? "concluido" : st === "ERRO_API" ? "erro" : "pendente";
    const SELO_AVISO = { pendente: ["roxo", "Pendente"], concluido: ["azul", "Concluído"], erro: ["vermelho", "Erro no envio"] };
    const TIPOS_AVISO = [["", "Todos"], ["ALERTA_RISCO", "Alerta de risco"], ["AVISO_ACADEMICO", "Aviso acadêmico"], ["LEMBRETE_AULA", "Lembrete de aula"]];
    const ICONE = nome => `/static/simpa/icons/${nome}.svg`;
    const tempo = iso => {
        const seg = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
        if (seg < 60) return "agora";
        if (seg < 3600) return `${Math.floor(seg / 60)}min atrás`;
        if (seg < 86400) return `${Math.floor(seg / 3600)}h atrás`;
        if (seg < 172800) return "ontem";
        if (seg < 7 * 86400) return `${Math.floor(seg / 86400)} dias atrás`;
        return new Date(iso).toLocaleDateString("pt-BR");
    };
    const doisDigitos = n => (n < 10 ? `0${n}` : String(n));
    // Avatar redondo de 30 px com as iniciais (o protótipo usa "A", "AL"…)
    const siglas = (texto, max = 1) => String(texto || "?").trim().split(/\s+/)
        .filter(p => p.length > 2 || /^[A-ZÁ-Ú]/.test(p)).slice(0, max).map(p => p[0]).join("").toUpperCase() || "?";
    const avatarMini = (texto, max = 1) => `<span class="avatar-mini" aria-hidden="true">${esc(siglas(texto, max))}</span>`;
    // "19:00 - 22:30" → "19h"; "19:30" → "19h30"
    const horaCurta = h => {
        const m = String(h || "").match(/(\d{1,2}):(\d{2})/);
        if (!m) return h || "";
        return `${Number(m[1])}h${m[2] === "00" ? "" : m[2]}`;
    };
    // Menus "Filtrar" do protótipo: rótulo + opções, com a escolhida marcada
    function menuFiltro(botao, rotulo, opcoes, atual, aoEscolher) {
        const menu = botao.nextElementSibling;
        menu.innerHTML = (rotulo ? `<p class="rotulo">${esc(rotulo)}</p>` : "") + opcoes.map(([v, r]) =>
            `<button type="button" role="menuitemradio" aria-checked="${v === atual}" data-valor="${esc(v)}" class="opcao ${v === atual ? "selecionada" : ""}"><span>${esc(r)}</span></button>`).join("");
        $$("button", menu).forEach(b => b.addEventListener("click", () => { U.fecharMenu(); aoEscolher(b.dataset.valor); }));
        U.abrirMenu(botao, menu);
    }
    const textoFiltro = (botao, texto) => { const t = $("[data-filtro-texto]", botao); if (t) t.textContent = texto; };

    const cache = {
        whatsapp: null,
        turmas: [],
        locais: [],
        duvidas: [],
        alunos: [],
        campusPontos: null,
        cursoTurma: "",
        filtroDuvida: "todas",
        cursoAviso: "",
        tipoAviso: "",
        statusAviso: "todos",
        ordemAvisos: "desc",
        avisosSelecionados: new Set(),
        limiteTurmas: 24,
        busca: "",
        turmaEditId: null,
        localEditId: null,
        turmaGerenciadaId: null,
    };

    function preencherSelect(select, opcoes, placeholder = null) {
        if (!select) return;
        const atual = select.value;
        let html = placeholder ? `<option value="">${esc(placeholder)}</option>` : "";
        html += opcoes.map(([v, r]) => `<option value="${esc(v)}">${esc(r)}</option>`).join("");
        select.innerHTML = html;
        if (atual && [...select.options].some(o => o.value === atual)) select.value = atual;
        select.sincronizar && select.sincronizar();
    }

    async function carregarBaseAlunosETurmas() {
        const tarefas = [];
        if (!cache.alunos.length) {
            tarefas.push(api("/api/painel/alunos/?por_pagina=500").then(d => { cache.alunos = d.resultados || []; }).catch(() => {}));
        }
        if (!cache.turmas.length) {
            tarefas.push(api("/api/turmas/").then(d => { cache.turmas = Array.isArray(d) ? d : (d.results || []); }).catch(() => {}));
        }
        if (tarefas.length) await Promise.all(tarefas);
    }

    // ------------------------------------------------------------------
    // 1. Avisos WhatsApp (IE03)
    // ------------------------------------------------------------------
    async function carregarAvisos() {
        try {
            const dados = await api("/api/comunidade/whatsapp/");
            cache.whatsapp = dados;
            renderizarAvisos(dados);
        } catch (err) {
            toast(erroMsg(err, "Não foi possível carregar os avisos do WhatsApp."), "erro");
        }
    }

    function avisosFiltrados(d) {
        const termo = cache.busca.toLowerCase();
        return (d.logs_recentes || []).filter(l => {
            if (cache.cursoAviso && l.estudante_curso !== cache.cursoAviso) return false;
            if (cache.tipoAviso && (l.tipo_notificacao || "ALERTA_RISCO") !== cache.tipoAviso) return false;
            if (!termo) return true;
            return [l.destinatario_nome, l.destinatario_telefone, l.estudante_matricula, l.mensagem]
                .some(v => String(v || "").toLowerCase().includes(termo));
        });
    }

    function renderizarAvisos(d) {
        $("#waModalNota").textContent = d.configurado
            ? "O aviso é enviado pela API do WhatsApp Business e fica registrado no SIMPA."
            : "Sem a chave do WhatsApp Business no servidor: o aviso fica registrado e você envia pelo link direto.";

        const base = avisosFiltrados(d);
        const contagem = { todos: base.length, pendente: 0, concluido: 0 };
        base.forEach(l => { const st = statusAviso(l.status_envio); if (st === "concluido") contagem.concluido += 1; else contagem.pendente += 1; });
        $("#chipsAvisos").innerHTML = [["todos", "Todos"], ["pendente", "Pendente"], ["concluido", "Concluído"]].map(([v, r]) =>
            `<button type="button" role="tab" class="chip ${cache.statusAviso === v ? "ativo" : ""}" aria-selected="${cache.statusAviso === v}" data-status-aviso="${v}"><span>${r} · ${contagem[v]}</span></button>`).join("");

        let logs = base.filter(l => cache.statusAviso === "todos"
            || (cache.statusAviso === "concluido") === (statusAviso(l.status_envio) === "concluido"));
        logs = logs.sort((a, b) => (new Date(a.criado_em) - new Date(b.criado_em)) * (cache.ordemAvisos === "asc" ? 1 : -1));
        cache.avisosVisiveis = logs;
        // Seleção só do que está na tela
        const ids = new Set(logs.map(l => l.id));
        [...cache.avisosSelecionados].forEach(id => { if (!ids.has(id)) cache.avisosSelecionados.delete(id); });

        const box = $("#linhasAvisos");
        if (!logs.length) {
            const termo = cache.busca;
            box.innerHTML = `<p class="tabela-vazia">${(d.logs_recentes || []).length
                ? `Nenhum aviso encontrado${termo ? ` para “${esc(termo)}”` : ""}.`
                : "Nenhum aviso enviado ainda. Use “Novo aviso” para avisar um aluno pelo WhatsApp."}</p>`;
        } else {
            box.innerHTML = logs.map((l, i) => {
                const st = statusAviso(l.status_envio);
                const [cor, rotulo] = SELO_AVISO[st];
                const sub = l.estudante_matricula || l.destinatario_telefone;
                return `${i ? '<div class="separador" style="margin:16px 0"></div>' : ""}
                <div class="tabela-linha linha-aviso" role="row" data-aviso="${l.id}">
                    <span><input type="checkbox" class="caixa" data-selecionar-aviso="${l.id}" aria-label="Selecionar aviso para ${esc(l.destinatario_nome)}" ${cache.avisosSelecionados.has(l.id) ? "checked" : ""}></span>
                    <div class="aviso-aluno">
                        ${avatarMini(l.destinatario_nome)}
                        <div class="aluno-textos">
                            <span class="aluno-nome-texto">${esc(l.destinatario_nome)}</span>
                            <span class="aluno-ra">${esc(sub)}</span>
                        </div>
                    </div>
                    <span class="aviso-msg" title="${esc(l.mensagem)}">${esc(l.mensagem)}</span>
                    <span><span class="selo ${cor}"><span>${rotulo}</span></span></span>
                    <span class="aviso-data">${esc(fmtDataHora(l.criado_em))}</span>
                    <span><a class="botao raio-12 aviso-enviar" href="${esc(linkWa(l.destinatario_telefone, l.mensagem))}" target="_blank" rel="noopener noreferrer" data-enviar-aviso="${l.id}" title="Abrir a conversa no WhatsApp">
                        <img class="icone" src="${ICONE("whatsapp")}" alt=""><span>Enviar</span></a></span>
                    <span class="acoes-celula"><button type="button" class="botao-acoes" data-acoes-aviso="${l.id}" aria-label="Ações do aviso" aria-haspopup="menu" aria-expanded="false">
                        <img class="icone" src="${ICONE("acoes")}" data-icone-ativo="${ICONE("acoes-ativo")}" alt=""></button></span>
                </div>`;
            }).join("") + '<div class="separador" style="margin-top:16px"></div>';
            cascata($$(":scope > .tabela-linha", box), { passo: 25, max: 10 });
        }
        atualizarSelecaoAvisos();
    }

    function atualizarSelecaoAvisos() {
        const visiveis = cache.avisosVisiveis || [];
        const n = cache.avisosSelecionados.size;
        const todas = $("#selecionarAvisos");
        todas.checked = n > 0 && n === visiveis.length;
        todas.indeterminate = n > 0 && n < visiveis.length;
        $("#exportarAvisosTexto").textContent = n ? `Exportar (${n})` : "Exportar";
    }

    async function mudarStatusAviso(log, concluido) {
        try {
            await api(`/api/comunidade/whatsapp/${log.id}/status/`, jsonOpts({ concluido }));
            toast(concluido ? "Aviso marcado como concluído." : "Aviso voltou para pendente.", "sucesso");
            carregarAvisos();
        } catch (err) {
            toast(erroMsg(err, "Não foi possível mudar o status do aviso."), "erro");
        }
    }

    $("#chipsAvisos").addEventListener("click", e => {
        const chip = e.target.closest("[data-status-aviso]");
        if (!chip || !cache.whatsapp) return;
        cache.statusAviso = chip.dataset.statusAviso;
        renderizarAvisos(cache.whatsapp);
    });
    $("#ordenarAvisos").addEventListener("click", e => {
        cache.ordemAvisos = cache.ordemAvisos === "desc" ? "asc" : "desc";
        e.currentTarget.classList.toggle("crescente", cache.ordemAvisos === "asc");
        if (cache.whatsapp) renderizarAvisos(cache.whatsapp);
    });
    $("#selecionarAvisos").addEventListener("change", e => {
        cache.avisosSelecionados = new Set(e.target.checked ? (cache.avisosVisiveis || []).map(l => l.id) : []);
        $$("[data-selecionar-aviso]").forEach(c => { c.checked = e.target.checked; });
        atualizarSelecaoAvisos();
    });
    $("#linhasAvisos").addEventListener("change", e => {
        const caixa = e.target.closest("[data-selecionar-aviso]");
        if (!caixa) return;
        const id = Number(caixa.dataset.selecionarAviso);
        if (caixa.checked) cache.avisosSelecionados.add(id); else cache.avisosSelecionados.delete(id);
        atualizarSelecaoAvisos();
    });
    $("#linhasAvisos").addEventListener("click", e => {
        const botao = e.target.closest("[data-acoes-aviso]");
        if (!botao) return;
        const log = (cache.avisosVisiveis || []).find(l => l.id === Number(botao.dataset.acoesAviso));
        if (!log) return;
        const st = statusAviso(log.status_envio);
        const opcoes = [];
        if (log.status_envio !== "ENVIADO") {
            opcoes.push(st === "concluido"
                ? { rotulo: "Marcar como pendente", executar: () => mudarStatusAviso(log, false) }
                : { rotulo: "Marcar como concluído", executar: () => mudarStatusAviso(log, true) });
        }
        opcoes.push({ rotulo: "Copiar mensagem", executar: async () => {
            try { await navigator.clipboard.writeText(log.mensagem); toast("Mensagem copiada.", "sucesso"); }
            catch (_) { toast("Não foi possível copiar a mensagem.", "erro"); }
        } });
        opcoes.push({ rotulo: "Novo aviso para este aluno", executar: () => abrirWhatsapp(
            { id: log.estudante, nome: log.destinatario_nome, telefone: log.destinatario_telefone }) });
        U.abrirMenuLinha(botao, opcoes);
    });

    $("#exportarAvisos").addEventListener("click", () => {
        const visiveis = cache.avisosVisiveis || [];
        const linhas = cache.avisosSelecionados.size ? visiveis.filter(l => cache.avisosSelecionados.has(l.id)) : visiveis;
        if (!linhas.length) { toast("Não há avisos para exportar.", "erro"); return; }
        const cel = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
        const csv = [["Aluno", "RA", "WhatsApp", "Tipo", "Mensagem", "Status", "Data"].map(cel).join(";")]
            .concat(linhas.map(l => [l.destinatario_nome, l.estudante_matricula, l.destinatario_telefone, l.tipo_notificacao,
                l.mensagem, SELO_AVISO[statusAviso(l.status_envio)][1], fmtDataHora(l.criado_em)].map(cel).join(";"))).join("\r\n");
        const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
        const a = Object.assign(document.createElement("a"), { href: url, download: "simpa-avisos.csv" });
        document.body.append(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        toast(`${linhas.length} aviso${linhas.length === 1 ? "" : "s"} exportado${linhas.length === 1 ? "" : "s"}.`, "sucesso");
    });

    $("#filtrarAvisosCurso").addEventListener("click", e => {
        const cursos = [...new Set((cache.whatsapp?.logs_recentes || []).map(l => l.estudante_curso).filter(Boolean)), ...(estado.cursos || [])];
        const opcoes = [["", "Todos"], ...[...new Set(cursos)].sort((a, b) => a.localeCompare(b, "pt-BR")).map(c => [c, c])];
        menuFiltro(e.currentTarget, "Curso", opcoes, cache.cursoAviso, v => {
            cache.cursoAviso = v;
            textoFiltro($("#filtrarAvisosCurso"), v ? `Filtrar · ${v}` : "Filtrar");
            if (cache.whatsapp) renderizarAvisos(cache.whatsapp);
        });
    });
    $("#filtrarAvisosTipo").addEventListener("click", e => {
        menuFiltro(e.currentTarget, "Tipo de aviso", TIPOS_AVISO, cache.tipoAviso, v => {
            cache.tipoAviso = v;
            textoFiltro($("#filtrarAvisosTipo"), v ? `Filtrar · ${TIPOS_AVISO.find(t => t[0] === v)[1]}` : "Filtrar");
            if (cache.whatsapp) renderizarAvisos(cache.whatsapp);
        });
    });

    // Cursos conhecidos (alunos, turmas e o filtro do painel), para os seletores de Curso
    function cursosConhecidos(extra = []) {
        const todos = [...(estado.cursos || []), ...cache.alunos.map(a => a.curso), ...cache.turmas.map(t => t.curso), ...extra];
        return [...new Set(todos.filter(Boolean))].sort((x, y) => x.localeCompare(y, "pt-BR"));
    }
    // Novo aviso: o Curso (opcional) filtra a lista de alunos; escolher o aluno preenche destinatário,
    // telefone e o curso dele
    function preencherAlunosAviso() {
        const curso = $("#waCursoSelect").value;
        preencherSelect($("#waAlunoSelect"),
            cache.alunos.filter(a => !curso || a.curso === curso).map(a => [String(a.id), a.nome]),
            "Selecionar");
    }
    async function abrirWhatsapp(aluno = null, extra = {}) {
        await carregarBaseAlunosETurmas();
        const form = $("#formWhatsapp");
        form.reset();
        $$("[data-erro]", form).forEach(x => { x.textContent = ""; });
        $("#waResultado").hidden = true;
        $("#waResultado").innerHTML = "";

        const doAluno = aluno && cache.alunos.find(a => a.id === aluno.id);
        preencherSelect($("#waCursoSelect"), cursosConhecidos().map(c => [c, c]), "Todos os cursos");
        $("#waCursoSelect").value = doAluno?.curso || "";
        $("#waCursoSelect").sincronizar?.();
        preencherAlunosAviso();
        $("#waTipo").value = "ALERTA_RISCO";
        $("#waTipo").sincronizar?.();

        if (aluno) {
            if ([...$("#waAlunoSelect").options].some(o => o.value === String(aluno.id))) {
                $("#waAlunoSelect").value = String(aluno.id);
                $("#waAlunoSelect").sincronizar?.();
            }
            form.destinatario_nome.value = aluno.nome || "";
            form.destinatario_telefone.value = aluno.telefone || doAluno?.telefone || "";
            if (extra.motivo || extra.recomendacao) {
                form.mensagem.value = `Olá, ${aluno.nome}! Aqui é do acompanhamento acadêmico SIMPA da UniEVANGÉLICA. `
                    + `Identificamos um ponto de atenção no seu semestre: ${extra.motivo || "Desempenho acadêmico"}. `
                    + `Recomendação: ${extra.recomendacao || "Procure a tutoria ou coordenação para apoio individualizado."}`;
            }
        } else {
            $("#waAlunoSelect").value = "";
            $("#waAlunoSelect").sincronizar?.();
        }
        abrirModal("#modalWhatsapp");
    }

    $("#waCursoSelect").addEventListener("change", preencherAlunosAviso);
    $("#waAlunoSelect").addEventListener("change", () => {
        const id = Number($("#waAlunoSelect").value);
        const aluno = cache.alunos.find(a => a.id === id);
        if (!aluno) return;
        const form = $("#formWhatsapp");
        form.destinatario_nome.value = aluno.nome || "";
        if (aluno.telefone) form.destinatario_telefone.value = aluno.telefone;
        if (aluno.curso && $("#waCursoSelect").value !== aluno.curso) {
            $("#waCursoSelect").value = aluno.curso;
            $("#waCursoSelect").sincronizar?.();
        }
    });

    $("#formWhatsapp").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            destinatario_nome: f.destinatario_nome.value.trim(),
            destinatario_telefone: f.destinatario_telefone.value.trim(),
            tipo_notificacao: $("#waTipo").value || "ALERTA_RISCO",
            mensagem: f.mensagem.value.trim(),
        };
        const alunoId = $("#waAlunoSelect").value;
        // Só envia aluno_id se for aluno real do banco (evita erro quando em modo demo)
        if (alunoId && estado.fonte !== "demo") corpo.aluno_id = Number(alunoId);

        let valido = true;
        if (!corpo.destinatario_nome) { $('[data-erro="destinatario_nome"]', f).textContent = "Informe o destinatário."; valido = false; }
        if (!corpo.destinatario_telefone) { $('[data-erro="destinatario_telefone"]', f).textContent = "Informe o telefone com DDD."; valido = false; }
        if (!valido) return;

        const btn = $("#enviarWhatsappBtn");
        btn.disabled = true;
        const box = $("#waResultado");
        box.hidden = true;
        try {
            const resp = await api("/api/comunidade/whatsapp/", jsonOpts(corpo));
            const direto = resp.link_acionamento_direto || linkWa(corpo.destinatario_telefone, corpo.mensagem);
            box.className = `wa-resultado ${resp.sucesso ? "" : "erro"}`;
            box.innerHTML = `
                <p><strong>${esc(resp.status === "ENVIADO" ? "Mensagem enviada via Meta Cloud API" : "Notificação registrada no SIMPA")}</strong></p>
                <p class="small">${esc(resp.mensagem || "Pronto para abrir a conversa diretamente no WhatsApp.")}</p>
                <div class="wa-resultado-acoes">
                    <a class="botao botao-primario" href="${esc(direto)}" target="_blank" rel="noopener noreferrer"><span>Abrir no WhatsApp Web / App</span></a>
                </div>`;
            box.hidden = false;
            // O formulário fica limpo para um próximo aviso; o resultado continua com o link deste
            f.reset();
            ["#waCursoSelect", "#waTipo"].forEach(sel => $(sel).sincronizar?.());
            preencherAlunosAviso();
            toast("Aviso registrado com sucesso.", "sucesso");
            carregarAvisos();
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível registrar o aviso no WhatsApp.");
        } finally {
            btn.disabled = false;
        }
    });

    $("#novoAvisoWhatsapp")?.addEventListener("click", () => abrirWhatsapp());

    // ------------------------------------------------------------------
    // 2. Turmas e Locais de Aula (IE04)
    // ------------------------------------------------------------------
    const ehEquipe = () => Boolean((window.SIMPA_USUARIO || { eh_equipe: true }).eh_equipe);
    async function carregarTurmas() {
        try {
            const [turmasResp, locaisResp] = await Promise.all([api("/api/turmas/"), api("/api/turmas/locais/")]);
            cache.turmas = Array.isArray(turmasResp) ? turmasResp : (turmasResp.results || []);
            cache.locais = Array.isArray(locaisResp) ? locaisResp : (locaisResp.results || []);
            renderizarTurmasELocais();
        } catch (err) {
            toast(erroMsg(err, "Não foi possível carregar turmas e locais."), "erro");
        }
    }

    function htmlTurma(t) {
        const loc = t.local_aula_detalhes;
        const local = loc ? `${loc.bloco}, ${loc.sala}` : "Local a definir";
        const quando = [t.dia_semana, horaCurta(t.horario)].filter(Boolean).join(", ") || "Horário a definir";
        const total = t.total_estudantes ?? 0;
        return `
        <article class="cartao turma-cartao" data-turma-id="${t.id}">
            <div class="turma-topo">
                <div class="turma-nome">
                    <span>${esc(t.nome)}</span>
                    <span class="cinza">${esc(t.codigo)}</span>
                </div>
                ${ehEquipe() ? `<button class="botao-acoes" type="button" data-editar-turma="${t.id}" title="Editar turma" aria-label="Editar ${esc(t.nome)}">
                    <img class="icone" src="${ICONE("nova-conversa")}" alt="">
                </button>` : ""}
            </div>
            <p class="rotulo">Mentores</p>
            <div class="turma-pessoa">
                ${avatarMini(t.professor || "?", 2)}
                <div class="turma-pessoa-textos"><span>${esc(t.professor || "A definir")}</span><span class="cinza">Professor</span></div>
            </div>
            <hr class="divisor">
            <p class="rotulo">Informações</p>
            <div class="turma-info">
                <span><img class="icone" src="${ICONE("localizacao")}" alt="">${esc(local)}</span>
                <span class="cinza" aria-hidden="true">·</span>
                <span><img class="icone" src="${ICONE("calendario")}" alt="">${esc(quando)}</span>
            </div>
            <hr class="divisor">
            <p class="rotulo">WhatsApp</p>
            <div class="turma-wa">
                <div class="turma-wa-grupo">${avatarMini(t.nome, 2)}<span class="cinza">${esc(t.nome)}</span></div>
                ${t.link_grupo_whatsapp ? `<div class="turma-wa-acoes">
                    <a class="botao" href="${esc(t.link_grupo_whatsapp)}" target="_blank" rel="noopener noreferrer"><img class="icone" src="${ICONE("whatsapp")}" alt=""><span>Abrir grupo</span></a>
                    <button class="botao" type="button" data-copiar-wa="${esc(t.link_grupo_whatsapp)}"><span>Copiar convite</span></button>
                </div>` : `<span class="cinza small">Sem grupo cadastrado</span>`}
            </div>
            <hr class="divisor">
            <div class="turma-acoes">
                ${loc ? `<button type="button" class="botao" data-mapa-bloco="${esc(loc.bloco)}"><span>Ver no mapa</span></button>` : ""}
                ${ehEquipe() ? `<button type="button" class="botao" data-gerenciar-turma="${t.id}"><span>Alunos (${total})</span></button>`
                    : `<span class="botao estatico"><span>Alunos (${total})</span></span>`}
            </div>
        </article>`;
    }

    function renderizarTurmasELocais() {
        const termo = cache.busca.toLowerCase();
        const turmas = cache.turmas.filter(t => {
            if (cache.cursoTurma && t.curso !== cache.cursoTurma) return false;
            if (!termo) return true;
            return [t.nome, t.codigo, t.curso, t.professor, t.local_aula_detalhes?.bloco, t.local_aula_detalhes?.sala]
                .some(v => String(v || "").toLowerCase().includes(termo));
        });

        const grade = $("#turmasGrade");
        if (!turmas.length) {
            grade.innerHTML = `<p class="extras-vazio">Nenhuma turma encontrada${termo ? ` para “${esc(cache.busca)}”` : ""}.</p>`;
        } else {
            const visiveis = turmas.slice(0, cache.limiteTurmas);
            grade.innerHTML = visiveis.map(htmlTurma).join("")
                + (turmas.length > visiveis.length ? `<div class="turmas-mais"><button type="button" class="botao" data-mais-turmas><span>Mostrar mais turmas (${turmas.length - visiveis.length})</span></button></div>` : "");
            cascata($$(":scope > .turma-cartao", grade), { passo: 30, max: 12 });
        }

        const locais = cache.locais.filter(l => !termo
            || [l.campus, l.bloco, l.sala, l.tipo_espaco].some(v => String(v || "").toLowerCase().includes(termo)));
        $("#locaisResumo").textContent = `${locais.length} local${locais.length === 1 ? "" : "is"}`;
        $("#locaisGrade").innerHTML = locais.length ? locais.map(l => `
            <div class="local-item">
                <div class="local-item-topo">
                    <span class="local-item-nome"><img class="icone" src="${ICONE("localizacao")}" alt="">${esc(l.bloco)}, ${esc(l.sala)}</span>
                    ${ehEquipe() ? `<button type="button" class="botao-acoes" data-editar-local="${l.id}" title="Editar local" aria-label="Editar ${esc(l.sala)}">
                        <img class="icone" src="${ICONE("nova-conversa")}" alt="">
                    </button>` : ""}
                </div>
                <span class="cinza">${esc(l.tipo_espaco)}${l.andar ? ` · ${esc(l.andar)}` : ""} · ${l.capacidade} lugares</span>
                <div class="turma-acoes"><button type="button" class="botao" data-mapa-bloco="${esc(l.bloco)}"><span>Ver no mapa</span></button></div>
            </div>`).join("") : `<p class="cinza">Nenhum local cadastrado ainda.</p>`;
    }

    async function abrirMapaParaBloco(blocoNome) {
        try {
            if (!cache.campusPontos) {
                const d = await api("/api/campus/");
                cache.campusPontos = d.pontos || [];
            }
            const limpo = String(blocoNome || "").trim().toLowerCase();
            const letra = limpo.replace(/^bloco\s+/i, "").trim();
            const ponto = cache.campusPontos.find(p =>
                String(p.codigo || "").toLowerCase() === letra
                || String(p.nome || "").toLowerCase() === limpo
                || String(p.nome || "").toLowerCase().includes(limpo)
            );
            location.hash = "mapa";
            if (ponto && window.SIMPA_GPS?.focar) {
                setTimeout(() => window.SIMPA_GPS.focar(ponto.codigo, false), 120);
            }
        } catch (_) {
            location.hash = "mapa";
        }
    }

    $("#filtrarTurmas").addEventListener("click", e => {
        const cursos = [...new Set(cache.turmas.map(t => t.curso).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
        menuFiltro(e.currentTarget, "Curso", [["", "Todos"], ...cursos.map(c => [c, c])], cache.cursoTurma, v => {
            cache.cursoTurma = v;
            cache.limiteTurmas = 24;
            textoFiltro($("#filtrarTurmas"), v ? `Filtrar · ${v}` : "Filtrar");
            renderizarTurmasELocais();
        });
    });

    $("#secao-turmas").addEventListener("click", e => {
        const mapa = e.target.closest("[data-mapa-bloco]");
        if (mapa) { abrirMapaParaBloco(mapa.dataset.mapaBloco); return; }
        if (e.target.closest("[data-mais-turmas]")) { cache.limiteTurmas += 24; renderizarTurmasELocais(); return; }
        const copiar = e.target.closest("[data-copiar-wa]");
        if (copiar) {
            navigator.clipboard.writeText(copiar.dataset.copiarWa)
                .then(() => toast("Convite do grupo copiado.", "sucesso"))
                .catch(() => toast("Não foi possível copiar o convite.", "erro"));
            return;
        }
        const editTurma = e.target.closest("[data-editar-turma]");
        if (editTurma) { abrirModalTurma(cache.turmas.find(t => t.id === Number(editTurma.dataset.editarTurma))); return; }
        const gerTurma = e.target.closest("[data-gerenciar-turma]");
        if (gerTurma) { abrirModalTurmaAlunos(cache.turmas.find(t => t.id === Number(gerTurma.dataset.gerenciarTurma))); return; }
        const editLocal = e.target.closest("[data-editar-local]");
        if (editLocal) { abrirModalLocal(cache.locais.find(l => l.id === Number(editLocal.dataset.editarLocal))); }
    });

    // Nova turma / Editar turma (protótipo): "Horário" junta dia e hora ("Quinta-feira, 19h") e o período sai do
    // código da turma (ES0404-2026.2-A → 2026/2); sem período no código, vale o semestre atual (ou o da turma).
    const DIAS = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
    const semAcentoTurma = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const ehDia = t => DIAS.some(d => semAcentoTurma(t).startsWith(semAcentoTurma(d)));
    function lerHorario(texto) {
        const partes = String(texto || "").split(",").map(p => p.trim()).filter(Boolean);
        let dia = "", hora = "";
        partes.forEach(p => { if (!dia && ehDia(p)) dia = p.charAt(0).toUpperCase() + p.slice(1); else hora = hora ? `${hora}, ${p}` : p; });
        // "19h" / "19h30" / "19" → "19:00" / "19:30" (o cartão mostra de novo como "19h")
        const m = hora.match(/^(\d{1,2})\s*(?:h|:)?\s*(\d{2})?\s*h?$/i);
        if (m && Number(m[1]) < 24) hora = `${m[1].padStart(2, "0")}:${m[2] || "00"}`;
        return { dia, hora };
    }
    function periodoDoCodigo(codigo, atual) {
        const m = String(codigo || "").match(/(20\d{2})[.\/-]?([12])(?!\d)/);
        if (m) return `${m[1]}/${m[2]}`;
        if (atual) return atual;
        const hoje = new Date();
        return `${hoje.getFullYear()}/${hoje.getMonth() < 6 ? 1 : 2}`;
    }
    function abrirModalTurma(turma = null) {
        cache.turmaEditId = turma ? turma.id : null;
        cache.turmaEditando = turma;
        const f = $("#formTurma");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        $("#turmaModalTitulo").textContent = turma ? "Editar turma" : "Nova turma";
        $("#salvarTurmaBtn span").textContent = turma ? "Salvar" : "Registrar";
        const cursos = cursosConhecidos(turma ? [turma.curso] : []);
        preencherSelect($("#turmaCursoSelect"), cursos.map(c => [c, c]), cursos.length ? null : "Nenhum curso cadastrado");
        $("#turmaCursoSelect").value = turma?.curso || cache.cursoTurma || cursos[0] || "";
        $("#turmaCursoSelect").sincronizar?.();
        preencherSelect($("#turmaLocalSelect"),
            cache.locais.map(l => [String(l.id), `${l.bloco}, ${l.sala}`]),
            "Não definido"
        );
        $("#turmaLocalSelect").value = turma?.local_aula ? String(turma.local_aula) : "";
        $("#turmaLocalSelect").sincronizar?.();
        if (turma) {
            f.nome.value = turma.nome || "";
            f.codigo.value = turma.codigo || "";
            f.professor.value = turma.professor || "";
            // O horário guardado vai inteiro (ex.: "19:00 - 22:30") para não perder o fim da aula ao salvar
            f.quando.value = [turma.dia_semana, turma.horario].filter(Boolean).join(", ");
            f.link_grupo_whatsapp.value = turma.link_grupo_whatsapp || "";
        }
        abrirModal("#modalTurma");
    }

    $("#novaTurma")?.addEventListener("click", () => abrirModalTurma());
    $("#formTurma").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const turma = cache.turmaEditando;
        const { dia, hora } = lerHorario(f.quando.value);
        const codigo = f.codigo.value.trim().toUpperCase();
        const corpo = {
            nome: f.nome.value.trim(),
            codigo,
            curso: $("#turmaCursoSelect").value,
            periodo: periodoDoCodigo(codigo, turma?.periodo),
            professor: f.professor.value.trim(),
            carga_horaria: turma?.carga_horaria || 60,
            dia_semana: dia,
            horario: hora,
            local_aula: $("#turmaLocalSelect").value ? Number($("#turmaLocalSelect").value) : null,
            link_grupo_whatsapp: f.link_grupo_whatsapp.value.trim(),
        };
        let valido = true;
        if (!corpo.curso) { $('[data-erro="curso"]', f).textContent = "Escolha o curso."; valido = false; }
        if (!corpo.nome) { $('[data-erro="nome"]', f).textContent = "Informe a disciplina."; valido = false; }
        if (!corpo.codigo) { $('[data-erro="codigo"]', f).textContent = "Informe o código."; valido = false; }
        if (!valido) return;
        const btn = $("#salvarTurmaBtn");
        btn.disabled = true;
        try {
            const url = cache.turmaEditId ? `/api/turmas/${cache.turmaEditId}/` : "/api/turmas/";
            await api(url, jsonOpts(corpo, cache.turmaEditId ? "PATCH" : "POST"));
            fecharModais();
            toast(cache.turmaEditId ? "Turma atualizada." : "Turma registrada.", "sucesso");
            carregarTurmas();
        } catch (err) {
            if (err.dados && typeof err.dados === "object") {
                const ONDE = { periodo: "codigo", dia_semana: "horario", carga_horaria: "geral", local_aula: "geral" };
                for (const [k, v] of Object.entries(err.dados)) {
                    const alvo = $(`[data-erro="${ONDE[k] || k}"]`, f) || $('[data-erro="geral"]', f);
                    alvo.textContent = Array.isArray(v) ? v.join(" ") : String(v);
                }
            } else {
                $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível salvar a turma.");
            }
        } finally {
            btn.disabled = false;
        }
    });

    function abrirModalLocal(local = null) {
        cache.localEditId = local ? local.id : null;
        const f = $("#formLocal");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        $("#localModalTitulo").textContent = local ? "Editar local de aula" : "Novo local de aula";
        if (local) {
            f.campus.value = local.campus || "";
            f.bloco.value = local.bloco || "";
            f.sala.value = local.sala || "";
            f.andar.value = local.andar || "";
            f.capacidade.value = local.capacidade || 45;
            f.tipo_espaco.value = local.tipo_espaco || "Sala de Aula";
        }
        abrirModal("#modalLocal");
    }

    $("#formLocal").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            campus: f.campus.value.trim(),
            bloco: f.bloco.value.trim(),
            sala: f.sala.value.trim(),
            andar: f.andar.value.trim(),
            capacidade: Number(f.capacidade.value || 45),
            tipo_espaco: f.tipo_espaco.value.trim() || "Sala de Aula",
        };
        const btn = $("#salvarLocalBtn");
        btn.disabled = true;
        try {
            const url = cache.localEditId ? `/api/turmas/locais/${cache.localEditId}/` : "/api/turmas/locais/";
            await api(url, jsonOpts(corpo, cache.localEditId ? "PATCH" : "POST"));
            fecharModais();
            toast(cache.localEditId ? "Local atualizado." : "Local cadastrado.", "sucesso");
            carregarTurmas();
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível salvar o local.");
        } finally {
            btn.disabled = false;
        }
    });

    async function abrirModalTurmaAlunos(turma) {
        if (!turma) return;
        cache.turmaGerenciadaId = turma.id;
        $("#turmaAlunosTitulo").textContent = `${turma.codigo} — ${turma.nome}`;
        $("#turmaAlunosSub").textContent = `${turma.curso} · ${turma.periodo}`;
        await carregarBaseAlunosETurmas();
        abrirModal("#modalTurmaAlunos");
        await atualizarListaAlunosTurma();
    }

    async function atualizarListaAlunosTurma() {
        if (!cache.turmaGerenciadaId) return;
        try {
            const matriculados = await api(`/api/turmas/${cache.turmaGerenciadaId}/alunos/`);
            const idsMat = new Set(matriculados.map(a => a.id));
            const candidatos = cache.alunos.filter(a => !idsMat.has(a.id));
            preencherSelect($("#turmaMatricularSelect"), candidatos.map(a => [String(a.id), `${a.nome} (${a.matricula})`]), "Selecionar aluno para matricular");
            $("#turmaAlunosLista").innerHTML = matriculados.length ? matriculados.map(a => `
                <div class="turma-aluno-linha">
                    <div>
                        <p>${esc(a.nome)}</p>
                        <p class="small">${esc(a.matricula)} · ${esc(a.email || "")}</p>
                    </div>
                    <button type="button" class="botao" data-desmatricular="${a.id}"><span>Remover</span></button>
                </div>`).join("") : `<p class="small">Nenhum aluno matriculado nesta turma.</p>`;
        } catch (err) {
            $("#turmaAlunosLista").innerHTML = `<p class="small">${esc(erroMsg(err, "Não foi possível carregar os alunos."))}</p>`;
        }
    }

    $("#confirmarMatricularBtn").addEventListener("click", async () => {
        const estId = $("#turmaMatricularSelect").value;
        if (!estId || !cache.turmaGerenciadaId) return;
        try {
            await api(`/api/turmas/${cache.turmaGerenciadaId}/matricular/`, jsonOpts({ estudante_id: Number(estId) }));
            toast("Aluno matriculado na turma.", "sucesso");
            await Promise.all([atualizarListaAlunosTurma(), carregarTurmas()]);
        } catch (err) {
            toast(erroMsg(err, "Não foi possível matricular o aluno."), "erro");
        }
    });

    $("#turmaAlunosLista").addEventListener("click", async e => {
        const b = e.target.closest("[data-desmatricular]");
        if (!b || !cache.turmaGerenciadaId) return;
        try {
            await api(`/api/turmas/${cache.turmaGerenciadaId}/desmatricular/`, jsonOpts({ estudante_id: Number(b.dataset.desmatricular) }));
            toast("Aluno desmatriculado.", "sucesso");
            await Promise.all([atualizarListaAlunosTurma(), carregarTurmas()]);
        } catch (err) {
            toast(erroMsg(err, "Não foi possível desmatricular."), "erro");
        }
    });

    // ------------------------------------------------------------------
    // 3. Fórum de Dúvidas da Comunidade (IE02)
    // ------------------------------------------------------------------
    async function carregarDuvidas() {
        try {
            const dados = await api("/api/comunidade/duvidas/");
            cache.duvidas = Array.isArray(dados) ? dados : (dados.results || []);
            renderizarDuvidas();
        } catch (err) {
            toast(erroMsg(err, "Não foi possível carregar as dúvidas."), "erro");
        }
    }

    const FILTROS_DUVIDA = [["todas", "Todas"], ["abertas", "Em aberto"], ["resolvidas", "Resolvidas"], ["minhas", "Minhas dúvidas"]];
    const meuUsuario = () => (window.SIMPA_USUARIO || {}).username;

    function htmlResposta(r) {
        return `<div class="comentario">
            ${avatarMini(r.autor_nome || r.autor_username, 1)}
            <div class="corpo"><span class="quem">${esc(r.autor_nome || r.autor_username)} <span class="quando" title="${esc(new Date(r.criado_em).toLocaleString("pt-BR"))}">· ${tempo(r.criado_em)}</span>${r.eh_solucao ? ` <span class="selo azul"><span>Solução</span></span>` : ""}</span>
            <p>${esc(r.conteudo)}</p></div></div>`;
    }

    function htmlDuvida(d) {
        const autor = d.autor_nome || d.autor_username;
        const respostas = d.respostas || [];
        return `
        <article class="cartao postagem duvida-cartao" data-duvida-id="${d.id}">
            <div class="postagem-topo">
                <div class="autor">
                    ${avatarMini(autor)}
                    <span class="duvida-autor">${esc(autor)} <span class="quando" title="${esc(new Date(d.criado_em).toLocaleString("pt-BR"))}">· ${tempo(d.criado_em)}${d.turma_nome || d.disciplina_nome ? ` · ${esc(d.turma_nome || d.disciplina_nome)}` : ""}</span></span>
                    <span class="selo ${d.resolvido ? "azul" : "roxo"}"><span>${d.resolvido ? "Resolvida" : "Em aberto"}</span></span>
                </div>
                ${d.pode_gerenciar ? `<button type="button" class="botao-acoes" data-menu-duvida="${d.id}" aria-label="Ações da dúvida" aria-haspopup="menu" aria-expanded="false">
                    <img class="icone" src="${ICONE("acoes")}" data-icone-ativo="${ICONE("acoes-ativo")}" alt=""></button>` : ""}
            </div>
            <h3 class="duvida-titulo">${esc(d.titulo)}</h3>
            <p class="postagem-texto">${esc(d.conteudo)}</p>
            <div class="engajamento">
                <button type="button" class="acao-post ${d.apoiei ? "ativo" : ""}" data-apoiar-duvida="${d.id}" aria-pressed="${Boolean(d.apoiei)}" title="Também tenho esta dúvida" aria-label="Apoiar (${d.total_apoios || 0})">
                    <img class="icone" src="${ICONE(d.apoiei ? "engajar-ativo" : "engajar")}" alt=""><span>${d.total_apoios || 0}</span></button>
                <span class="acao-post" aria-label="Respostas (${respostas.length})"><img class="icone" src="${ICONE("comentar")}" alt=""><span>${doisDigitos(respostas.length)}</span></span>
            </div>
            <div class="comentarios">
                <p class="comentarios-titulo">Respostas (${doisDigitos(respostas.length)})</p>
                ${respostas.map(htmlResposta).join("")}
                <form class="campo-enviar" data-responder-duvida="${d.id}">
                    <label class="sr-only" for="responder-${d.id}">Resposta</label>
                    <input id="responder-${d.id}" name="conteudo" maxlength="2000" placeholder="Escreva um comentário" autocomplete="off" required>
                    <button type="submit" aria-label="Enviar resposta"><img class="icone" src="${ICONE("enviar")}" alt=""></button>
                </form>
            </div>
        </article>`;
    }

    function renderizarDuvidas() {
        textoFiltro($("#filtrarDuvidas"), FILTROS_DUVIDA.find(f => f[0] === cache.filtroDuvida)[1]);
        const termo = cache.busca.toLowerCase();
        const lista = cache.duvidas.filter(d => {
            if (cache.filtroDuvida === "abertas" && d.resolvido) return false;
            if (cache.filtroDuvida === "resolvidas" && !d.resolvido) return false;
            if (cache.filtroDuvida === "minhas" && d.autor_username !== meuUsuario()) return false;
            if (!termo) return true;
            return [d.titulo, d.conteudo, d.disciplina_nome, d.turma_nome, d.autor_nome]
                .some(v => String(v || "").toLowerCase().includes(termo));
        });

        const box = $("#duvidasLista");
        box.classList.toggle("vazia", !lista.length);
        if (!lista.length) {
            box.innerHTML = `<p class="extras-vazio">Nenhuma dúvida encontrada${termo ? ` para “${esc(cache.busca)}”` : ""}.</p>`;
            return;
        }
        box.innerHTML = lista.map(htmlDuvida).join("");
        cascata($$(":scope > .duvida-cartao", box), { passo: 30, max: 10 });
    }

    $("#filtrarDuvidas").addEventListener("click", e => {
        menuFiltro(e.currentTarget, null, FILTROS_DUVIDA, cache.filtroDuvida, v => { cache.filtroDuvida = v; renderizarDuvidas(); });
    });

    $("#duvidasLista").addEventListener("click", async e => {
        const apoiar = e.target.closest("[data-apoiar-duvida]");
        if (apoiar) {
            const id = Number(apoiar.dataset.apoiarDuvida);
            try {
                const r = await api(`/api/comunidade/duvidas/${id}/apoiar/`, jsonOpts({}));
                const d = cache.duvidas.find(x => x.id === id);
                if (d) { d.apoiei = r.apoiei; d.total_apoios = r.total_apoios; }
                apoiar.classList.toggle("ativo", r.apoiei);
                apoiar.setAttribute("aria-pressed", String(r.apoiei));
                $("img", apoiar).src = ICONE(r.apoiei ? "engajar-ativo" : "engajar");
                $("span", apoiar).textContent = r.total_apoios;
                if (r.apoiei) { apoiar.classList.remove("pulsar"); void apoiar.offsetWidth; apoiar.classList.add("pulsar"); }
            } catch (err) {
                toast(erroMsg(err, "Não foi possível apoiar a dúvida agora."), "erro");
            }
            return;
        }
        const menu = e.target.closest("[data-menu-duvida]");
        if (!menu) return;
        const d = cache.duvidas.find(x => x.id === Number(menu.dataset.menuDuvida));
        if (!d) return;
        U.abrirMenuLinha(menu, [
            { rotulo: d.resolvido ? "Marcar como não resolvida" : "Marcar como resolvida", executar: async () => {
                try {
                    await api(`/api/comunidade/duvidas/${d.id}/marcar-resolvido/`, jsonOpts({}));
                    toast(d.resolvido ? "Dúvida reaberta." : "Dúvida marcada como resolvida.", "sucesso");
                    carregarDuvidas();
                } catch (err) {
                    toast(erroMsg(err, "Somente o autor ou a equipe pode alterar este status."), "erro");
                }
            } },
            { rotulo: "Excluir dúvida", executar: async () => {
                const excluir = async () => {
                    try {
                        await api(`/api/comunidade/duvidas/${d.id}/`, { method: "DELETE", headers: { "X-CSRFToken": csrf() } });
                        toast("Dúvida excluída.", "sucesso");
                        carregarDuvidas();
                    } catch (err) {
                        toast(erroMsg(err, "Não foi possível excluir a dúvida."), "erro");
                    }
                };
                if (U.confirmar) U.confirmar("Excluir dúvida", `A dúvida “${d.titulo}” e as respostas dela serão excluídas. Essa ação não pode ser desfeita.`, excluir);
                else if (confirm("Excluir esta dúvida?")) excluir();
            } },
        ]);
    });

    $("#duvidasLista").addEventListener("submit", async e => {
        const form = e.target.closest("[data-responder-duvida]");
        if (!form) return;
        e.preventDefault();
        const id = Number(form.dataset.responderDuvida);
        const conteudo = form.conteudo.value.trim();
        if (!conteudo) return;
        try {
            await api(`/api/comunidade/duvidas/${id}/responder/`, jsonOpts({ conteudo }));
            toast("Resposta publicada.", "sucesso");
            carregarDuvidas();
        } catch (err) {
            toast(erroMsg(err, "Não foi possível enviar a resposta."), "erro");
        }
    });

    $("#novaDuvida").addEventListener("click", async () => {
        await carregarBaseAlunosETurmas();
        const f = $("#formDuvida");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        preencherSelect($("#duvidaTurmaSelect"), cache.turmas.map(t => [String(t.id), `${t.codigo} · ${t.nome}`]), "Geral");
        abrirModal("#modalDuvida");
    });

    $("#formDuvida").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            titulo: f.titulo.value.trim(),
            disciplina_nome: f.disciplina_nome.value.trim(),
            conteudo: f.conteudo.value.trim(),
        };
        if ($("#duvidaTurmaSelect").value) corpo.turma = Number($("#duvidaTurmaSelect").value);
        if (corpo.titulo.length < 5) { $('[data-erro="titulo"]', f).textContent = "Use pelo menos 5 caracteres no título."; return; }
        if (!corpo.conteudo) { $('[data-erro="conteudo"]', f).textContent = "Descreva sua dúvida."; return; }

        const btn = $("#salvarDuvidaBtn");
        btn.disabled = true;
        try {
            await api("/api/comunidade/duvidas/", jsonOpts(corpo));
            fecharModais();
            toast("Dúvida publicada na comunidade.", "sucesso");
            carregarDuvidas();
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível publicar a dúvida.");
        } finally {
            btn.disabled = false;
        }
    });

    // ------------------------------------------------------------------
    // 4. Meu Perfil e Avatar (IE01)
    // ------------------------------------------------------------------
    // A mesma foto aparece no botão do cabeçalho, no topo do menu e no modal.
    // Sem foto, duas iniciais (como o servidor desenha o cabeçalho): "Geovani Dias" → "GD".
    const iniciaisPerfil = nome => String(nome || "U").trim().split(/\s+/).slice(0, 2).map(p => p[0]).join("").toUpperCase() || "U";
    function htmlAvatar(url, nome) {
        return url ? `<img src="${esc(url)}" alt="">` : `<span>${esc(iniciaisPerfil(nome))}</span>`;
    }
    function atualizarAvatarCabecalho(url, nome) {
        const botao = $("#botaoPerfil");
        if (botao) botao.innerHTML = url ? `<img src="${esc(url)}" alt="Foto de ${esc(nome || "")}">` : `<span>${esc(iniciaisPerfil(nome))}</span>`;
        const menu = $("#menuPerfilAvatar");
        if (menu) menu.innerHTML = htmlAvatar(url, nome);
        const modal = $("#perfilModalAvatar");
        if (modal) {
            const trocar = $(".avatar-trocar", modal);
            modal.innerHTML = htmlAvatar(url, nome);
            if (trocar) modal.append(trocar);
        }
    }

    $("#abrirMeuPerfil")?.addEventListener("click", async () => {
        U.fecharMenu();
        const f = $("#formPerfil");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        f.uf.sincronizar?.();
        abrirModal("#modalPerfil");
        try {
            const p = await api("/api/perfil/");
            $("#perfilModalNome").textContent = p.nome || p.username;
            $("#perfilModalUsuario").textContent = "@" + (p.username || "");
            f.biografia.value = p.biografia || "";
            f.instituicao.value = p.instituicao || "";
            f.cidade.value = p.cidade || "";
            f.uf.value = p.uf || "GO";
            f.uf.sincronizar?.();
            f.telefone.value = p.telefone || "";
            f.notificacoes_whatsapp.checked = Boolean(p.notificacoes_whatsapp);
            atualizarAvatarCabecalho(p.avatar_url, p.nome || p.username);
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível carregar seu perfil.");
        }
    });

    $("#formPerfil")?.addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            biografia: f.biografia.value.trim(),
            instituicao: f.instituicao.value.trim(),
            cidade: f.cidade.value.trim(),
            uf: f.uf.value,
            telefone: f.telefone.value.trim(),
            notificacoes_whatsapp: f.notificacoes_whatsapp.checked,
        };
        const btn = $("#salvarPerfilBtn");
        btn.disabled = true;
        try {
            const p = await api("/api/perfil/", jsonOpts(corpo, "PUT"));
            atualizarAvatarCabecalho(p.avatar_url, p.nome || p.username);
            fecharModais();
            toast("Perfil atualizado com sucesso.", "sucesso");
            if (estado.secao === "meu-painel") carregarMeuPainel();
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível salvar o perfil.");
        } finally {
            btn.disabled = false;
        }
    });

    // Trocar a foto: a imagem é recortada no centro e reduzida para 256 × 256 (JPEG) antes do envio
    function reduzirFoto(arquivo) {
        return new Promise((resolve, reject) => {
            const url = URL.createObjectURL(arquivo);
            const img = new Image();
            img.onload = () => {
                const lado = Math.min(img.naturalWidth, img.naturalHeight);
                const c = document.createElement("canvas");
                c.width = c.height = 256;
                const ctx = c.getContext("2d");
                ctx.fillStyle = "#1E2123";
                ctx.fillRect(0, 0, 256, 256);
                ctx.drawImage(img, (img.naturalWidth - lado) / 2, (img.naturalHeight - lado) / 2, lado, lado, 0, 0, 256, 256);
                URL.revokeObjectURL(url);
                c.toBlob(b => b ? resolve(b) : reject(new Error("falha")), "image/jpeg", 0.88);
            };
            img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("imagem inválida")); };
            img.src = url;
        });
    }
    $("#perfilModalAvatar")?.addEventListener("click", () => $("#perfilModalArquivo").click());
    $("#perfilModalArquivo")?.addEventListener("change", async e => {
        const arquivo = e.target.files[0];
        e.target.value = "";
        if (!arquivo) return;
        const erro = $('#formPerfil [data-erro="geral"]');
        erro.textContent = "";
        if (!/^image\/(png|jpeg|webp)$/.test(arquivo.type)) {
            erro.textContent = "Use uma imagem PNG, JPG ou WebP.";
            return;
        }
        const av = $("#perfilModalAvatar");
        av.classList.add("enviando");
        try {
            const dados = new FormData();
            dados.append("arquivo", await reduzirFoto(arquivo), "foto.jpg");
            const p = await api("/api/perfil/avatar/", { method: "POST", body: dados, headers: { "X-CSRFToken": csrf() } });
            atualizarAvatarCabecalho(p.avatar_url, p.nome || p.username);
            toast("Foto de perfil atualizada.", "sucesso");
        } catch (err) {
            erro.textContent = erroMsg(err, "Não foi possível trocar a foto.");
        } finally {
            av.classList.remove("enviando");
        }
    });

    // ------------------------------------------------------------------
    // 5. Meu Desempenho (visão exclusiva do Aluno)
    // ------------------------------------------------------------------
    async function carregarMeuPainel() {
        try {
            const d = await api("/api/meu-desempenho/");
            renderizarMeuPainel(d);
        } catch (err) {
            toast(erroMsg(err, "Não foi possível carregar seu desempenho acadêmico."), "erro");
        }
    }

    function renderizarMeuPainel(d) {
        const est = d.estudante || {};
        const res = d.resumo || {};
        $("#alunoPainelNome").textContent = est.nome || "Meu desempenho";
        $("#alunoPainelMeta").textContent = `RA ${est.matricula || "—"} · ${est.curso || "Sem curso vinculado"}`;

        const statusClasse = res.status === "Regular" ? "azul" : res.status === "Atenção" ? "roxo" : res.status === "Crítico" ? "vermelho" : "neutro";
        const badge = $("#alunoStatusBadge");
        badge.className = `selo ${statusClasse}`;
        $("span", badge).textContent = res.status || "Sem dados";

        $("#alunoMediaGeral").textContent = res.media !== null && res.media !== undefined ? Number(res.media).toFixed(2) : "—";
        $("#alunoFreqMedia").textContent = res.frequencia !== null && res.frequencia !== undefined ? `${Number(res.frequencia).toFixed(1)}%` : "—";
        $("#alunoRiscoScore").textContent = res.nivel && res.nivel !== "SEM DADOS" ? `${res.risco}%` : "—";
        const nivelSelo = $("#alunoNivelSelo");
        nivelSelo.className = `selo ${statusClasse}`;
        $("span", nivelSelo).textContent = res.status || "Sem dados";

        const notas = d.notas || [];
        $("#alunoNotasCount").textContent = `${notas.length} disciplina${notas.length === 1 ? "" : "s"}`;
        $("#alunoNotasLinhas").innerHTML = notas.length ? notas.map((n, i) => {
            const sitCls = n.situacao === "Aprovado" ? "azul" : n.situacao === "Recuperação" ? "roxo" : n.situacao === "Alerta" ? "vermelho" : "neutro";
            return `${i ? '<div class="separador" style="margin:12px 0"></div>' : ""}
            <div class="tabela-linha linha-aviso" role="row">
                <div class="aluno-textos">
                    <span class="aluno-nome-texto">${esc(n.disciplina)}</span>
                    <span class="aluno-ra">${esc(n.codigo)}</span>
                </div>
                <span class="small">${esc(n.periodo)}</span>
                <span>${n.nota !== null && n.nota !== undefined ? Number(n.nota).toFixed(1) : "—"}</span>
                <span>${n.frequencia !== null && n.frequencia !== undefined ? `${Math.round(n.frequencia)}%` : "—"}</span>
                <span><span class="selo ${sitCls}"><span>${esc(n.situacao)}</span></span></span>
            </div>`;
        }).join("") : `<p class="tabela-vazia">Nenhuma disciplina lançada ainda para este RA.</p>`;

        const itensMotivos = [
            ...(d.motivos || []).map(m => `<li class="${res.nivel === "ALTO" ? "critico" : "atencao"}"><span>${esc(m)}</span></li>`),
            ...(d.recomendacoes || []).map(r => `<li class="neutro"><span>Recomendação: ${esc(r)}</span></li>`),
        ];
        $("#alunoMotivosRecs").innerHTML = itensMotivos.length ? itensMotivos.join("") : `<li class="neutro"><span>Tudo regular até o momento.</span></li>`;

        const avisos = d.avisos || [];
        $("#alunoAvisosLista").innerHTML = avisos.length ? avisos.map(a => `
            <div class="grupo-wa-item">
                <div class="grupo-wa-topo">
                    <span class="small">${esc(a.tipo || "AVISO")}</span>
                    <span class="small">${esc(fmtDataHora(a.criado_em))}</span>
                </div>
                <p class="small" style="color:var(--branco);line-height:1.4;">${esc(a.mensagem)}</p>
            </div>`).join("") : `<p class="small">Você ainda não recebeu notificações de acompanhamento no WhatsApp.</p>`;

        const turmas = d.turmas || [];
        $("#alunoTurmasLista").innerHTML = turmas.length ? turmas.map(t => `
            <article class="cartao turma-cartao">
                <div class="turma-topo">
                    <div>
                        <span class="selo azul" style="margin-bottom:6px;"><span>${esc(t.codigo)}</span></span>
                        <h3 class="turma-titulo">${esc(t.nome)}</h3>
                    </div>
                </div>
                <div class="turma-meta">
                    <span><strong>Professor:</strong> ${esc(t.professor)}</span>
                    <span><strong>Horário:</strong> ${esc(t.dia_semana || "—")} · ${esc(t.horario || "—")}</span>
                    <span><strong>Local:</strong> ${esc(t.local)}</span>
                </div>
                <div class="turma-acoes">
                    ${t.bloco ? `<button type="button" class="botao" data-mapa-bloco="${esc(t.bloco)}"><span>Ver no mapa</span></button>` : ""}
                    ${t.link_grupo_whatsapp ? `<a class="botao" href="${esc(t.link_grupo_whatsapp)}" target="_blank" rel="noopener noreferrer"><span>Grupo WhatsApp</span></a>` : ""}
                </div>
            </article>`).join("") : `<p class="small">Consulte todas as turmas e horários em <a href="#turmas" style="color:var(--azul)">Social → Turmas</a>.</p>`;
    }

    $("#alunoTurmasLista")?.addEventListener("click", e => {
        const mapa = e.target.closest("[data-mapa-bloco]");
        if (mapa) abrirMapaParaBloco(mapa.dataset.mapaBloco);
    });

    // ------------------------------------------------------------------
    // API pública consumida por painel.js
    // ------------------------------------------------------------------
    window.SIMPA_EXTRAS = {
        abrir(secao) {
            if (secao === "meu-painel") carregarMeuPainel();
            if (secao === "avisos") carregarAvisos();
            if (secao === "turmas") carregarTurmas();
            if (secao === "duvidas") carregarDuvidas();
        },
        buscar(termo) {
            cache.busca = termo || "";
            if (estado.secao === "avisos" && cache.whatsapp) renderizarAvisos(cache.whatsapp);
            if (estado.secao === "turmas") renderizarTurmasELocais();
            if (estado.secao === "duvidas") renderizarDuvidas();
        },
        atualizar() {
            const tarefas = [];
            if (estado.secao === "meu-painel") tarefas.push(carregarMeuPainel());
            if (estado.secao === "avisos") tarefas.push(carregarAvisos());
            if (estado.secao === "turmas") tarefas.push(carregarTurmas());
            if (estado.secao === "duvidas") tarefas.push(carregarDuvidas());
            return Promise.all(tarefas);
        },
        abrirWhatsapp,
    };

    // Caso a página já abra em uma das novas seções pelo hash ou como Aluno
    const secaoInicial = location.hash.slice(1).split("/")[0] || (ehEquipe() ? "dashboard" : "meu-painel");
    if (["meu-painel", "avisos", "turmas", "duvidas"].includes(secaoInicial)) {
        window.SIMPA_EXTRAS.abrir(secaoInicial);
    }
})();

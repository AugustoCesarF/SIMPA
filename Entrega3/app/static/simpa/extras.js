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
    const seloStatusWa = s => s === "ENVIADO" ? ["azul", "Enviado (API)"]
        : s === "ERRO_API" ? ["vermelho", "Erro API"]
        : ["roxo", "Pendente API · Link pronto"];

    const cache = {
        whatsapp: null,
        turmas: [],
        locais: [],
        duvidas: [],
        alunos: [],
        campusPontos: null,
        cursoTurma: "",
        filtroDuvida: "todas",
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

    function renderizarAvisos(d) {
        const badge = $("#waStatusBadge");
        badge.className = `selo ${d.configurado ? "azul" : "roxo"}`;
        $("span", badge).textContent = d.configurado ? "Meta Cloud API ativa" : "Modo link direto (Meta pendente)";
        $("#waIntegracaoNome").textContent = d.integracao_oficial || "Meta WhatsApp Business Cloud API";
        $("#waTotalLogs").textContent = String(d.total_notificacoes_registradas ?? (d.logs_recentes || []).length);
        $("#waTotalGrupos").textContent = String((d.turmas_whatsapp || []).length);
        $("#waModoTexto").textContent = d.configurado ? "Disparo automático" : "Link direto + Log";
        $("#waCredSelo").className = `selo ${d.configurado ? "azul" : "neutro"}`;
        $("#waCredSelo span").textContent = d.configurado ? "Token ativo" : "Sem token no .env";
        $("#waPoliticaMeta").textContent = d.politica_meta_grupos || "";

        const termo = cache.busca.toLowerCase();
        const logs = (d.logs_recentes || []).filter(l => !termo
            || l.destinatario_nome.toLowerCase().includes(termo)
            || l.destinatario_telefone.toLowerCase().includes(termo)
            || l.mensagem.toLowerCase().includes(termo));
        $("#waLogsResumo").textContent = `${logs.length} registro${logs.length === 1 ? "" : "s"}`;

        const box = $("#linhasAvisos");
        if (!logs.length) {
            box.innerHTML = `<p class="tabela-vazia">Nenhum aviso registrado${termo ? ` para “${esc(cache.busca)}”` : ""}. Clique em “Novo aviso WhatsApp” para iniciar.</p>`;
        } else {
            box.innerHTML = logs.map((l, i) => {
                const [cls, rot] = seloStatusWa(l.status_envio);
                return `${i ? '<div class="separador" style="margin:12px 0"></div>' : ""}
                <div class="tabela-linha linha-aviso" role="row">
                    <div class="aluno-textos">
                        <span class="aluno-nome-texto">${esc(l.destinatario_nome)}</span>
                        <span class="aluno-ra">${esc(l.destinatario_telefone)}</span>
                    </div>
                    <div>
                        <span class="small">${esc(l.tipo_notificacao || "ALERTA_RISCO")}</span>
                        <p class="aviso-msg-previa" title="${esc(l.mensagem)}">${esc(l.mensagem)}</p>
                    </div>
                    <span><span class="selo ${cls}"><span>${esc(rot)}</span></span></span>
                    <span class="small">${esc(fmtDataHora(l.criado_em))}</span>
                    <span class="acoes-celula">
                        <a class="botao raio-10" href="${esc(linkWa(l.destinatario_telefone, l.mensagem))}" target="_blank" rel="noopener noreferrer" title="Abrir conversa no WhatsApp">
                            <span>Abrir</span>
                        </a>
                    </span>
                </div>`;
            }).join("");
            cascata($$(":scope > .tabela-linha", box), { passo: 25, max: 10 });
        }

        const gruposBox = $("#gruposWaLista");
        const grupos = (d.turmas_whatsapp || []).filter(t => !termo
            || t.nome.toLowerCase().includes(termo)
            || t.codigo.toLowerCase().includes(termo)
            || t.curso.toLowerCase().includes(termo));
        if (!grupos.length) {
            gruposBox.innerHTML = `<p class="small">Nenhuma turma com link de grupo cadastrado. Adicione em <a href="#turmas" style="color:var(--azul)">Turmas e locais</a>.</p>`;
        } else {
            gruposBox.innerHTML = grupos.map(t => `
                <div class="grupo-wa-item">
                    <div class="grupo-wa-topo">
                        <div>
                            <p>${esc(t.nome)}</p>
                            <p class="small">${esc(t.codigo)} · ${esc(t.curso)}</p>
                        </div>
                        <span class="selo azul"><span>${esc(t.dia_semana || "Turma")}</span></span>
                    </div>
                    <div class="grupo-wa-acoes">
                        <a class="botao" href="${esc(t.link_grupo_whatsapp)}" target="_blank" rel="noopener noreferrer"><span>Entrar / Abrir grupo</span></a>
                        <button class="botao" type="button" data-copiar-wa="${esc(t.link_grupo_whatsapp)}"><span>Copiar convite</span></button>
                    </div>
                </div>`).join("");
        }
    }

    $("#gruposWaLista").addEventListener("click", async e => {
        const b = e.target.closest("[data-copiar-wa]");
        if (!b) return;
        try {
            await navigator.clipboard.writeText(b.dataset.copiarWa);
            toast("Link do grupo copiado.", "sucesso");
        } catch (_) {
            toast("Não foi possível copiar o link.", "erro");
        }
    });

    async function abrirWhatsapp(aluno = null, extra = {}) {
        await carregarBaseAlunosETurmas();
        const form = $("#formWhatsapp");
        form.reset();
        $$("[data-erro]", form).forEach(x => { x.textContent = ""; });
        $("#waResultado").hidden = true;
        $("#waResultado").innerHTML = "";

        preencherSelect($("#waAlunoSelect"),
            cache.alunos.map(a => [String(a.id), `${a.nome} (${a.matricula})`]),
            "Selecionar ou preencher manualmente"
        );
        preencherSelect($("#waTurmaSelect"),
            cache.turmas.map(t => [String(t.id), `${t.codigo} · ${t.nome}`]),
            "Nenhuma"
        );

        if (aluno) {
            if ([...$("#waAlunoSelect").options].some(o => o.value === String(aluno.id))) {
                $("#waAlunoSelect").value = String(aluno.id);
                $("#waAlunoSelect").sincronizar?.();
            }
            form.destinatario_nome.value = aluno.nome || "";
            form.destinatario_telefone.value = aluno.telefone || "";
            if (extra.motivo || extra.recomendacao) {
                form.mensagem.value = `Olá, ${aluno.nome}! Aqui é do acompanhamento acadêmico SIMPA da UniEVANGÉLICA. `
                    + `Identificamos um ponto de atenção no seu semestre: ${extra.motivo || "Desempenho acadêmico"}. `
                    + `Recomendação: ${extra.recomendacao || "Procure a tutoria ou coordenação para apoio individualizado."}`;
            }
        }
        abrirModal("#modalWhatsapp");
    }

    $("#waAlunoSelect").addEventListener("change", () => {
        const id = Number($("#waAlunoSelect").value);
        const aluno = cache.alunos.find(a => a.id === id);
        if (!aluno) return;
        const form = $("#formWhatsapp");
        form.destinatario_nome.value = aluno.nome || "";
        if (aluno.telefone) form.destinatario_telefone.value = aluno.telefone;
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
        const turmaId = $("#waTurmaSelect").value;
        // Só envia aluno_id se for aluno real do banco (evita erro quando em modo demo)
        if (alunoId && estado.fonte !== "demo") corpo.aluno_id = Number(alunoId);
        if (turmaId) corpo.turma_id = Number(turmaId);

        let valido = true;
        if (!corpo.destinatario_nome) { $('[data-erro="destinatario_nome"]', f).textContent = "Informe o destinatário."; valido = false; }
        if (!corpo.destinatario_telefone) { $('[data-erro="destinatario_telefone"]', f).textContent = "Informe o WhatsApp com DDD."; valido = false; }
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
            toast("Aviso registrado com sucesso.", "sucesso");
            carregarAvisos();
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível registrar o aviso no WhatsApp.");
        } finally {
            btn.disabled = false;
        }
    });

    $("#novoAvisoWhatsapp")?.addEventListener("click", () => abrirWhatsapp());
    $("#atualizarAvisos")?.addEventListener("click", carregarAvisos);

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

    function renderizarTurmasELocais() {
        const cursos = [...new Set(cache.turmas.map(t => t.curso).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
        const chipsBox = $("#chipsCursoTurma");
        chipsBox.innerHTML = [["", "Todos os cursos"], ...cursos.map(c => [c, c])].map(([v, r]) =>
            `<button type="button" role="tab" class="chip ${cache.cursoTurma === v ? "ativo" : ""}" data-curso-turma="${esc(v)}" aria-selected="${cache.cursoTurma === v}"><span>${esc(r)}</span></button>`
        ).join("");

        const termo = cache.busca.toLowerCase();
        const turmas = cache.turmas.filter(t => {
            if (cache.cursoTurma && t.curso !== cache.cursoTurma) return false;
            if (!termo) return true;
            return [t.nome, t.codigo, t.curso, t.professor, t.local_aula_detalhes?.bloco, t.local_aula_detalhes?.sala]
                .some(v => String(v || "").toLowerCase().includes(termo));
        });

        const grade = $("#turmasGrade");
        if (!turmas.length) {
            grade.innerHTML = `<article class="cartao"><p class="tabela-vazia">Nenhuma turma encontrada${termo ? ` para “${esc(cache.busca)}”` : ""}.</p></article>`;
        } else {
            grade.innerHTML = turmas.map(t => {
                const loc = t.local_aula_detalhes;
                const localTexto = loc ? `${loc.sala} · ${loc.bloco}${loc.andar ? ` (${loc.andar})` : ""}` : "Local não alocado";
                return `
                <article class="cartao turma-cartao" data-turma-id="${t.id}">
                    <div class="turma-topo">
                        <div>
                            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                                <span class="selo azul"><span>${esc(t.codigo)}</span></span>
                                <span class="small">${esc(t.curso)}</span>
                            </div>
                            <h3 class="turma-titulo">${esc(t.nome)}</h3>
                        </div>
                        ${ehEquipe() ? `<button class="botao-acoes" type="button" data-editar-turma="${t.id}" title="Editar turma" aria-label="Editar ${esc(t.nome)}">
                            <img class="icone" src="/static/simpa/icons/editar.svg" alt="">
                        </button>` : ""}
                    </div>
                    <div class="turma-meta">
                        <span><strong>Professor:</strong> ${esc(t.professor || "A definir")} · ${esc(t.periodo)}</span>
                        <span><strong>Horário:</strong> ${esc(t.dia_semana || "—")} · ${esc(t.horario || "—")}</span>
                        <span><strong>Local:</strong> ${esc(localTexto)}</span>
                        <span><strong>Alunos:</strong> ${t.total_estudantes ?? 0} matriculado${t.total_estudantes === 1 ? "" : "s"}</span>
                    </div>
                    <div class="turma-acoes">
                        ${loc ? `<button type="button" class="botao" data-mapa-bloco="${esc(loc.bloco)}"><span>Ver no mapa</span></button>` : ""}
                        ${t.link_grupo_whatsapp ? `<a class="botao" href="${esc(t.link_grupo_whatsapp)}" target="_blank" rel="noopener noreferrer"><span>Grupo WhatsApp</span></a>` : ""}
                        ${ehEquipe() ? `<button type="button" class="botao" data-gerenciar-turma="${t.id}"><span>Alunos (${t.total_estudantes ?? 0})</span></button>` : ""}
                    </div>
                </article>`;
            }).join("");
            cascata($$(":scope > .turma-cartao", grade), { passo: 30, max: 12 });
        }

        const locais = cache.locais.filter(l => !termo
            || [l.campus, l.bloco, l.sala, l.tipo_espaco].some(v => String(v || "").toLowerCase().includes(termo)));
        $("#locaisResumo").textContent = `${locais.length} local${locais.length === 1 ? "" : "is"}`;
        $("#locaisGrade").innerHTML = locais.length ? locais.map(l => `
            <div class="local-item">
                <div class="local-item-topo">
                    <strong>${esc(l.sala)} · ${esc(l.bloco)}</strong>
                    ${ehEquipe() ? `<button type="button" class="botao-acoes" data-editar-local="${l.id}" title="Editar local" aria-label="Editar ${esc(l.sala)}">
                        <img class="icone" src="/static/simpa/icons/editar.svg" alt="">
                    </button>` : ""}
                </div>
                <span class="small">${esc(l.campus)}</span>
                <span class="small">${esc(l.tipo_espaco)}${l.andar ? ` · ${esc(l.andar)}` : ""} · ${l.capacidade} lugares</span>
                <div class="grupo-wa-acoes">
                    <button type="button" class="botao" data-mapa-bloco="${esc(l.bloco)}"><span>Ver no mapa</span></button>
                </div>
            </div>`).join("") : `<p class="small">Nenhum local cadastrado ainda.</p>`;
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

    $("#chipsCursoTurma").addEventListener("click", e => {
        const chip = e.target.closest("[data-curso-turma]");
        if (!chip) return;
        cache.cursoTurma = chip.dataset.cursoTurma;
        renderizarTurmasELocais();
    });

    $("#secao-turmas").addEventListener("click", e => {
        const mapa = e.target.closest("[data-mapa-bloco]");
        if (mapa) { abrirMapaParaBloco(mapa.dataset.mapaBloco); return; }
        const editTurma = e.target.closest("[data-editar-turma]");
        if (editTurma) { abrirModalTurma(cache.turmas.find(t => t.id === Number(editTurma.dataset.editarTurma))); return; }
        const gerTurma = e.target.closest("[data-gerenciar-turma]");
        if (gerTurma) { abrirModalTurmaAlunos(cache.turmas.find(t => t.id === Number(gerTurma.dataset.gerenciarTurma))); return; }
        const editLocal = e.target.closest("[data-editar-local]");
        if (editLocal) { abrirModalLocal(cache.locais.find(l => l.id === Number(editLocal.dataset.editarLocal))); }
    });

    function abrirModalTurma(turma = null) {
        cache.turmaEditId = turma ? turma.id : null;
        const f = $("#formTurma");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        $("#turmaModalTitulo").textContent = turma ? "Editar turma" : "Nova turma";
        preencherSelect($("#turmaLocalSelect"),
            cache.locais.map(l => [String(l.id), `${l.sala} (${l.bloco})`]),
            "Sem local alocado"
        );
        if (turma) {
            f.nome.value = turma.nome || "";
            f.codigo.value = turma.codigo || "";
            f.curso.value = turma.curso || "";
            f.periodo.value = turma.periodo || "2026/2";
            f.professor.value = turma.professor || "";
            f.carga_horaria.value = turma.carga_horaria || 60;
            f.dia_semana.value = turma.dia_semana || "Segunda-feira";
            f.horario.value = turma.horario || "19:00 - 22:30";
            f.link_grupo_whatsapp.value = turma.link_grupo_whatsapp || "";
            $("#turmaLocalSelect").value = turma.local_aula ? String(turma.local_aula) : "";
            $("#turmaLocalSelect").sincronizar?.();
        }
        abrirModal("#modalTurma");
    }

    $("#novaTurma")?.addEventListener("click", () => abrirModalTurma());
    $("#formTurma").addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            nome: f.nome.value.trim(),
            codigo: f.codigo.value.trim().toUpperCase(),
            curso: f.curso.value.trim(),
            periodo: f.periodo.value.trim(),
            professor: f.professor.value.trim(),
            carga_horaria: Number(f.carga_horaria.value || 60),
            dia_semana: f.dia_semana.value.trim(),
            horario: f.horario.value.trim(),
            local_aula: $("#turmaLocalSelect").value ? Number($("#turmaLocalSelect").value) : null,
            link_grupo_whatsapp: f.link_grupo_whatsapp.value.trim(),
        };
        const btn = $("#salvarTurmaBtn");
        btn.disabled = true;
        try {
            const url = cache.turmaEditId ? `/api/turmas/${cache.turmaEditId}/` : "/api/turmas/";
            await api(url, jsonOpts(corpo, cache.turmaEditId ? "PATCH" : "POST"));
            fecharModais();
            toast(cache.turmaEditId ? "Turma atualizada." : "Turma criada com sucesso.", "sucesso");
            carregarTurmas();
        } catch (err) {
            if (err.dados && typeof err.dados === "object") {
                for (const [k, v] of Object.entries(err.dados)) {
                    const alvo = $(`[data-erro="${k}"]`, f) || $('[data-erro="geral"]', f);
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

    $("#novoLocal")?.addEventListener("click", () => abrirModalLocal());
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

    function renderizarDuvidas() {
        $$("#chipsDuvidas .chip").forEach(c => {
            const ativo = c.dataset.filtroDuvida === cache.filtroDuvida;
            c.classList.toggle("ativo", ativo);
            c.setAttribute("aria-selected", String(ativo));
        });
        const termo = cache.busca.toLowerCase();
        const lista = cache.duvidas.filter(d => {
            if (cache.filtroDuvida === "abertas" && d.resolvido) return false;
            if (cache.filtroDuvida === "resolvidas" && !d.resolvido) return false;
            if (!termo) return true;
            return [d.titulo, d.conteudo, d.disciplina_nome, d.turma_nome, d.autor_nome]
                .some(v => String(v || "").toLowerCase().includes(termo));
        });

        const box = $("#duvidasLista");
        if (!lista.length) {
            box.innerHTML = `<article class="cartao"><p class="tabela-vazia">Nenhuma dúvida encontrada${termo ? ` para “${esc(cache.busca)}”` : ""}. Publique a primeira pergunta para a turma!</p></article>`;
            return;
        }
        box.innerHTML = lista.map(d => `
            <article class="cartao duvida-cartao" data-duvida-id="${d.id}">
                <div class="duvida-topo">
                    <div class="autor">
                        <span class="avatar-pessoa pequeno">${esc(iniciais(d.autor_nome || d.autor_username))}</span>
                        <div class="textos">
                            <span>${esc(d.autor_nome || d.autor_username)}</span>
                            <span class="quando small">${esc(fmtDataHora(d.criado_em))}</span>
                        </div>
                    </div>
                    <div class="duvida-badges">
                        ${d.disciplina_nome ? `<span class="selo neutro"><span>${esc(d.disciplina_nome)}</span></span>` : ""}
                        ${d.turma_nome ? `<span class="selo roxo"><span>${esc(d.turma_nome)}</span></span>` : ""}
                        <span class="selo ${d.resolvido ? "azul" : "roxo"}"><span>${d.resolvido ? "Resolvida" : "Em aberto"}</span></span>
                    </div>
                </div>
                <h3 class="duvida-titulo">${esc(d.titulo)}</h3>
                <p class="duvida-texto">${esc(d.conteudo)}</p>
                <div class="duvida-acoes">
                    <span class="small">${d.total_respostas || 0} resposta${d.total_respostas === 1 ? "" : "s"}</span>
                    <div class="grupo-wa-acoes">
                        <button type="button" class="botao" data-resolver-duvida="${d.id}">${d.resolvido ? "<span>Reabrir</span>" : "<span>Marcar como resolvida</span>"}</button>
                    </div>
                </div>
                <div class="duvida-respostas">
                    ${(d.respostas || []).map(r => `
                        <div class="duvida-resposta-item ${r.eh_solucao ? "solucao" : ""}">
                            <span class="avatar-pessoa pequeno">${esc(iniciais(r.autor_nome || r.autor_username))}</span>
                            <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:6px;">
                                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                                    <span class="small" style="color:var(--branco)">${esc(r.autor_nome || r.autor_username)}</span>
                                    <span class="small">${esc(fmtDataHora(r.criado_em))}</span>
                                    ${r.eh_solucao ? `<span class="selo azul"><span>Solução</span></span>` : ""}
                                </div>
                                <p style="line-height:1.4;white-space:pre-wrap;">${esc(r.conteudo)}</p>
                            </div>
                        </div>`).join("")}
                    <form class="form-comentario" data-responder-duvida="${d.id}">
                        <input type="text" name="conteudo" placeholder="Escreva uma resposta para ajudar…" maxlength="2000" required>
                        <button class="botao botao-primario compacto" type="submit"><span>Responder</span></button>
                    </form>
                </div>
            </article>`).join("");
        cascata($$(":scope > .duvida-cartao", box), { passo: 30, max: 10 });
    }

    $("#chipsDuvidas").addEventListener("click", e => {
        const chip = e.target.closest("[data-filtro-duvida]");
        if (!chip) return;
        cache.filtroDuvida = chip.dataset.filtroDuvida;
        renderizarDuvidas();
    });

    $("#duvidasLista").addEventListener("click", async e => {
        const resBtn = e.target.closest("[data-resolver-duvida]");
        if (!resBtn) return;
        const id = Number(resBtn.dataset.resolverDuvida);
        try {
            await api(`/api/comunidade/duvidas/${id}/marcar-resolvido/`, jsonOpts({}));
            toast("Status da dúvida atualizado.", "sucesso");
            carregarDuvidas();
        } catch (err) {
            toast(erroMsg(err, "Somente o autor ou professor pode alterar este status."), "erro");
        }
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
    function atualizarAvatarCabecalho(url, nome) {
        const botao = $("#botaoPerfil");
        if (!botao) return;
        if (url) {
            botao.innerHTML = `<img src="${esc(url)}" alt="Foto de ${esc(nome || "")}">`;
        } else {
            botao.innerHTML = `<span>${esc(iniciais(nome || "U"))}</span>`;
        }
    }

    $("#abrirMeuPerfil")?.addEventListener("click", async () => {
        U.fecharMenu();
        const f = $("#formPerfil");
        f.reset();
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        abrirModal("#modalPerfil");
        try {
            const p = await api("/api/perfil/");
            $("#perfilModalNome").textContent = p.nome || p.username;
            $("#perfilModalEmail").textContent = p.email || "";
            f.avatar_url.value = p.avatar_url || "";
            f.telefone.value = p.telefone || "";
            f.matricula_ra.value = p.matricula_ra || "";
            f.curso.value = p.curso || "";
            f.cidade.value = p.cidade || "";
            f.biografia.value = p.biografia || "";
            f.notificacoes_whatsapp.checked = Boolean(p.notificacoes_whatsapp);
            const av = $("#perfilModalAvatar");
            av.innerHTML = p.avatar_url ? `<img src="${esc(p.avatar_url)}" alt="">` : esc(iniciais(p.nome || p.username));
        } catch (err) {
            $('[data-erro="geral"]', f).textContent = erroMsg(err, "Não foi possível carregar seu perfil.");
        }
    });

    $("#formPerfil")?.addEventListener("submit", async e => {
        e.preventDefault();
        const f = e.currentTarget;
        $$("[data-erro]", f).forEach(x => { x.textContent = ""; });
        const corpo = {
            avatar_url: f.avatar_url.value.trim(),
            telefone: f.telefone.value.trim(),
            matricula_ra: f.matricula_ra.value.trim(),
            curso: f.curso.value.trim(),
            cidade: f.cidade.value.trim(),
            biografia: f.biografia.value.trim(),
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
            </article>`).join("") : `<p class="small">Consulte todas as turmas e horários em <a href="#turmas" style="color:var(--azul)">Turmas e locais</a>.</p>`;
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

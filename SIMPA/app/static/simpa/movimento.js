/* SIMPA — sistema de movimento único para todos os módulos (Dashboard, Alunos, Intervenções,
   Social, Atlas, Mapa e telas de acesso).

   Regras:
   - Durações e curvas vêm sempre destas constantes (e dos tokens --dur-* e --ease-* do movimento.css).
   - Entradas sobem um pouco e aparecem; saídas descem/somem mais rápido e com curva de "saída".
   - Listas entram em cascata; trocas de conteúdo são cruzadas (sai, troca, entra).
   - "Reduzir movimento" no sistema operacional desliga tudo (as funções terminam na hora).
   O painel e os outros módulos usam window.SIMPA_MOV (ou a ponte window.SIMPA_UTIL). */
(function () {
    "use strict";

    // Durações em milissegundos. Use sempre um destes nomes, nunca um número solto.
    const DUR = {
        micro: 120,    // pressionar, marcar, trocar ícone, aparecer/sumir de botões
        rapido: 180,   // menus, saídas, passos de navegação, foco
        medio: 260,    // entradas padrão, toasts, modais, mensagens
        lento: 420,    // trocas de comunidade e de conversa, cartões grandes
        grafico: 700,  // gráficos e barras que crescem
    };
    // Curvas: "saida" desacelera ao chegar (entradas); "entrada" acelera ao sair; "suave" para trocas no lugar
    const CURVA = {
        saida: "cubic-bezier(0.16, 1, 0.3, 1)",
        entrada: "cubic-bezier(0.7, 0, 0.84, 0)",
        suave: "cubic-bezier(0.65, 0, 0.35, 1)",
    };
    const ESPERA_CASCATA = 35;   // ms entre um item e o próximo
    const MAX_CASCATA = 12;      // depois desse item, todos entram juntos (listas longas não demoram)

    const reduzido = window.matchMedia("(prefers-reduced-motion: reduce)");
    const semMovimento = () => reduzido.matches;

    // Base de toda animação: sem API de animação ou com "reduzir movimento", não anima.
    function animar(alvo, quadros, opcoes = {}) {
        if (!alvo || semMovimento() || !alvo.animate) return null;
        return alvo.animate(quadros, { duration: DUR.medio, easing: CURVA.saida, fill: "backwards", ...opcoes });
    }

    // Entrada: aparece e sobe (ou desce) um pouco.
    function entrar(alvo, { y = 8, escala = 1, dur = DUR.medio, atraso = 0 } = {}) {
        const de = { opacity: 0, transform: `translateY(${y}px) scale(${escala})` };
        return animar(alvo, [de, { opacity: 1, transform: "none" }], { duration: dur, delay: atraso });
    }

    // Saída: some e devolve uma Promise que resolve ao terminar (ou na hora, sem movimento).
    function sair(alvo, { x = 0, y = 0, escala = 1, dur = DUR.rapido, atraso = 0 } = {}) {
        return new Promise(resolver => {
            const anim = animar(alvo, [
                { opacity: 1, transform: "none" },
                { opacity: 0, transform: `translate(${x}px, ${y}px) scale(${escala})` },
            ], { duration: dur, easing: CURVA.entrada, fill: "forwards", delay: atraso });
            if (!anim) return resolver();
            anim.onfinish = () => resolver();
            anim.oncancel = () => resolver();
        });
    }

    // Troca de conteúdo: o atual sai, "mudar" roda e o novo entra. Sem movimento, só troca.
    function trocar(alvo, mudar, { y = 6 } = {}) {
        return sair(alvo, { dur: DUR.micro }).then(() => {
            mudar();
            entrar(alvo, { y, dur: DUR.medio });
        });
    }

    // Cascata: cada item sobe e aparece um pouco depois do anterior.
    // Com "assinatura", só anima quando o conteúdo do recipiente muda (não a cada redesenho).
    function cascata(itens, { y = 8, passo = ESPERA_CASCATA, max = MAX_CASCATA, duracao = DUR.medio, atraso = 0, recipiente = null, assinatura = null } = {}) {
        if (recipiente && assinatura !== null) {
            if (recipiente.dataset.cascata === assinatura) return;
            recipiente.dataset.cascata = assinatura;
        }
        if (semMovimento()) return;
        [...itens].forEach((el, i) => entrar(el, { y, dur: duracao, atraso: atraso + Math.min(i, max) * passo }));
    }

    // Listas redesenhadas com frequência: a cascata roda na primeira vez e depois só nos itens novos.
    // "chave" é o atributo data-* que identifica cada item.
    const vistosPorLista = new WeakMap();
    function cascataNovos(recipiente, chave, opcoes = {}) {
        const itens = [...recipiente.children].filter(el => el.dataset && el.dataset[chave] !== undefined);
        const vistos = vistosPorLista.get(recipiente);
        const novos = vistos ? itens.filter(el => !vistos.has(el.dataset[chave])) : itens;
        vistosPorLista.set(recipiente, new Set(itens.map(el => el.dataset[chave])));
        cascata(novos, opcoes);
    }

    const suavizar = t => 1 - Math.pow(1 - t, 3);

    // Interpola de 0 a 1 quadro a quadro (rosca, contadores e barras)
    function interpolar(duracao, aCadaQuadro, atraso = 0) {
        if (semMovimento()) { aCadaQuadro(1); return () => {}; }
        let inicio = null, id = 0, ativo = true;
        const passo = agora => {
            if (!ativo) return;
            if (inicio === null) inicio = agora + atraso;
            const t = Math.min(1, Math.max(0, (agora - inicio) / duracao));
            aCadaQuadro(suavizar(t));
            if (t < 1) id = requestAnimationFrame(passo);
        };
        aCadaQuadro(0);
        id = requestAnimationFrame(passo);
        return () => { ativo = false; cancelAnimationFrame(id); aCadaQuadro(1); };
    }

    // Mostrar/ocultar com transição, respeitando o atributo hidden
    function mostrar(no, quadros) {
        no._saida && no._saida.cancel();
        no._saida = null;
        no.hidden = false;
        animar(no, quadros, { duration: DUR.medio });
    }
    function ocultar(no, quadros, depois) {
        if (no.hidden) { depois && depois(); return; }
        const anim = animar(no, quadros, { duration: DUR.rapido, easing: CURVA.entrada, fill: "forwards" });
        if (!anim) { no.hidden = true; depois && depois(); return; }
        no._saida = anim;
        anim.onfinish = () => { if (no._saida === anim) { no.hidden = true; anim.cancel(); no._saida = null; } depois && depois(); };
    }

    window.SIMPA_MOV = {
        DUR, CURVA, ESPERA_CASCATA, MAX_CASCATA,
        semMovimento, animar, entrar, sair, trocar,
        cascata, cascataNovos, interpolar, suavizar, mostrar, ocultar,
    };
})();

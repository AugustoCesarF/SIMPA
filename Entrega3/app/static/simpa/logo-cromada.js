/* SIMPA — logo cromada no fundo das telas de acesso (Login e recuperação de senha).
 *
 * Porta para WebGL 2 o efeito "Chromatic metal" do protótipo do Figma (shader 1650660502137244741),
 * com os mesmos parâmetros aplicados na logo: Rounding 7,5 · Depth 100% · RGB split 10% · Scale 50% ·
 * Stretch 200% · Angle 30° · Repeats 2 · gradiente Noite/Azul. Por cima disso entra uma iluminação
 * lenta: o reflexo desliza devagar pelas faixas do metal e o relevo ondula de leve.
 *
 * Desempenho: só desenha a parte da logo que aparece na tela, a no máximo 30 quadros por segundo e com
 * resolução limitada; o pixel fora da logo sai cedo do shader. Com "reduzir movimento" fica parado no
 * quadro do protótipo. Sem WebGL 2, fica a versão em CSS (máscara da logo com faixas em degradê).
 */
(function () {
    "use strict";

    var caixa = document.querySelector(".logo-cromada");
    if (!caixa) return;
    var tela = caixa.querySelector("canvas");
    var origem = caixa.getAttribute("data-logo");
    if (!tela || !origem) return;

    var LARGURA_FIGMA = 1440;        // largura da logo no protótipo (o Rounding é medido nessa escala)
    var ESCALA_MAX = 1.5;            // densidade máxima de pixels do canvas
    var PIXELS_MAX = 2400000;        // teto de pixels por quadro
    var QUADRO_MS = 1000 / 30;

    var parado = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");

    var gl = tela.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
    if (!gl) return; // fica o fallback em CSS

    // ---------- Shaders ----------
    var VERTICE = "#version 300 es\n" +
        "in vec2 aPos; out vec2 vTex;\n" +
        "void main(){ vTex = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }";

    // Desfoque gaussiano separável do alfa (passo horizontal lê .a, o vertical lê .r), igual ao original
    var DESFOQUE = "#version 300 es\nprecision highp float;\n" +
        "uniform sampler2D uTex; uniform vec2 uPasso; uniform float uSigma; uniform int uCanal;\n" +
        "in vec2 vTex; out vec4 cor;\n" +
        "void main(){\n" +
        "  float sig = max(uSigma, 0.001); int r = min(int(ceil(sig * 3.0)), 32);\n" +
        "  float soma = 0.0, acc = 0.0;\n" +
        "  for (int i = -32; i <= 32; i++) {\n" +
        "    if (i < -r || i > r) continue;\n" +
        "    vec2 p = vTex + float(i) * uPasso;\n" +
        "    vec2 dentro = step(vec2(0.0), p) * step(p, vec2(1.0));\n" +
        "    vec4 t = texture(uTex, clamp(p, 0.0, 1.0));\n" +
        "    float a = (uCanal == 0 ? t.a : t.r) * dentro.x * dentro.y;\n" +
        "    float x = float(i) / sig; float w = exp(-0.5 * x * x);\n" +
        "    acc += a * w; soma += w;\n" +
        "  }\n" +
        "  float v = acc / soma; cor = vec4(v);\n" +
        "}";

    var PRINCIPAL = "#version 300 es\nprecision highp float;\n" +
        "uniform sampler2D uMascara;\n" +
        "uniform vec4 uCores[8]; uniform float uPos[8]; uniform int uTotal;\n" +
        "uniform float uAltura, uCroma, uEscalaRuido, uFase, uEvolucao, uAngulo, uEsticar, uDeslocamento, uRepeticoes;\n" +
        "uniform vec2 uLogoOrigem, uLogoTam, uMascOrigem, uMascTam; uniform float uEscala, uAlturaTela;\n" +
        "out vec4 cor;\n" +
        "const float TILE = 8.0;\n" +
        "vec4 rampa(float t){\n" +
        "  if (uTotal <= 1 || t <= uPos[0]) return uCores[0];\n" +
        "  int ult = uTotal - 1;\n" +
        "  if (t >= uPos[ult]) return uCores[ult];\n" +
        "  for (int i = 0; i < 7; i++) {\n" +
        "    if (i >= ult) break;\n" +
        "    float p1 = uPos[i + 1];\n" +
        "    if (t <= p1) { float p0 = uPos[i]; return mix(uCores[i], uCores[i + 1], (t - p0) / max(p1 - p0, 1e-5)); }\n" +
        "  }\n" +
        "  return uCores[ult];\n" +
        "}\n" +
        "vec4 consulta(float h, float off){\n" +
        "  float s = h + off; float w = fract(s);\n" +
        "  float fw = max(fwidth(s), 1e-5);\n" +
        "  float d = min(w, 1.0 - w);\n" +
        "  float b = clamp(d / (fw * 1.5), 0.0, 1.0);\n" +
        "  float outro = w > 0.5 ? w - 1.0 : w + 1.0;\n" +
        "  return mix(rampa(clamp(outro, 0.0, 1.0)), rampa(w), b);\n" +
        "}\n" +
        "float hash3(vec3 p){ vec3 q = fract(p * vec3(0.1031, 0.1030, 0.0973)); q += dot(q, q.yxz + 33.33); return fract((q.x + q.y) * q.z); }\n" +
        "float ruido(vec3 p){\n" +
        "  vec3 i = floor(p); vec3 f = fract(p); vec3 s = f * f * (3.0 - 2.0 * f);\n" +
        "  float x0 = i.x - floor(i.x / TILE) * TILE; float x1 = (i.x + 1.0) - floor((i.x + 1.0) / TILE) * TILE;\n" +
        "  float z0 = i.z - floor(i.z / TILE) * TILE; float z1 = (i.z + 1.0) - floor((i.z + 1.0) / TILE) * TILE;\n" +
        "  float y0 = i.y, y1 = i.y + 1.0;\n" +
        "  return mix(mix(mix(hash3(vec3(x0,y0,z0)), hash3(vec3(x1,y0,z0)), s.x), mix(hash3(vec3(x0,y1,z0)), hash3(vec3(x1,y1,z0)), s.x), s.y),\n" +
        "             mix(mix(hash3(vec3(x0,y0,z1)), hash3(vec3(x1,y0,z1)), s.x), mix(hash3(vec3(x0,y1,z1)), hash3(vec3(x1,y1,z1)), s.x), s.y), s.z);\n" +
        "}\n" +
        "float alturaEm(vec3 np, float hi, float borda, float eps){\n" +
        "  float n = ruido(np);\n" +
        "  float dx = ruido(np + vec3(eps,0,0)) - ruido(np - vec3(eps,0,0));\n" +
        "  float dy = ruido(np + vec3(0,eps,0)) - ruido(np - vec3(0,eps,0));\n" +
        "  return mix(0.5, n * borda, hi) + (dx + dy) * 0.5 * hi * 0.3;\n" +
        "}\n" +
        "void main(){\n" +
        "  vec2 px = vec2(gl_FragCoord.x, uAlturaTela - gl_FragCoord.y) / uEscala;\n" +
        "  float borda = texture(uMascara, (px - uMascOrigem) / uMascTam).r;\n" +
        "  vec2 uv = (px - uLogoOrigem) / uLogoTam;\n" +
        "  float hi = uAltura / 100.0; float croma = uCroma / 1000.0;\n" +
        "  float esc = max(0.01, uEscalaRuido / 100.0); float est = max(0.01, uEsticar / 100.0);\n" +
        "  float ang = radians(uAngulo); float ca = cos(ang), sa = sin(ang);\n" +
        "  vec2 c = uv - 0.5; vec2 rot = vec2(c.x * ca - c.y * sa, c.x * sa + c.y * ca) + 0.5;\n" +
        "  vec3 base = vec3(rot.x / esc + uFase / 100.0 * TILE, rot.y / esc / est, 0.37 + uEvolucao / 100.0 * TILE);\n" +
        "  float eps = 0.005 / esc;\n" +
        "  float nx = ruido(base + vec3(eps,0,0)) - ruido(base - vec3(eps,0,0));\n" +
        "  float ny = ruido(base + vec3(0,eps,0)) - ruido(base - vec3(0,eps,0));\n" +
        "  float hC = mix(0.5, ruido(base) * borda, hi) + (nx + ny) * 0.5 * hi * 0.3;\n" +
        "  vec2 desl = normalize(vec2(nx, ny) + vec2(1e-6)) * croma;\n" +
        "  float hR = clamp(alturaEm(base + vec3(desl, 0.0), hi, borda, eps), 0.0, 1.0);\n" +
        "  float hG = clamp(hC, 0.0, 1.0);\n" +
        "  float hB = clamp(alturaEm(base - vec3(desl, 0.0), hi, borda, eps), 0.0, 1.0);\n" +
        "  float rep = max(1.0, floor(uRepeticoes + 0.5)); float off = uDeslocamento / 100.0;\n" +
        "  float dR = fwidth(hR) * rep, dG = fwidth(hG) * rep, dB = fwidth(hB) * rep;\n" +
        "  vec4 aR = vec4(0.0), aG = vec4(0.0), aB = vec4(0.0);\n" +
        "  for (int k = 0; k < 4; k++) {\n" +
        "    float j = (float(k) + 0.5) / 4.0 - 0.5;\n" +
        "    aR += consulta(hR * rep + j * dR, off); aG += consulta(hG * rep + j * dG, off); aB += consulta(hB * rep + j * dB, off);\n" +
        "  }\n" +
        "  float a = smoothstep(0.45, 0.55, borda);\n" +
        "  vec3 rgb = vec3(aR.r, aG.g, aB.b) * 0.25;\n" +
        "  cor = vec4(rgb * a, a);\n" +
        "}";

    function compilar(tipo, fonte) {
        var s = gl.createShader(tipo);
        gl.shaderSource(s, fonte);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
    }
    function programa(fonteFrag) {
        var p = gl.createProgram();
        gl.attachShader(p, compilar(gl.VERTEX_SHADER, VERTICE));
        gl.attachShader(p, compilar(gl.FRAGMENT_SHADER, fonteFrag));
        gl.bindAttribLocation(p, 0, "aPos");
        gl.linkProgram(p);
        if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
        var u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
        for (var i = 0; i < n; i++) {
            var nome = gl.getActiveUniform(p, i).name.replace(/\[0\]$/, "");
            u[nome] = gl.getUniformLocation(p, nome);
        }
        return { p: p, u: u };
    }

    var progDesfoque, progPrincipal;
    try {
        progDesfoque = programa(DESFOQUE);
        progPrincipal = programa(PRINCIPAL);
    } catch (e) {
        return; // fica o fallback em CSS
    }

    var quad = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

    function textura(w, h, dados) {
        var t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        if (dados) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, dados);
        else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        return t;
    }

    // Gradiente do protótipo: Noite #191C1E e Azul #2563EB em faixas
    var NOITE = [0.098, 0.110, 0.118, 1], AZUL = [0.145, 0.388, 0.922, 1];
    var PARADAS = [[0.18, NOITE], [0.43, AZUL], [0.43, NOITE], [0.55, NOITE], [0.55, AZUL], [0.70, AZUL], [0.70, NOITE]];
    var cores = new Float32Array(32), posicoes = new Float32Array(8);
    PARADAS.forEach(function (p, i) { posicoes[i] = p[0]; cores.set(p[1], i * 4); });

    var imagem = null, geo = null, mascara = null, texturas = [];

    function liberar() {
        texturas.forEach(function (t) { gl.deleteTexture(t); });
        texturas = [];
        mascara = null;
    }

    // Mede a logo (caixa inteira, que pode passar da tela) e a parte visível
    function medir() {
        var r = caixa.getBoundingClientRect();
        var vw = document.documentElement.clientWidth, vh = window.innerHeight;
        var vis = {
            x: Math.max(0, r.left), y: Math.max(0, r.top),
            r: Math.min(vw, r.right), b: Math.min(vh, r.bottom)
        };
        vis.w = Math.floor(vis.r - vis.x); vis.h = Math.floor(vis.b - vis.y);
        if (r.width < 2 || vis.w < 2 || vis.h < 2) return null;
        var escala = Math.min(window.devicePixelRatio || 1, ESCALA_MAX);
        escala = Math.min(escala, Math.sqrt(PIXELS_MAX / (vis.w * vis.h)));
        var sigma = 7.5 * r.width / LARGURA_FIGMA; // Rounding, em px de CSS
        var margem = Math.ceil(sigma * 3) + 2;
        var m = { x: vis.x - margem, y: vis.y - margem, w: vis.w + margem * 2, h: vis.h + margem * 2 };
        return { logo: r, vis: vis, escala: escala, sigma: sigma, masc: m };
    }

    function preparar() {
        liberar();
        geo = medir();
        if (!geo || !imagem) return false;
        var s = geo.escala, v = geo.vis, m = geo.masc, L = geo.logo;

        // Canvas cobre só a parte visível da logo
        tela.style.left = (v.x - L.left) + "px";
        tela.style.top = (v.y - L.top) + "px";
        tela.style.width = v.w + "px";
        tela.style.height = v.h + "px";
        tela.width = Math.max(1, Math.round(v.w * s));
        tela.height = Math.max(1, Math.round(v.h * s));

        // Máscara: a logo rasterizada na área visível + margem do desfoque
        var mw = Math.max(1, Math.round(m.w * s)), mh = Math.max(1, Math.round(m.h * s));
        var c2 = document.createElement("canvas");
        c2.width = mw; c2.height = mh;
        var ctx = c2.getContext("2d");
        ctx.drawImage(imagem, (L.left - m.x) * s, (L.top - m.y) * s, L.width * s, L.height * s);

        var tIn = textura(mw, mh, c2), tA = textura(mw, mh), tB = textura(mw, mh);
        texturas.push(tIn, tA, tB);
        var fb = gl.createFramebuffer();
        gl.useProgram(progDesfoque.p);
        gl.uniform1f(progDesfoque.u.uSigma, geo.sigma * s);
        gl.uniform1i(progDesfoque.u.uTex, 0);
        gl.activeTexture(gl.TEXTURE0);
        gl.viewport(0, 0, mw, mh);
        gl.disable(gl.BLEND);
        [[tIn, tA, [1 / mw, 0], 0], [tA, tB, [0, 1 / mh], 1]].forEach(function (passo) {
            gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
            gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, passo[1], 0);
            gl.bindTexture(gl.TEXTURE_2D, passo[0]);
            gl.uniform2f(progDesfoque.u.uPasso, passo[2][0], passo[2][1]);
            gl.uniform1i(progDesfoque.u.uCanal, passo[3]);
            gl.drawArrays(gl.TRIANGLES, 0, 6);
        });
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.deleteFramebuffer(fb);
        mascara = tB;

        var u = progPrincipal.u;
        gl.useProgram(progPrincipal.p);
        gl.uniform4fv(u.uCores, cores);
        gl.uniform1fv(u.uPos, posicoes);
        gl.uniform1i(u.uTotal, PARADAS.length);
        gl.uniform1f(u.uAltura, 100);
        gl.uniform1f(u.uCroma, 10);
        gl.uniform1f(u.uEscalaRuido, 50);
        gl.uniform1f(u.uAngulo, 30);
        gl.uniform1f(u.uEsticar, 200);
        gl.uniform1f(u.uRepeticoes, 2);
        gl.uniform1f(u.uFase, 0);
        gl.uniform2f(u.uLogoOrigem, L.left - v.x, L.top - v.y);
        gl.uniform2f(u.uLogoTam, L.width, L.height);
        gl.uniform2f(u.uMascOrigem, m.x - v.x, m.y - v.y);
        gl.uniform2f(u.uMascTam, m.w, m.h);
        gl.uniform1f(u.uEscala, s);
        gl.uniform1f(u.uAlturaTela, tela.height);
        gl.uniform1i(u.uMascara, 0);
        return true;
    }

    // Iluminação lenta: o reflexo desliza pelas faixas do metal e volta (ciclo de 20 s) enquanto o relevo
    // ondula de leve (ciclo de 46 s). Os dois ciclos são senoides, então o movimento nunca dá tranco e
    // sempre passa pelo quadro do protótipo (t = 0).
    function desenhar(segundos) {
        if (!mascara) return;
        var u = progPrincipal.u;
        gl.useProgram(progPrincipal.p);
        gl.uniform1f(u.uDeslocamento, 7 * Math.sin(segundos * Math.PI * 2 / 20));
        gl.uniform1f(u.uEvolucao, 2.5 * Math.sin(segundos * Math.PI * 2 / 46));
        gl.viewport(0, 0, tela.width, tela.height);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, mascara);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.drawArrays(gl.TRIANGLES, 0, 6);
    }

    var inicio = performance.now(), ultimo = -Infinity, pedido = 0, perdido = false;

    // Permite fotografar um instante exato (testes): window.SIMPA_LOGO_CROMADA.quadro(segundos)
    window.SIMPA_LOGO_CROMADA = { quadro: function (seg) { pararLaco(); desenhar(seg); } };

    function laco(agora) {
        pedido = requestAnimationFrame(laco);
        if (agora - ultimo < QUADRO_MS) return;
        ultimo = agora;
        desenhar((agora - inicio) / 1000);
    }
    function pararLaco() { if (pedido) cancelAnimationFrame(pedido); pedido = 0; }
    function iniciar() {
        pararLaco();
        if (perdido || !preparar()) return;
        caixa.classList.add("webgl");
        if (parado && parado.matches) desenhar(0);
        else pedido = requestAnimationFrame(laco);
    }

    var espera = 0;
    window.addEventListener("resize", function () {
        clearTimeout(espera);
        espera = setTimeout(iniciar, 150);
    });
    if (parado && parado.addEventListener) parado.addEventListener("change", iniciar);
    tela.addEventListener("webglcontextlost", function (e) {
        e.preventDefault(); perdido = true; pararLaco(); caixa.classList.remove("webgl");
    });

    // A logo vem do SVG do sistema (o mesmo desenho do protótipo); a largura/altura do arquivo são
    // trocadas pelas da viewBox para o navegador rasterizar o vetor nítido em qualquer tamanho.
    fetch(origem).then(function (r) { return r.text(); }).then(function (svg) {
        svg = svg.replace(/<svg([^>]*?)\swidth="[^"]*"/, "<svg$1").replace(/<svg([^>]*?)\sheight="[^"]*"/, "<svg$1")
                 .replace("<svg", '<svg width="1440" height="1071" preserveAspectRatio="none"');
        var img = new Image();
        img.onload = function () { imagem = img; iniciar(); };
        img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    }).catch(function () { /* fica o fallback em CSS */ });
})();

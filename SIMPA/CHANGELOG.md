# Registro de Alterações (Changelog)

## Instalação documentada

- `SIMPA/django_backend/requirements.txt` com as dependências do sistema (Django, Django REST Framework, python-dotenv e o driver do PostgreSQL `psycopg2-binary`).
- Passo a passo de instalação e execução para um novo usuário no `SIMPA/README.md` e resumo no README da raiz.

## Mapa no trilho

- O mapa do campus saiu do painel lateral do Início e virou o módulo **Mapa** do trilho (depois de Atlas), como no protótipo: ícone de localização com estado ativo em azul, painel lateral vazio e cabeçalho sem a pesquisa. O endereço passou a ser `#mapa` (o antigo `#gps` continua funcionando) e "Início" no trilho volta para a última tela aberta (Dashboard, Alunos ou Intervenções).

## Seção GPS — campus Anápolis em 3D

- **Nova tela GPS** (hoje o módulo Mapa do trilho): mapa 3D do campus com o estilo Mapbox Standard (modo noturno, prédios em 3D), alternância 3D/2D e mapa/satélite e botão para ver o campus inteiro.
- **Blocos e pontos do Guia Acadêmico** ("Localize-se"): blocos A–R e CT (pinos azuis) e os pontos de referência 1–5 — túnel da Av. Universitária, pista de atletismo, parque aquático, NAI e ginásio (pinos roxos) —, com os 47 cursos, setores e serviços do guia (piso e sala).
- **Busca e filtros:** por bloco, curso ou serviço (sem acentos), com os chips Todos, Blocos, Cursos, Alimentação e Serviços; a pesquisa do cabeçalho também busca no campus quando a tela GPS está aberta.
- **Localização em tempo real:** ponto azul com círculo de precisão e cone de direção (bússola do celular ou direção do movimento), câmera que segue a pessoa em 3D, aviso de "No campus" ou da distância até ele, e distância até cada bloco na lista.
- **Como chegar:** rota a pé (Mapbox Directions) até o bloco escolhido, com distância e tempo; recalculada enquanto a pessoa anda e encerrada ao chegar.
- **Ajustar pontos:** usuários da equipe (staff) arrastam os pinos para corrigir a posição dos blocos; também é possível editar no Django Admin ("Campus e GPS").
- **Backend:** novo app `campus` (`PontoCampus`, `LocalCampus`, migrações `0001_inicial` e `0002_dados_do_guia`), `GET /api/campus/` e `PATCH /api/campus/pontos/<id>/`; `MAPBOX_TOKEN` (lido do `.env` ou de `config/local_settings.py`, fora do Git) e `MAPBOX_GL_VERSAO` em `config/settings.py`.

## Intervenções — instruções comentadas no protótipo

- **Arrastar nos dois sentidos:** além de SEUS ALUNOS → EM INTERVENÇÃO, agora é possível arrastar de EM INTERVENÇÃO de volta para SEUS ALUNOS, onde aparece "Arraste até aqui para encerrar a intervenção do aluno". Novo `POST /api/painel/intervencoes/encerrar/` (`{"alunos": [ids]}`).
- **Nova intervenção:** o campo ALUNO lista apenas os alunos que estão em intervenção; sem alunos marcados, já vêm escolhidos os que estão como "Não registrada". No menu da linha de SEUS ALUNOS, "Nova intervenção" virou "Colocar em intervenção".
- **Prazo de acompanhamento** escolhido em um calendário no estilo do painel (mês anterior/próximo, dia de hoje destacado, datas passadas desabilitadas, Limpar/Hoje e navegação pelo teclado), no lugar do campo de data do navegador.
- **Correção:** ao arrastar, a linha deixava de ter o mesmo respiro dos dois lados (a caixa de seleção ficava colada à borda) porque era ampliada durante o arraste; agora mantém exatamente os 12px do protótipo.

## Seção Intervenções e ajustes do protótipo

- **Intervenções** (nova tela): quadros SEUS ALUNOS (coluna ANÁLISE com o alerta mais relevante, colorido pela gravidade) e EM INTERVENÇÃO (tipo, responsável e prazo), cada um com chips de status, ordenação, seleção, Filtrar e Exportar.
- **Arrastar e soltar:** a linha (ou todas as marcadas) é levada até EM INTERVENÇÃO, onde aparece a área "Arraste até aqui para colocar o aluno sob intervenção"; o aluno entra como "Não registrada". No toque/teclado, o menu da linha oferece "Nova intervenção".
- **Nova intervenção:** modal com seleção múltipla de alunos (Selecionar todos), tipo, responsável (preenchido com o usuário conectado) e prazo de acompanhamento. Menu da linha: Ver análise de risco, Editar/Registrar intervenção e Encerrar intervenção.
- **Análise de risco** redesenhada: aluno, status e motivos identificados (vermelho = crítico, roxo = atenção), com os textos do protótipo ("Média geral crítica: 4.2", "Reprovação em 01 disciplina"…).
- **Alunos:** título SEUS ALUNOS; chips, Exportar, Filtrar e Novo aluno na mesma linha; sem paginação — a lista inteira rola dentro do cartão (borda de 2px); botão de ações com estado ativo (azul) enquanto o menu está aberto; aluna de demonstração Júlia Reis.
- **Texto** do painel em SIMPA Sans Medium (peso 500), como no estilo "p" do protótipo.
- **Backend:** modelo `Intervencao` (migração `registros/0003_intervencao`, também no Django Admin), `POST /api/painel/intervencoes/`, `DELETE /api/painel/intervencoes/<aluno_id>/` e o parâmetro `?intervencao=com|sem` em `/api/painel/alunos/`; a resposta de `/api/risco/<id>/` ganhou `alertas` (texto + gravidade). Encerrar mantém o histórico (`ativa=False`). Registrar exige login quando há alunos no banco.

## Fluxos do protótipo — Dashboard e Alunos

- **Estados dos componentes** iguais ao Figma: hover dos botões, seletores e caixas de seleção; estado ativo (azul) do Filtrar e dos seletores enquanto o menu está aberto; caixa marcada com ícone de check.
- **Menus suspensos** no padrão do protótipo: filtro por curso (Todos / cursos), eixos dos gráficos (Nota, Frequência, Risco · Alunos, Alunos (%)) e dados da proporção.
- **Exportar** abre o modal do protótipo: formato CSV, PDF, PNG ou JPEG e caminho de destino (no Chrome/Edge é possível escolher a pasta; nos demais navegadores o arquivo vai para Downloads). Bibliotecas em `app/static/simpa/vendor/` (html-to-image e jsPDF, licença MIT).
- **Alunos:** botão de ações com o menu Editar aluno / Excluir aluno; modais de novo aluno, edição e exclusão no formato do protótipo.
- **API:** `DELETE /api/estudantes/<id>/` agora exclui o aluno junto com seus registros acadêmicos (antes falhava por causa do `PROTECT`).

## Animações

- Gráficos animados ao carregar, ao trocar de seção e ao mudar um eixo (só o gráfico alterado): a distribuição se revela da esquerda para a direita, a rosca é desenhada segmento a segmento, as barras do histograma crescem da base e os pontos da correlação surgem em sequência; os indicadores contam até o valor.
- Micro interações: cores e bordas com transição suave, botões que "afundam" ao clicar, setas que giram ao abrir menus, menus e modais com entrada e saída suaves, linhas da tabela e barras de risco em cascata, check animado, painel lateral recolhendo em deslize e avisos que entram e saem.
- Quem ativa "reduzir movimento" no sistema operacional vê tudo sem animação; redimensionar a janela redesenha os gráficos sem animar.

## Fonte SIMPA Sans

- A fonte do protótipo (SIMPA Sans, 7 pesos com itálicos) agora é servida pelo próprio sistema em `app/static/simpa/fonts/` (WOFF2 + `simpa-sans.css`, licença SIL OFL 1.1 em `OFL.txt`).
- Aplicada ao painel (Dashboard e Alunos), à tela de login e ao portal do aluno; o painel não depende mais do Google Fonts, e as exportações em PNG/JPEG/PDF saem com a fonte correta.

## Redesign — Telas Dashboard e Alunos (protótipo do Figma)

- **Nova interface** (`app/templates/dashboard.html` + `app/static/simpa/`): trilho Início/Social/Atlas, painel lateral recolhível, cabeçalho com pesquisa e sincronização, tokens de cor e tipografia do protótipo e ícones exportados do Figma.
- **Dashboard:** indicadores com variação em relação ao período letivo anterior; gráficos de distribuição, proporção (risco ou curso), histograma e correlação, com seletores de eixo, legenda por curso e dicas ao passar o mouse; filtro por curso e exportação em CSV.
- **Alunos:** tabela com média, frequência, barra de risco e status; chips Todos/Crítico/Atenção/Regular; busca sem acentos; ordenação por coluna; paginação; seleção e exportação em CSV; análise de risco e edição por aluno; cadastro de novo aluno via `/api/estudantes/`.
- **API:** `GET /api/painel/resumo/` e `GET /api/painel/alunos/` (`registros/painel.py`).
- **Correções:** notas/frequências nulas do dataset não quebram mais `/api/indicadores/`, `/api/relatorios/` e `/api/risco/<id>/`; um único motor de risco para banco e demonstração; `importar_dataset` encontra o zip em `_recursos/` na raiz do repositório e grava o curso real de cada aluno.
- A interface anterior foi preservada em `dashboard_legado.html` (`/dashboard-original/`).

---

# Registro de Alterações (Changelog) - Entrega 1

**Documentado por:** Augusto (Líder do Projeto)  
**Objetivo:** Preparação para o primeiro commit no GitHub (Fechamento da Sprint / Entrega 1).

##  Métricas de Desenvolvimento desta Entrega
- **Tempo Estimado de Desenvolvimento:** ~15 a 18 horas (incluindo modelagem de arquitetura, design da interface, construção do web scraper e integração do protótipo no Flask).
- **Total de Linhas de Código Escritas/Modificadas (Diretório `app/`):** **1.361 linhas**.
- **Total de Arquivos Criados/Refatorados no Código:** 4 arquivos chave (+ arquivos de documentação).

##  Comentários Técnicos e Alterações (por Augusto)

### 1. Backend Unificado (`app/main.py`)
- **Linhas:** 178 linhas | **Tamanho:** 10 KB
- **O que mudou/foi acrescentado:**
  - Migração da prova de conceito original de FastAPI/Pydantic para **Flask** nativo. Isso eliminou gargalos de compilação em C++ (devido ao Pydantic no Windows) e tornou o setup da equipe 100% "plug and play".
  - Criação de todas as rotas da API (`/api/demo/kpis`, `/api/demo/alunos`, etc.) para simular a conexão que teremos no banco MySQL futuro.
  - Integração do endpoint `/api/ava/dados` com a mecânica de cache (TTL de 15 min) para evitar bans do Moodle.
  - Algoritmo heurístico provisório inserido diretamente no backend para calcular o "Score de Risco" (que futuramente será movido para Scikit-Learn/IA).

### 2. Microserviço de Raspagem (`app/moodle_scraper.py`)
- **Linhas:** 117 linhas | **Tamanho:** 5 KB
- **O que mudou/foi acrescentado:**
  - Implementação robusta de Web Scraping utilizando `BeautifulSoup`.
  - Mecânica de extração do `logintoken` para contornar a segurança anti-CSRF do portal.
  - Navegação automatizada pelos endpoints `/my/` (Cursos) e `/grade/report/overview/index.php` (Visão Geral de Notas).

### 3. Tela de Autenticação (`app/templates/login.html`)
- **Linhas:** 414 linhas | **Tamanho:** 15 KB
- **O que mudou/foi acrescentado:**
  - Design construído do zero usando HTML e CSS nativo (sem dependência de frameworks, atendendo restrição do front-end).
  - Implementação do layout escuro com "partículas" flutuantes em CSS puro para um visual imersivo e moderno.
  - Adição do Modal de Conexão com o AVA. O formulário não dá reload na página: ele faz um *fetch* assíncrono pro Flask, exibe um *loading spinner* e trata os erros (Ex: credenciais inválidas) com exibição na tela via JavaScript.

### 4. Dashboard Principal (`app/templates/dashboard.html`)
- **Linhas:** 652 linhas | **Tamanho:** 36 KB
- **O que mudou/foi acrescentado:**
  - Construção da interface com layout em grid (Painéis, Sidebar, Topbar).
  - **Sistema de Toast Notifications:** Criado via JavaScript para dar feedback em tempo real para o usuário ("Módulo em desenvolvimento", "Aluno excluído", etc.).
  - **CRUD Frontend Simulado:** Botões de "+ Novo Aluno", "Editar" e "Excluir" operam ativamente sobre o DOM (modais funcionais preenchem os dados na tabela e ajustam a contagem de KPIs no topo da tela).
  - **Modal de Análise de Risco:** Layout robusto contendo um medidor visual de Score (círculo com cores dinâmicas verde/amarelo/vermelho), recebendo os "Motivos" e "Recomendações" dinamicamente direto da API Flask.

##  Próximos Passos (Próxima Sprint)
- Transportar a lógica do `main.py` (Flask) para a estrutura final em **Django** e **Django REST Framework** (conforme RNF02).
- Levantar o banco MySQL e substituir as rotas de `demo` pela importação real dos 15 CSVs do Guia Didático do Dataset.

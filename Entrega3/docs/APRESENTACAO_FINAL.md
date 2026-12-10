# Roteiro de Apresentação Final — SIMPA (Entrega 3 / Semana 19)

Guia estruturado para a demonstração ao vivo e defesa técnica do **SIMPA — Sistema Inteligente de Monitoramento e Predição Acadêmica** (UniEVANGÉLICA).

---

## Checklist Antes da Apresentação

1. Garantir PostgreSQL em execução com o banco `simpa` migrado e populado (`python manage.py migrate` e `python manage.py importar_dataset`).
2. Conferir o `.env` em `SIMPA/django_backend/.env` (`DB_PASSWORD`, `SECRET_KEY`, `MAPBOX_TOKEN` e opcionalmente `OPENAI_API_KEY` ou Ollama).
3. Iniciar o servidor local:
   ```powershell
   cd C:\Users\augus\OneDrive\Desktop\SIMPA-main\SIMPA\django_backend
   ..\..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
   ```
4. Abrir em janela anônima ou sessões separadas as três contas de demonstração para evidenciar o **controle de acesso por perfil (RBAC)**:
   - **Aluno** (`aluno` — Tatiane Lima Fonseca, RA `2020001`)
   - **Professor** (`professor` — Ricardo Alves)
   - **Administrador** (`augusto`)

---

## Parte 1 — Sistema Funcionando Integralmente (Demonstração ao Vivo)

### 1.1 Experiência do Aluno (`aluno`)
1. Acessar `http://127.0.0.1:8000/login/` e entrar com a conta **Aluno**.
2. Mostrar que o sistema direciona automaticamente para **Meu desempenho** (`#secao-meu-painel`), exibindo apenas média geral, frequência, classificação de risco, histórico por disciplina, recomendações pedagógicas, turmas matriculadas e avisos recebidos.
3. Evidenciar que telas administrativas e de gestão de outros estudantes (Dashboard global, Alunos, Intervenções e Avisos) **não ficam visíveis** para o perfil Aluno e retornam `403 Forbidden` se chamadas diretamente na API.
4. Abrir **Social → Fórum** (criar ou responder dúvida), **Social → Turmas** (consultar horários, salas e botão *"Ver no mapa"*) e **Perfil** no menu da foto (trocar a foto clicando nela e editar descrição, instituição, cidade, estado e telefone).

### 1.2 Experiência do Professor (`professor`)
1. Entrar com a conta **Professor**.
2. **Dashboard**: demonstrar KPIs em tempo real (Média geral, Frequência média, Desvio-padrão, Alunos sob risco crítico) e os gráficos ativos (Distribuição por status, Proporção e Histograma de médias) — destacando a interface limpa e focada após a consolidação final.
3. **Alunos**: filtrar por *Crítico*, abrir a **Análise de risco** de um estudante, mostrar os motivos, recomendações e a ação *"Pergunte ao Atlas"* ou envio direto de alerta.
4. **Intervenções**: demonstrar o fluxo em dois quadros (*Seus alunos* e *Em intervenção*), arrastando/movendo um aluno e registrando tipo, responsável e prazo.
5. **Social → Turmas** + **Mapa 3D**: criar ou visualizar uma turma com sala alocada, clicar em **"Ver no mapa"** e traçar uma rota a pé no campus Anápolis da UniEVANGÉLICA.
6. **Avisos (WhatsApp)**: enviar um aviso para o aluno em risco, explicando a auditoria (`LogNotificacaoWhatsApp`), o uso da Cloud API da Meta e o link direto oficial (`api.whatsapp.com/send`) + política de grupos por convite.
7. **Atlas IA**: fazer uma pergunta sobre alunos em risco ou comparação entre cursos e mostrar a geração de resposta com ferramentas consultando o banco real.
8. Destacar que o Professor **não vê** `Excluir aluno` nem `Administração do sistema` (`/admin/`).

### 1.3 Experiência do Administrador (`augusto`)
1. Entrar com a conta **Administrador** (`is_superuser=True`).
2. Mostrar as ações exclusivas liberadas: **Excluir aluno** (remoção transacional com auditoria de registros protegidos) e acesso ao painel administrativo (`/admin/`).
3. Consultar `/api/health/` e o arquivo de logs `SIMPA/django_backend/logs/simpa.log` para comprovar o registro em tempo real de requisições e alertas `403`.

---

## Parte 2 — Arquitetura da Solução

- **Backend**: Django 5.2 + Django REST Framework estruturado em 6 apps desacoplados (`estudantes`, `turmas`, `registros`, `comunidade`, `campus`, `atlas`) + núcleo `config`.
- **Banco de Dados**: PostgreSQL em produção/desenvolvimento (`simpa`) e SQLite em memória isolado para execução determinística dos testes automatizados.
- **Frontend**: Dark HUD Glassmorphism (`dashboard.html`, `painel.css`, `painel.js`, `extras.js`, `atlas.js`, `gps.js`, `comunidade.js`), com estado sincronizado às APIs REST.
- **Segurança em camadas**:
  - Autenticação por Sessão + Token DRF (`/api/auth/token/`).
  - Bloqueio de brute-force no `/login/` (8 tentativas / 15 min → HTTP 429).
  - Permissões RBAC (`IsEquipe`, `IsEquipeOuLeitura`, bloqueio `403` em `/api/painel/*`, exclusão restrita a superusuário).
  - Throttling (`120/min` anônimo, `600/min` autenticado), cookies `HttpOnly`/`SameSite`, `X-Frame-Options: DENY` e `RequestLogMiddleware` registrando tráfego normal (`simpa.requests`) e eventos críticos (`simpa.seguranca`).

---

## Parte 3 — Análises Realizadas pelo Sistema

1. **Estatística Descritiva Acadêmica (`/api/indicadores/` e `registros/painel.py`)**: média, mediana, desvio-padrão amostral, extremos e taxas de aprovação/recuperação/reprovação (por nota e por falta).
2. **Motor Heurístico de Risco (`calcular_risco`)**: pontuação ponderada de `0` a `100` considerando média crítica (`< 5.0` → `+40`, `< 6.5` → `+20`), frequência (`< 75%` → `+35`, `< 85%` → `+15`), reprovações (`+25` por disciplina) e recuperações (`+10` por disciplina), classificando em **Regular** (`0–25`), **Atenção** (`26–55`) e **Crítico** (`56–100`) com justificativas legíveis e recomendações acionáveis.
3. **Análise Conversacional com IA (Atlas)**: execução controlada de ferramentas analíticas no servidor (sem expor PII sensível como CPF/e-mail a provedores externos) com suporte a OpenAI, modelos locais via Ollama e modo simples sem dependência externa.

---

## Parte 4 — Desafios Enfrentados Durante o Desenvolvimento

1. **Conformidade LGPD e dados realistas**: substituição de identificadores genéricos por nomes sintéticos determinísticos (`estudantes/sinteticos.py`), RAs padronizados (`202xxxx`) e divisão equilibrada entre 3 cursos (Engenharia de Software, Inteligência Artificial e Engenharia Civil).
2. **Integração de módulos heterogêneos em uma única interface**: unificação do painel acadêmico (Figma Dark HUD), gestão de turmas/locais, fórum de dúvidas, comunidade social, mapa 3D Mapbox e agente Atlas sem regressão visual ou de acessibilidade.
3. **Políticas da API Oficial do WhatsApp (Meta)**: impossibilidade de envio programático para grupos comunitários pela Cloud API foi resolvida com histórico auditável, templates de notificação individual, botão direto oficial (`api.whatsapp.com/send`) e vínculo transparente de links de convite por turma.
4. **Separação real de privilégios sem quebrar compatibilidade**: introdução de RBAC estrito e visão dedicada ao estudante (`/api/meu-desempenho/`) preservando o funcionamento dos testes e fluxos da equipe docente.

---

## Parte 5 — Possíveis Melhorias e Evoluções Futuras

- **Predição por Machine Learning supervisionado**: evolução da heurística atual para modelos probabilísticos treinados com histórico multi-semestral (ex.: regressão logística / gradient boosting com explicabilidade SHAP).
- **Integração bidirecional contínua com o AVA (Moodle) / ERP acadêmico**: sincronização agendada de notas, entregas e frequência via jobs assíncronos (Celery/cron).
- **Observabilidade centralizada e HTTPS em produção**: exportação estruturada em JSON dos logs de auditoria, containerização Docker e configuração `HTTPS`/`HSTS` em servidor WSGI/ASGI (Gunicorn + Nginx).
- **Notificações push e templates aprovados na Meta Cloud API**: ativação completa do canal transacional institucional após homologação da conta WABA.

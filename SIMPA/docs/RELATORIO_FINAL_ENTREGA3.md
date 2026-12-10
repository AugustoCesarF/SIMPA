# Relatório Final do Projeto — SIMPA (Entrega 3 / Semana 19)

**Projeto:** SIMPA — Sistema Inteligente de Monitoramento e Predição Acadêmica  
**Instituição:** UniEVANGÉLICA (Universidade Evangélica de Goiás — Campus Anápolis)  
**Objetivo:** Consolidar uma plataforma completa, modular, segura, testada e documentada para apoio ao acompanhamento estudantil e prevenção à evasão no ensino superior.

---

## 1. Síntese da Consolidação (Entregas 1, 2 e 3)

Ao longo do semestre, o SIMPA evoluiu de um protótipo estático/Flask (`Entrega1/`) para um backend relacional robusto em Django + DRF + PostgreSQL (`Entrega2/`) e culminou na consolidação completa da **`SIMPA/` (Entrega 3)**, unificando todos os módulos em uma única interface **Dark HUD** com controle de acesso por perfil e observabilidade de requisições:

1. **Módulo Estrutural (`estudantes`, `turmas`)**: cadastro completo de estudantes (validação algorítmica de CPF e unicidade de matrícula), turmas, vínculo Many-to-Many de matrículas, alocação em salas/blocos (`LocalAula`) e links de grupo WhatsApp.
2. **Módulo Analítico e Predição (`registros`, `painel.py`)**: cálculo de indicadores descritivos (média, mediana, desvio-padrão, taxas de aprovação/recuperação/reprovação), variação comparativa entre períodos letivos, classificação heurística de risco (`0–100`) e fluxo de intervenções pedagógicas.
3. **Módulo Comunitário e Comunicação (`comunidade`)**: perfil acadêmico com foto enviada pelo usuário, instituição, cidade e UF (`IE01`), fórum de dúvidas aluno-professor (`IE02`), comunidades por curso com enquetes e postagens (`Social`) e central de avisos WhatsApp (`IE03`) com `WhatsAppService` e auditoria em `LogNotificacaoWhatsApp`.
4. **Módulo Espacial e Assistente IA (`campus`, `atlas`)**: mapa 3D interativo do campus Anápolis (Mapbox GL JS) integrado às turmas e agente conversacional **Atlas** com execução segura de consultas analíticas e fallback local.

---

## 2. Principais Decisões Técnicas e Analíticas

### 2.1 Arquitetura Unificada e Separação de Responsabilidades
- **Backend modular em Django 5.2 + Django REST Framework**: cada domínio possui seus próprios modelos, serializers, views, migrações e testes automatizados, compartilhando utilitários transversais em `config/` (`permissions.py`, `middleware.py`, `acesso.py`, `auth_views.py`).
- **Frontend sem build step complexo**: interface única em HTML/CSS/JavaScript modular (`painel.js`, `extras.js`, `atlas.js`, `gps.js`, `comunidade.js`, `movimento.js`), reduzindo atrito de implantação e mantendo carregamento rápido dos ativos do Design System.
- **Refino visual final**: na consolidação de visualização do Dashboard, o gráfico de dispersão (*Correlação*) foi removido de todas as contas a pedido do produto, mantendo **Distribuição por status**, **Proporção** e **Histograma** em grade limpa.

### 2.2 Motor Heurístico de Predição de Risco (`registros/painel.py`)
Para garantir transparência pedagógica (explicabilidade para professores e coordenação mesmo em bases iniciais de um curso), adotou-se um motor determinístico auditável em `calcular_risco(nome, ra, registros)`:
- **Média geral**: `< 5,0` (+40 pontos, alerta crítico) ou `< 6,5` (+20 pontos, atenção).
- **Frequência média**: `< 75%` (+35 pontos) ou `< 85%` (+15 pontos).
- **Reprovações acumuladas** (`nota < 4,0` ou `frequência < 75%`): `+25` pontos por disciplina.
- **Disciplinas em recuperação** (`4,0 <= nota < 6,0` com frequência regular): `+10` pontos por disciplina.
- **Classificação final** (limitada a `100`): **Regular / Baixo** (`0–25`), **Atenção / Médio** (`26–55`) e **Crítico / Alto** (`56–100`), sempre acompanhada de `motivos` e `recomendacoes` acionáveis.

### 2.3 Privacidade (LGPD) e Dados Sintéticos Determinísticos
- O módulo `estudantes/sinteticos.py` substitui nomes genéricos do dataset acadêmico por nomes completos sintéticos únicos, padroniza RAs (`202xxxx`) e distribui os 120 registros igualmente entre **Engenharia de Software**, **Inteligência Artificial** e **Engenharia Civil** (40 em cada) com semente fixa (`_SEMENTE_NOMES`, `_SEMENTE_CURSOS`).
- Ao interagir com modelos externos no módulo `atlas`, o servidor envia somente dados acadêmicos estritamente necessários à resposta, nunca expondo CPF ou credenciais sensíveis.

### 2.4 Integração WhatsApp em Conformidade com a Meta (`IE03`)
- A Cloud API oficial da Meta exige conta WABA ativa e templates aprovados para disparo automático e proíbe bots programáticos em grupos comunitários abertos.
- Para resolver isso sem perder operacionalidade, o `WhatsAppService` tenta envio oficial quando configurado via `.env`, registra cada tentativa em `LogNotificacaoWhatsApp` e disponibiliza **link direto oficial (`https://api.whatsapp.com/send`)** preenchido, além de suportar **links de convite de grupo** por turma.

---

## 3. Segurança, Controle de Acesso (RBAC) e Monitoramento

Para a Entrega 3, foi realizada uma auditoria e endurecimento de segurança em todo o sistema:

1. **Segregação real de perfis (`Administrador`, `Professor`, `Aluno`)**:
   - **Aluno**: acessa por padrão **Meu desempenho** (`/api/meu-desempenho/`), consulta **Social → Turmas** (somente leitura), participa de **Dúvidas/Social**, consulta **Mapa/Atlas** e edita seu **Perfil**. Endpoints administrativos e listas de outros alunos retornam **`403 Forbidden`**.
   - **Professor (`is_staff=True`)**: opera Dashboard, Alunos, Intervenções, Social → Turmas e Social → Avisos (WhatsApp) e comunidades, mas não possui permissão para exclusão definitiva de estudante (`403 Forbidden`) nem privilégio de superusuário.
   - **Administrador (`is_superuser=True`)**: acesso completo, incluindo exclusão transacional de estudantes (`DELETE /api/estudantes/{id}/`) e painel `/admin/`.
2. **Proteção contra acesso não autenticado a dados reais**: endpoints analíticos (`/api/indicadores/`, `/api/relatorios/`, `/api/risco/{id}/`), de painel com banco ativo (`/api/painel/resumo/`, `/api/painel/alunos/`) e rotas legadas `/api/demo/*` quando há registros no banco exigem autenticação válida (`401 Unauthorized` para anônimos) e perfil de equipe (`403 Forbidden` para alunos).
3. **Autenticação, Throttling e Defesa de Login**:
   - Token DRF (`/api/auth/token/`, `/api/auth/logout/`, `/api/auth/me/`) + Sessão HTTP `HttpOnly`/`SameSite=Lax`.
   - Bloqueio temporário contra força bruta em `/login/` (`8` tentativas / `15` minutos → `429`).
   - Rate limiting global DRF (`120/minute` anônimo, `600/minute` autenticado) e proteção `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.
4. **Logs e Health Check**:
   - `RequestLogMiddleware` grava método, rota, status, duração (`ms`), usuário, papel e IP nos loggers `simpa.requests` e `simpa.seguranca`, persistidos em `SIMPA/django_backend/logs/simpa.log` com rotação automática (`2 MB`).
   - Endpoint `GET /api/health/` expõe o estado da aplicação e conectividade com o banco de dados.

---

## 4. Qualidade de Código e Cobertura de Testes Automatizados

A organização do código segue separação clara entre modelos, serializers, serviços (`comunidade/services.py`, `registros/painel.py`, `estudantes/sinteticos.py`), permissões (`config/permissions.py`) e middleware (`config/middleware.py`).

A suíte automatizada cobre regras de negócio, validações de integridade, RBAC, autenticação, monitoramento de logs e fluxos de interface nos seguintes módulos (`SIMPA/django_backend/`):

| Arquivo de Teste | Escopo Principal | Casos de Teste |
|---|---|---:|
| `atlas/tests.py` | Ferramentas analíticas, streaming, edição/parada e permissões do agente | 68 |
| `registros/tests.py` | Notas/frequência, indicadores, relatórios, risco, intervenções, paginação e auth | 22 |
| `comunidade/test_social.py` | Comunidades por curso, publicações, enquetes, curtidas, comentários, edição e gerenciamento de membros | 18 |
| `config/test_acesso.py` | Login por e-mail/usuário, força bruta (429), open redirect, CSRF logout e reset de senha | 10 |
| `estudantes/tests.py` | CRUD de estudantes, algoritmo de CPF, matrícula única e dados sintéticos | 9 |
| `comunidade/tests.py` | Perfil, foto de perfil e menu do perfil, fórum de dúvidas, avisos WhatsApp, RBAC, `/api/health/`, logs, HUD por papel e login com a logo cromada | 17 |
| `turmas/tests.py` | CRUD de turmas, matrícula/desmatrícula e locais de aula (`IE04`) | 4 |
| `campus/tests.py` | Blocos, serviços e permissões de ajuste de coordenadas | 3 |
| **Total Consolidado** | **Suíte completa `python manage.py test`** | **151** |

---

## 5. Conclusão

Na Entrega 3, o SIMPA atinge plena maturidade funcional e técnica para demonstração acadêmica e evolução institucional: todos os módulos previstos ao longo do semestre estão integrados em uma experiência coesa, protegidos por autenticação, controle de acesso por papel, validação de entrada, registros de auditoria/requisições e validados por 151 testes automatizados.

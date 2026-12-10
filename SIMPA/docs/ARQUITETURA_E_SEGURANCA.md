# Arquitetura Técnica e Segurança — SIMPA (Entrega 3)

Este documento consolida a arquitetura completa da solução, a integração entre módulos e os mecanismos de autenticação, controle de acesso (RBAC) e monitoramento implementados para a **Entrega 3 — Consolidação, Segurança e Apresentação Final** do **SIMPA (Sistema Inteligente de Monitoramento e Predição Acadêmica)**.

---

## 1. Visão Geral da Arquitetura

O SIMPA adota uma arquitetura híbrida **Django 5.2 MVT + API REST (Django REST Framework)** integrada a uma interface única **Dark HUD** em HTML/CSS/JavaScript puro (`SIMPA/app/`), alimentada dinamicamente por banco relacional **PostgreSQL** e serviços externos opcionais (Mapbox GL JS e OpenAI/Ollama para o agente Atlas).

```mermaid
flowchart LR
    subgraph Cliente["Navegador Web (Dark HUD)"]
        UI["dashboard.html + painel.js + extras.js\n(Dashboard, Meu Desempenho, Alunos,\nIntervenções, Turmas/Locais, Avisos, Perfil)"]
        SocialUI["comunidade.js\n(Social e Fórum de Dúvidas)"]
        AtlasUI["atlas.js\n(Agente IA / Streaming)"]
        MapaUI["gps.js\n(Mapa 3D Mapbox + Rotas)"]
    end

    subgraph Backend["SIMPA Backend — Django 5.2 + DRF"]
        MW["RequestLogMiddleware\n(Logs de requisição/segurança + Headers HTTP)"]
        RBAC["Permissões RBAC (config/permissions.py)\nIsEquipe / IsEquipeOuLeitura / IsAuthorOrReadOnly"]
        Auth["Autenticação (Token DRF + Session + Brute-Force Guard)"]

        subgraph Apps["Aplicações Modulares"]
            Estudantes["estudantes\n(Estudante, sintéticos LGPD, CPF)"]
            Turmas["turmas\n(Turma, LocalAula, matrícula)"]
            Registros["registros\n(RegistroAcademico, Intervencao, painel.py)"]
            Comunidade["comunidade\n(PerfilUsuario, Dúvidas, Social, WhatsAppService)"]
            Campus["campus\n(Blocos e Serviços UniEVANGÉLICA)"]
            Atlas["atlas\n(Agente IA + Ferramentas analíticas)"]
        end
    end

    subgraph Dados["Persistência e Serviços"]
        PG[("PostgreSQL (simpa)\n/ SQLite em testes")]
        Logs[("RotatingFileHandler\nlogs/simpa.log")]
        Ext["Mapbox GL JS | OpenAI / Ollama | WhatsApp Cloud API / wa.me"]
    end

    UI & SocialUI & AtlasUI & MapaUI --> MW
    MW --> Auth --> RBAC --> Apps
    MW --> Logs
    Apps --> PG
    Apps -.-> Ext
```

---

## 2. Estrutura de Diretórios e Módulos Principais

| Caminho | Responsabilidade |
|---|---|
| `SIMPA/app/templates/` | Templates principais (`dashboard.html`, `acesso/entrar.html`, recuperação de senha) |
| `SIMPA/app/static/simpa/` | Estilos Dark HUD (`painel.css`), scripts (`painel.js`, `extras.js`, `atlas.js`, `gps.js`, `comunidade.js`, `movimento.js`) e ícones/fontes |
| `SIMPA/django_backend/config/` | `settings.py`, `urls.py`, `acesso.py`, `auth_views.py`, `permissions.py` (RBAC), `middleware.py` (logs e cabeçalhos) |
| `SIMPA/django_backend/estudantes/` | Cadastro de alunos, validação algorítmica de CPF, dados sintéticos determinísticos (`sinteticos.py`) e API `/api/estudantes/` |
| `SIMPA/django_backend/turmas/` | Cadastro de turmas, locais de aula (`LocalAula`), matrícula/desmatrícula e links de grupo WhatsApp |
| `SIMPA/django_backend/registros/` | Notas, frequência, motor de indicadores e risco (`painel.py`), `Intervencao`, `/api/meu-desempenho/` e `/api/health/` |
| `SIMPA/django_backend/comunidade/` | `PerfilUsuario`, fórum `TopicoDuvida`/`RespostaDuvida`, comunidades sociais, `WhatsAppService` e `LogNotificacaoWhatsApp` |
| `SIMPA/django_backend/campus/` | Pontos georreferenciados dos blocos e serviços do campus Anápolis (UniEVANGÉLICA) |
| `SIMPA/django_backend/atlas/` | Assistente conversacional de dados acadêmicos, geração de gráficos na conversa e suporte a OpenAI/Ollama com fallback local |

---

## 3. Segurança da Aplicação

### 3.1 Autenticação Dual (Sessão Web + Token API) e Proteção de Login
- **Login Web (`/login/` — `config/acesso.py`):**
  - Autenticação por **e-mail ou username** e senha (`@sensitive_post_parameters("senha")`, `@csrf_protect`, `@never_cache`).
  - **Bloqueio contra força bruta:** após `8` tentativas falhas por endereço IP (`REMOTE_ADDR`, sem confiar em `X-Forwarded-For`), novas tentativas recebem status `429 Too Many Requests` por `15 minutos` via cache do Django.
  - **Proteção contra Open Redirect:** valida o parâmetro `next` via `url_has_allowed_host_and_scheme`.
  - **Logout seguro (`POST /sair/`):** exige método `POST` com token CSRF (`@require_POST`).
- **Autenticação de API (`config/auth_views.py`):**
  - `POST /api/auth/token/` (e `/api/auth/login/`): emite Token DRF único para uso no cabeçalho `Authorization: Token <chave>`.
  - `POST /api/auth/logout/`: revoga o token ativo no banco.
  - `GET /api/auth/me/`: retorna identidade do usuário autenticado e seu papel (`Administrador`, `Professor` ou `Aluno`).
  - Suporte conjunto a `TokenAuthentication` e `SessionAuthentication` em `REST_FRAMEWORK`.

### 3.2 Controle de Acesso Baseado em Papéis (RBAC)
Implementado no backend em `SIMPA/django_backend/config/permissions.py` (`IsEquipe`, `IsEquipeOuLeitura`, `usuario_eh_equipe`), nas views de painel (`registros/views.py`) e refletido na interface (`SIMPA/django_backend/registros/urls.py`, `dashboard.html`, `painel.js`, `extras.js`):

| Recurso / Operação | Aluno (`is_staff=False`) | Professor (`is_staff=True`) | Administrador (`is_superuser=True`) |
|---|---|---|---|
| **Meu Desempenho** (`/api/meu-desempenho/`) | ✅ Próprios dados | ✅ (se vinculado) | ✅ Visão administrativa |
| **Dashboard Geral, Alunos em Risco e Intervenções** (`/api/painel/*`, `/api/estudantes/*` escrita) | ❌ `403 Forbidden` (oculto na UI) | ✅ Leitura, edição e intervenções | ✅ Acesso completo |
| **Exclusão definitiva de aluno** (`DELETE /api/estudantes/{id}/`) | ❌ `403 Forbidden` | ❌ `403 Forbidden` | ✅ Permitido |
| **Turmas e Locais de Aula** (`/api/turmas/`, `/api/turmas/locais/`) | ✅ Apenas leitura (`GET`) | ✅ CRUD e matrícula | ✅ CRUD e matrícula |
| **Avisos WhatsApp** (`/api/comunidade/whatsapp/`) | ❌ `403 Forbidden` | ✅ Envio e auditoria | ✅ Envio e auditoria |
| **Fórum de Dúvidas e Social** (`/api/comunidade/duvidas/`, `/api/social/`) | ✅ Criar/responder próprias dúvidas | ✅ Criar, moderar e criar comunidades | ✅ Acesso completo |
| **Meu Perfil e Avatar** (`/api/perfil/`) | ✅ Próprio perfil | ✅ Próprio perfil | ✅ Próprio perfil |
| **Administração Django** (`/admin/`) | ❌ Bloqueado | ❌ Sem privilégio de superusuário restrito | ✅ Acesso completo |

### 3.3 Proteção de Dados, Throttling e Cabeçalhos HTTP
- **Privacidade e Segredos:** credenciais (`DB_PASSWORD`, `SECRET_KEY`, `MAPBOX_TOKEN`, `OPENAI_API_KEY`, tokens WhatsApp) residem exclusivamente em `.env` (ignorado pelo `.gitignore`), nunca no código-fonte ou no navegador.
- **Rate Limiting (DRF Throttling):** configurado em `settings.py` com `AnonRateThrottle` (`120/minute`) e `UserRateThrottle` (`600/minute`).
- **Cookies e Cabeçalhos HTTP:**
  - `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `CSRF_COOKIE_SAMESITE = "Lax"`
  - `X_FRAME_OPTIONS = "DENY"` (proteção contra clickjacking)
  - `SECURE_CONTENT_TYPE_NOSNIFF = True` e cabeçalhos `X-Content-Type-Options: nosniff` e `Referrer-Policy: same-origin` adicionados pelo middleware.
- **Validação de Entrada:** sanitização e validação algorítmica dos dois dígitos verificadores de CPF (`EstudanteSerializer`), limites numéricos de nota (`0.0–10.0`) e frequência (`0–100%`), além de limite de upload (`DATA_UPLOAD_MAX_MEMORY_SIZE = 6 MB`).

---

## 4. Monitoramento, Auditoria e Logs

### 4.1 Middleware de Requisições (`config/middleware.py`)
O `RequestLogMiddleware` intercepta todas as requisições HTTP (exceto arquivos estáticos em `/static/`) e registra:
- Método HTTP e caminho da rota
- Código de status da resposta (`200`, `201`, `400`, `401`, `403`, `429`, `500`, etc.)
- Latência da requisição em milissegundos (`duracao_ms`)
- Identidade autenticada (`username` ou `anonimo`) e papel (`admin`, `professor`, `aluno`, `publico`)
- Endereço IP de origem (`REMOTE_ADDR`)

Eventos normais vão para o logger **`simpa.requests`** (`INFO`). Respostas de acesso negado/erro (`401`, `403`, `429`, `5xx`) vão para **`simpa.seguranca`** (`WARNING`).

### 4.2 Persistência Rotativa e Endpoint de Saúde
- **Logs em arquivo:** configurados em `settings.py` com `RotatingFileHandler` gravando em `SIMPA/django_backend/logs/simpa.log` (rotação automática a cada `2 MB`, mantendo até `3` arquivos de backup; pasta ignorada no Git).
- **Auditoria de Comunicação e IA:** notificações WhatsApp são registradas na tabela `LogNotificacaoWhatsApp` (`comunidade_lognotificacaowhatsapp`) e interações com o agente ficam registradas no módulo `atlas`.
- **Health Check (`GET /api/health/`):** verifica conectividade ativa com o banco de dados (`SELECT 1`), informa `status` (`ok` ou `degraded`), estado de autenticação e papel do usuário conectado.

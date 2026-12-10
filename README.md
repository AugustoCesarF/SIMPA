# SIMPA — Sistema Inteligente de Monitoramento e Predição Acadêmica

![Status](https://img.shields.io/badge/Status-Entrega%203%20(Final%20Consolidada)-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue)
![Django](https://img.shields.io/badge/Backend-Django%205.2%20%2B%20DRF-green)
![Frontend](https://img.shields.io/badge/Frontend-Dark%20HUD%20Glassmorphism-orange)
![Banco](https://img.shields.io/badge/Banco-PostgreSQL-blue)
![Licença](https://img.shields.io/badge/Licen%C3%A7a-Acad%C3%AAmica-lightgrey)

> **Projeto Integrador — UniEVANGÉLICA (Universidade Evangélica de Goiás)**  
> Combate à evasão no ensino superior por meio de métricas, indicadores descritivos, predição heurística de risco, controle de acesso RBAC, monitoramento de requisições e integração universitária.

---

## 📁 Organização do Repositório

| Pasta | Descrição | Status |
|---|---|:---:|
| [**SIMPA/**](./SIMPA/) | 🚀 **Versão Final Consolidada (Entrega 3)** — Dark HUD unificada, RBAC, Logs, Atlas IA, Mapa 3D, WhatsApp/Avisos, Turmas/Locais e Dúvidas | 🟢 **Finalizada** |
| [↳ Arquitetura e Segurança](./SIMPA/docs/ARQUITETURA_E_SEGURANCA.md) | 🛡️ **Documentação Técnica** — Arquitetura modular, matriz RBAC, Token Auth, Throttling e Logs | 🟢 Pronto |
| [↳ Relatório Final](./SIMPA/docs/RELATORIO_FINAL_ENTREGA3.md) | 📘 **Relatório Final do Projeto** — Decisões técnicas, analíticas, refatoração e resultados de testes | 🟢 Pronto |
| [↳ Apresentação Final](./SIMPA/docs/APRESENTACAO_FINAL.md) | 🎤 **Roteiro de Apresentação Final** — Demo nos 3 perfis, arquitetura, análises, desafios e evoluções | 🟢 Pronto |
| [**Entrega2/**](./Entrega2/) | 📦 **Snapshot Histórico da Entrega 2** — Backend Django 5.2, Motor de Risco e Slide Deck anterior | ✅ Concluída |
| [**Entrega1/**](./Entrega1/) | 📦 Snapshot congelado da Entrega 1 (Flask + Protótipo) | ✅ Concluída |
| [**Entrega3/**](./Entrega3/) | 🚀 **Entrega 3 (Espelho Completo de `SIMPA/`)** — Mesmo código final, RBAC, Logs, docs e apresentações | 🟢 **Finalizada** |
| [**_recursos/**](./_recursos/) | 📚 Dataset real, guia didático e materiais de apoio | 📁 Recursos |

---

## 🚀 Como Executar o SIMPA (Versão Final — `SIMPA/`)

A versão final unificada — Dark HUD com **Meu desempenho**, **Dashboard**, **Alunos**, **Intervenções**, **Turmas e locais**, **Avisos (WhatsApp)**, **Social / Dúvidas**, **Atlas IA** e **Mapa 3D** — fica em [`SIMPA/`](./SIMPA/). Resumo para execução local (Windows, Python 3.12+ e PostgreSQL com banco `simpa`):

```powershell
# Na pasta SIMPA-main
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r SIMPA\django_backend\requirements.txt
cd SIMPA\django_backend
copy .env.example .env          # preencha DB_PASSWORD, SECRET_KEY e MAPBOX_TOKEN
python manage.py migrate
python manage.py importar_dataset   # opcional: dataset sintético completo
python manage.py createsuperuser
python manage.py test               # executa toda a suíte automatizada
python manage.py runserver          # http://127.0.0.1:8000/
```

O passo a passo completo está em [**SIMPA/README.md**](./SIMPA/README.md#-como-executar).

### 🌐 Rotas Principais da Versão Consolidada (`SIMPA/`)
- 🔐 **Login / Recuperação de Senha:** [http://127.0.0.1:8000/login/](http://127.0.0.1:8000/login/)
- 🎛️ **Aplicação Unificada (visão dinâmica por papel):** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- 🩺 **Monitoramento / Health Check:** [http://127.0.0.1:8000/api/health/](http://127.0.0.1:8000/api/health/)
- 🔑 **Autenticação API (Token DRF):** `POST /api/auth/token/` | `GET /api/auth/me/` | `POST /api/auth/logout/`
- ⚙️ **Painel Administrativo (Administrador):** [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

---

## 🎤 Apresentação Final e Materiais de Apoio
- **Roteiro Oficial da Apresentação Final (Entrega 3):** [`SIMPA/docs/APRESENTACAO_FINAL.md`](./SIMPA/docs/APRESENTACAO_FINAL.md)
- **Documentação Técnica (Arquitetura e Segurança):** [`SIMPA/docs/ARQUITETURA_E_SEGURANCA.md`](./SIMPA/docs/ARQUITETURA_E_SEGURANCA.md)
- **Relatório Final do Projeto:** [`SIMPA/docs/RELATORIO_FINAL_ENTREGA3.md`](./SIMPA/docs/RELATORIO_FINAL_ENTREGA3.md)
- **Material visual histórico (Entrega 2):** [`Entrega2/apresentacao/index.html`](./Entrega2/apresentacao/index.html) (`→`/`Espaço` avançam slides, `N` exibe notas, `F11` tela cheia).

---

## 👥 Equipe do Projeto

| Membro | Papel | Responsabilidade Principal |
|---|---|---|
| **Augusto César F.** | Líder do Projeto / Backend | Arquitetura MVT, Motor de Risco, Segurança e Coordenação |
| **Marcel** | Engenheiro de Dados / Backend | Modelagem PostgreSQL, Migrações e REST APIs |
| **Nicolas** | Designer UI/UX / Frontend | Interface Dark HUD, Glassmorphism e Gráficos |
| **Eduardo** | Engenheiro de QA & Testes | Validações de Entrada, Algoritmo de CPF, RBAC e Testes |
| **Gabriel** | Analista de Requisitos & Negócio | Regras Pedagógicas, Documentação Técnica e UML |

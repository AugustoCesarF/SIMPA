# SIMPA - Sistema Inteligente de Monitoramento e Predição Acadêmica

![Status](https://img.shields.io/badge/Status-Entrega%202%20(Em%20Produção)-blue)
![Python](https://img.shields.io/badge/Python-3.14-blue)
![Backend](https://img.shields.io/badge/Backend-Django%205.2-green)
![Frontend](https://img.shields.io/badge/Frontend-HTML%2FCSS%2FJS-orange)

Projeto Integrador focado no combate à evasão no ensino superior através de métricas, indicadores e Inteligência Artificial.

## 🚀 Como executar

### Instalação (primeira vez, Windows)

**Pré-requisitos:** [Python 3.12+](https://www.python.org/downloads/) (marque *Add Python to PATH* no instalador) e [PostgreSQL](https://www.postgresql.org/download/windows/) com o pgAdmin — guarde a senha do usuário `postgres`.

1. **Baixe o projeto:** no GitHub, *Code → Download ZIP*, e extraia (pasta `SIMPA-main`).
2. **Crie o banco:** no pgAdmin, *Databases → Create → Database* com o nome `simpa`.
3. **Prepare o ambiente** (PowerShell aberto dentro de `SIMPA-main`):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r SIMPA\django_backend\requirements.txt
   cd SIMPA\django_backend
   copy .env.example .env
   ```
   Se o PowerShell bloquear o `Activate.ps1`, rode antes `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
4. **Preencha o `.env`** (em `SIMPA\django_backend`):
   * `DB_PASSWORD` — a senha do `postgres` da sua máquina;
   * `SECRET_KEY` — um texto longo e aleatório;
   * `MAPBOX_TOKEN` — o token público `pk....` do Mapbox (compartilhado pelo grupo fora do GitHub). Sem ele o sistema funciona, mas o Mapa mostra um aviso.
5. **Monte o banco e crie um administrador:**
   ```powershell
   python manage.py migrate            # tabelas + blocos e serviços do campus (Mapa)
   python manage.py importar_dataset   # opcional: alunos reais de _recursos (sem isso, dados de demonstração)
   python manage.py createsuperuser    # para cadastrar alunos, registrar intervenções e ajustar o Mapa
   ```
6. **Inicie o servidor:**
   ```powershell
   python manage.py runserver
   ```
   Abra [http://127.0.0.1:8000/](http://127.0.0.1:8000/) (admin em [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/) e API em [http://127.0.0.1:8000/api/](http://127.0.0.1:8000/api/)).

### Próximas execuções
```powershell
.\.venv\Scripts\Activate.ps1
cd SIMPA\django_backend
python manage.py runserver
```
Depois de baixar uma versão nova do código, rode também `pip install -r requirements.txt` e `python manage.py migrate`.

### Interface (protótipo do Figma — Dashboard, Alunos, Intervenções e Mapa)
Com o servidor rodando, acesse [http://127.0.0.1:8000/](http://127.0.0.1:8000/):
* `#dashboard` — indicadores (média geral, frequência média, desvio-padrão, alunos sob risco crítico) e os gráficos de distribuição, proporção, histograma e correlação.
* `#alunos` — seus alunos com filtros por status (Crítico, Atenção, Regular), busca, ordenação, lista com rolagem, exportação, cadastro e edição de alunos.
* `#intervencoes` — quadros **Seus alunos** (com o principal alerta de cada um) e **Em intervenção**. Arraste uma linha (ou as linhas marcadas) de um quadro para o outro para colocar o aluno sob intervenção ou encerrá-la; em **Nova intervenção**, registre o tipo, o responsável e o prazo dos alunos que estão em intervenção.
* `#mapa` (item **Mapa** no trilho, ao lado de Início, Social e Atlas) — mapa 3D do campus Anápolis da UniEVANGÉLICA (Mapbox GL JS) com os blocos e pontos do Guia Acadêmico, busca por bloco, curso ou serviço, localização em tempo real ("Minha localização") e rota a pé até o bloco escolhido. Usuários da equipe (staff) podem corrigir a posição dos blocos em "Ajustar pontos".
* A versão anterior do painel continua em `/dashboard-original/`.

Sem estudantes no banco, a interface usa dados de demonstração (o dataset real é carregado com `python manage.py importar_dataset`).
**Mapa:** coloque o token público do Mapbox em `MAPBOX_TOKEN=pk...` no `.env` (veja `.env.example`); ele não fica no repositório. Para publicar o site, use um token restrito à URL dele. A localização em tempo real só funciona em `localhost`/`127.0.0.1` ou em HTTPS — para testar no celular, publique o SIMPA com HTTPS.
Cadastrar ou editar alunos e registrar intervenções pela interface exige estar logado (por exemplo, pelo `/admin/`); com os dados de demonstração, as intervenções ficam guardadas na sessão do navegador.
Arquivos da interface: `app/templates/dashboard.html`, `app/static/simpa/` (CSS, JS e ícones exportados do Figma) e `django_backend/registros/painel.py` (cálculos).

### Execução dos Testes Automatizados
```bash
cd SIMPA/django_backend
python manage.py test
```

### Documentação e Diagramas UML
* Modelagem de Casos de Uso e Classes: [`SIMPA/docs/Modelagem_UML.md`](./docs/Modelagem_UML.md)

### Protótipo Rápido (Flask)
```bash
cd SIMPA/app
python main.py
```

## 👥 Equipe
* **Augusto** - Líder do Projeto / Backend
* **Marcel** - Desenvolvimento
* **Davi** - Desenvolvimento
* **Nicolas** - Frontend
* **Eduardo** - Desenvolvimento
* **Gabriel** - Desenvolvimento

---
> Este diretório contém **sempre o código mais atualizado** do projeto.
> Snapshots de cada entrega estão em ../Entrega1/, ../Entrega2/, etc.

# SIMPA - Sistema Inteligente de Monitoramento e Predição Acadêmica

![Status](https://img.shields.io/badge/Status-Entrega%202%20(Em%20Produção)-blue)
![Python](https://img.shields.io/badge/Python-3.14-blue)
![Backend](https://img.shields.io/badge/Backend-Django%205.2-green)
![Frontend](https://img.shields.io/badge/Frontend-HTML%2FCSS%2FJS-orange)

Projeto Integrador focado no combate à evasão no ensino superior através de métricas, indicadores e Inteligência Artificial.

## 🚀 Como executar

### Backend Django (API REST + Produção)
```bash
cd SIMPA/django_backend
python manage.py migrate
python manage.py runserver
```
Acesse a API em: [http://127.0.0.1:8000/api/](http://127.0.0.1:8000/api/)

### Interface (protótipo do Figma — Dashboard, Alunos, Intervenções e Mapa)
Com o servidor rodando, acesse [http://127.0.0.1:8000/](http://127.0.0.1:8000/):
* `#dashboard` — indicadores (média geral, frequência média, desvio-padrão, alunos sob risco crítico) e os gráficos de distribuição, proporção, histograma e correlação.
* `#alunos` — seus alunos com filtros por status (Crítico, Atenção, Regular), busca, ordenação, lista com rolagem, exportação, cadastro e edição de alunos.
* `#intervencoes` — quadros **Seus alunos** (com o principal alerta de cada um) e **Em intervenção**. Arraste uma linha (ou as linhas marcadas) até o quadro de baixo para colocar o aluno sob intervenção, ou use **Nova intervenção** para escolher os alunos, o tipo, o responsável e o prazo.
* `#mapa` (item **Mapa** no trilho, ao lado de Início, Social e Atlas) — mapa 3D do campus Anápolis da UniEVANGÉLICA (Mapbox GL JS) com os blocos e pontos do Guia Acadêmico, busca por bloco, curso ou serviço, localização em tempo real ("Minha localização") e rota a pé até o bloco escolhido. Usuários da equipe (staff) podem corrigir a posição dos blocos em "Ajustar pontos".
* A versão anterior do painel continua em `/dashboard-original/`.

Sem estudantes no banco, a interface usa dados de demonstração. Para carregar o dataset real:
```bash
cd SIMPA/django_backend
python manage.py importar_dataset
```
**Mapa:** coloque o token público do Mapbox em `MAPBOX_TOKEN=pk...` no `.env` (veja `.env.example`); ele não fica no repositório. Para publicar o site, use um token restrito à URL dele. A localização em tempo real só funciona em `localhost`/`127.0.0.1` ou em HTTPS — para testar no celular, publique o SIMPA com HTTPS.
Depois de atualizar o código, rode `python manage.py migrate` (cria a tabela de intervenções).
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

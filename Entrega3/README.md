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
   * `OPENAI_API_KEY` — a chave secreta da API da OpenAI, usada pelo **Atlas** (opcional). Sem ela, o Atlas funciona no modo simples. Para usar um modelo local e gratuito, instale o [Ollama](https://ollama.com/download), baixe um modelo (`ollama pull qwen3:8b`) e preencha `OPENAI_BASE_URL=http://localhost:11434/v1` e `OPENAI_MODEL=qwen3:8b` (a chave pode ficar vazia). Enquanto o modelo raciocina, o Atlas resume em uma frase o que ele está fazendo ("Analisando notas e frequência…"); `ATLAS_RACIOCINIO=0` desliga o raciocínio. Aumente a janela de contexto do Ollama para 16.384 tokens ou mais (Settings → Context length no app, ou a variável `OLLAMA_CONTEXT_LENGTH`): com o padrão de 4.096, o modelo perde as instruções do Atlas. `OPENAI_MODEL` escolhe o modelo (padrão `gpt-6-luna`) e `ATLAS_LIMITE_DIARIO`, quantas perguntas cada pessoa pode fazer por dia.
5. **Monte o banco e crie um administrador:**
   ```powershell
   python manage.py migrate            # tabelas + blocos e serviços do campus (Mapa)
   python manage.py importar_dataset   # opcional: alunos reais de _recursos (sem isso, dados de demonstração)
   python manage.py atualizar_dados_sinteticos   # opcional: banco importado antes desta versão ganha nomes completos, RA 202 e os três cursos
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

No Windows, o atalho é dar dois cliques em **`SIMPA\INICIAR.bat`**: ele usa a `.venv`, aplica as migrações e abre o painel. (O `INICIAR_SIMPA.bat` da raiz abre a versão antiga da `Entrega2`.)

### Interface (protótipo do Figma — Dashboard, Alunos, Intervenções e Mapa)
Com o servidor rodando, acesse [http://127.0.0.1:8000/](http://127.0.0.1:8000/):
* `#dashboard` — indicadores (média geral, frequência média, desvio-padrão, alunos sob risco crítico) e os gráficos de distribuição, proporção, histograma e correlação.
* `#alunos` — seus alunos com filtros por status (Crítico, Atenção, Regular), busca, ordenação, lista com rolagem, exportação, cadastro e edição de alunos.
* `#intervencoes` — quadros **Seus alunos** (com o principal alerta de cada um) e **Em intervenção**. Arraste uma linha (ou as linhas marcadas) de um quadro para o outro para colocar o aluno sob intervenção ou encerrá-la; em **Nova intervenção**, registre o tipo, o responsável e o prazo dos alunos que estão em intervenção.
* `#social` (item **Social** no trilho) — comunidades por curso: publicações com texto, link e enquete, curtidas, comentários e lista de membros. Publicar, curtir, votar e comentar exigem login; criar comunidades é para a equipe (staff).
* `#atlas` (item **Atlas** no trilho) — o agente do SIMPA: conversa em linguagem natural sobre alunos ("Como posso intervir no aluno …?"), indicadores de um curso, alunos em risco e locais do campus (a resposta traz um cartão com o mapa 3D e "Como chegar"). O Atlas também propõe intervenções, que só são registradas quando você clica em **Confirmar**, e mostra os gráficos do Dashboard na própria conversa (distribuição, média × frequência, proporção e comparação entre cursos). O Atlas não mexe nas telas por você: ele responde na conversa. Enquanto ele escreve, o botão de enviar vira **Parar** (ou aperte Esc) e a resposta fica salva até onde chegou. Passe o mouse sobre uma pergunta já enviada para copiá-la ou **editá-la**: o Atlas responde de novo à nova versão, e o que vinha depois dela na conversa é substituído. As conversas ficam em "SUAS CONVERSAS"; cada resposta pode ser copiada ou refeita.
* **Pergunte ao Atlas na análise de risco** — na janela "Análise de risco" de um aluno, selecione o texto de um motivo (ou clique nele) e escolha **Pergunte ao Atlas**: a recomendação aparece ali mesmo, abaixo dos motivos. **Continuar no Atlas** abre a conversa completa. A pesquisa do cabeçalho também aceita perguntas: termine com "?" e aperte Enter.
* `/login/` — tela de login do protótipo: entra com e-mail (ou nome de usuário) e senha, para a equipe e para os alunos. "Lembre-se de mim" mantém a sessão depois de fechar o navegador; "Esqueceu a sua senha?" envia um link por e-mail para criar uma nova senha (sem servidor de e-mail configurado, o link aparece no terminal do `runserver`). Não há login com Google. Depois de 8 tentativas erradas seguidas, o login fica bloqueado por 15 minutos. "Sair" fica no menu do perfil.
* `#mapa` (item **Mapa** no trilho, ao lado de Início, Social e Atlas) — mapa 3D do campus Anápolis da UniEVANGÉLICA (Mapbox GL JS) em tela cheia, com os blocos e pontos do Guia Acadêmico. O painel flutuante tem busca por bloco, curso ou serviço e os filtros Todos, Cursos, Blocos e Serviços; o detalhe do bloco mostra o que há nele e os botões "Como chegar" e "Ver no mapa". "Como chegar" abre a navegação a pé: em **Saindo de** e **Indo para**, escolha a minha localização (em tempo real, passo a passo, com horário de chegada), um bloco, um ponto de referência ou um serviço do campus (Biblioteca, Secretaria…). Entre dois lugares do campus, a rota não precisa de GPS e mostra o tempo, a distância e todos os passos. À direita ficam Camadas (satélite), Centralizar (minha localização), 3D, zoom e bússola (clique: norte; dois cliques: campus inteiro). Usuários da equipe (staff) podem corrigir a posição dos blocos no botão de ajustar pontos.
* A versão anterior do painel continua em `/dashboard-original/`.

Sem estudantes no banco, a interface usa dados de demonstração (o dataset real é carregado com `python manage.py importar_dataset`). O dataset traz 120 alunos fictícios de um único curso; no SIMPA, cada um tem um nome completo aleatório, o RA com prefixo 202 ("2020001") e um de três cursos — **Engenharia de Software**, **Inteligência Artificial** e **Engenharia Civil**, 40 em cada (sorteio fixo em `estudantes/sinteticos.py`, igual em todos os computadores). As comunidades do Social não vêm prontas: professores e a equipe criam cada uma e podem vincular um curso, cujos alunos entram como membros.
**Mapa:** coloque o token público do Mapbox em `MAPBOX_TOKEN=pk...` no `.env` (veja `.env.example`); ele não fica no repositório. Para publicar o site, use um token restrito à URL dele. A localização em tempo real só funciona em `localhost`/`127.0.0.1` ou em HTTPS — para testar no celular, publique o SIMPA com HTTPS.
**Atlas:** com `OPENAI_API_KEY` no `.env`, as respostas vêm da API Responses da OpenAI, que consulta os dados do SIMPA por meio de ferramentas (análise do aluno, indicadores do curso, lista de alunos em risco, local no campus, proposta de intervenção e gráficos). A chave fica só no servidor — nunca vai para o navegador nem para o Git. Sem chave (ou se a OpenAI não responder), o Atlas usa o **modo simples**, que monta respostas a partir das mesmas consultas. É preciso estar logado; dados de alunos do banco real só aparecem para a equipe (staff) — os demais usuários podem perguntar sobre o campus. Para responder, o Atlas envia à OpenAI só o necessário (nome, curso, notas, frequência e alertas; nunca e-mail ou CPF). Cada resposta registra as ferramentas usadas (veja "Conversas com o Atlas" no `/admin/`). Para testar a chave e o modelo, rode `python manage.py atlas_verificar` (mostra a chave mascarada e a mensagem de erro exata da OpenAI, se houver). Depois de mudar o `.env`, reinicie o servidor.
Cadastrar ou editar alunos e registrar intervenções pela interface exige estar logado (por exemplo, pelo `/admin/`); com os dados de demonstração, as intervenções ficam guardadas na sessão do navegador.
Animações: todos os módulos e as telas de acesso usam um único sistema de movimento (`app/static/simpa/movimento.js` e `movimento.css`), com três durações (rápida, média e lenta), três curvas e os mesmos padrões de entrada, saída, troca e cascata. Com "reduzir movimento" ligado no sistema operacional, nada anima.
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

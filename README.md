# JobFinder AI — recrutador pessoal automatizado

Plataforma web que procura vagas reais em várias fontes, remove duplicadas, calcula a compatibilidade (0–100%)
com o seu perfil de forma transparente, envia alertas e organiza o acompanhamento das candidaturas.

> **Princípios.** Somente vagas reais, coletadas de APIs oficiais, feeds públicos e buscadores autorizados.
> Nada de vagas, salários, datas ou links inventados: o que a fonte não informa aparece como “não informado”.
> Não contorna login, CAPTCHA ou limites de nenhuma plataforma (LinkedIn incluso). **Nunca se candidata
> por você**: as candidaturas são feitas por você no site original e apenas registradas aqui.

---

## Sumário
1. [Funcionalidades](#funcionalidades)
2. [Arquitetura](#arquitetura)
3. [Executar com Docker (recomendado)](#executar-com-docker-recomendado)
4. [Executar sem Docker](#executar-sem-docker)
5. [Configurar as APIs](#configurar-as-apis)
6. [Primeiros passos no sistema](#primeiros-passos-no-sistema)
7. [Fontes de vagas](#fontes-de-vagas)
8. [Como a compatibilidade é calculada](#como-a-compatibilidade-é-calculada)
9. [Testes](#testes)
10. [Segurança e LGPD](#segurança-e-lgpd)
11. [Limitações conhecidas](#limitações-conhecidas)

---

## Funcionalidades

| Área | O que faz |
|---|---|
| **Perfil profissional** | Cargo atual e desejados, área, senioridade, experiências, formação, cursos, certificações, competências técnicas e comportamentais, idiomas, ferramentas, pretensão salarial, modalidades, localização, deslocamento, viagem/mudança, contratos e palavras-chave obrigatórias, desejáveis e excluídas. |
| **Importação de currículo** | PDF ou DOCX (até 8 MB). Extração por regras (sempre) e por IA (se configurada). Os dados extraídos aparecem para revisão e só são gravados quando você aplica. |
| **Perfis de busca** | Vários perfis com cargos, palavras-chave, regiões, empresas, fontes, remoto/internacional e agendamento próprio. Mostra a prévia das consultas que serão feitas. |
| **Busca automática** | A cada 30 min, 1 h, 6 h, diária, em horários fixos (no seu fuso) ou só manual. |
| **Busca manual** | Por palavras-chave, empresa, cargo + região, internacionais ou só remotas. |
| **Deduplicação** | Por fonte + id, por URL canônica e por “impressão digital” (título + empresa + cidade). Detecta **vaga republicada** e mostra a publicação anterior. Une a mesma vaga encontrada em várias fontes (“também em…”). |
| **Compatibilidade** | Nota 0–100 com pesos configuráveis, requisitos obrigatórios × desejáveis atendidos, parciais ou não atendidos, competências ausentes, pontos positivos, dificuldades, explicação em português, confiança da análise e histórico da nota. IA opcional (60% regras + 40% IA). |
| **Painel** | Indicadores (encontradas, novas, compatíveis, acima de 80%, empresas, remotas/híbridas/presenciais, última e próxima pesquisa), gráficos por dia, distribuição de notas, por fonte e melhores oportunidades. |
| **Lista de vagas** | Filtros (nota, modalidade, fonte, senioridade, contrato, salário, datas, situação, empresa, novas, etapa) e ordenações (nota, publicação, descoberta, salário). Exportação **CSV/Excel**. **Comparação** lado a lado. |
| **Detalhe da vaga** | Datas de **publicação** e de **descoberta** separadas, verificação de link (expirada/ativa), análise do currículo × vaga com sugestões de palavras-chave. |
| **Candidaturas** | Kanban com arrastar e soltar: Encontrada → Interessante → Quero me candidatar → Candidatura realizada → Entrevista → Aprovado/Reprovado/Descartado. Observações, contatos, etapas, lembretes e histórico. |
| **Notificações** | No sistema, por e-mail e Telegram. Regras: todas, acima de 70/80/90%, empresas específicas, só remotas. Nunca repete a mesma vaga no mesmo canal. Lembretes de candidatura. |
| **Relatórios** | Relatório semanal (tela + e-mail às segundas). |
| **Empresas** | Favoritas (sempre alertam) e bloqueadas (ocultas). |
| **Fontes** | Situação, ativar/desativar, limite diário, consultas e erros nas últimas 24 h, histórico de consultas, teste real de conexão e empresas monitoradas (ATS). |
| **Histórico** | Cada pesquisa registra parâmetros, consultas por fonte, quantidade de resultados, duração e erros. |

## Arquitetura

```
frontend (Next.js 16 + React 19 + Tailwind 4)  ──/api──►  backend (FastAPI)
                                                             │
                     PostgreSQL ◄── SQLAlchemy/Alembic ──────┤
                     Redis ◄── cache, travas, fila ──────────┤
                     Celery worker + beat (agendamento) ◄────┘
```

* **Backend — Python/FastAPI.** O ecossistema Python é o mais maduro para extração de texto de PDF/DOCX,
  normalização de texto, comparação aproximada (rapidfuzz) e integrações de IA. Pydantic valida toda entrada.
* **PostgreSQL** com colunas JSONB para dados semiestruturados (requisitos, análise, configuração das fontes).
* **Celery + Redis** para buscas em segundo plano, agendamento (beat verifica perfis vencidos a cada minuto),
  verificação de links (3 h), lembretes (15 min) e relatório semanal. Existe também o modo `TASK_MODE=embedded`,
  que roda o agendador dentro da API — prático para usar sem Docker.
* **Frontend — Next.js (App Router).** As chamadas `/api/*` são encaminhadas ao backend, então o cookie de sessão
  (httpOnly) fica no mesmo domínio.
* **Conectores** isolados (`backend/app/services/sources/`), cada um com limite por minuto, cache e
  tratamento de erro próprio: a falha de uma fonte nunca interrompe as demais.

```
backend/
  app/api/routes/        rotas REST (auth, perfil, buscas, vagas, candidaturas, fontes, configurações…)
  app/models/            entidades SQLAlchemy
  app/services/
    sources/             conectores (remote_boards, ats, aggregators, web_search, registry)
    matching/            motor de regras, camada de IA e serviço de reavaliação
    runner.py            orquestra uma pesquisa (fontes → deduplicação → nota → alertas)
    ingest.py            gravação, deduplicação e detecção de republicação
    resume_parser.py     leitura de currículo
    notifier.py          e-mail, Telegram, alertas e lembretes
    link_checker.py      vagas expiradas
  app/worker/            Celery (tarefas e agendamento) e agendador embutido
  alembic/               migrações
  tests/                 testes automatizados
frontend/src/app/        telas (painel, vagas, perfil, buscas, candidaturas, fontes, configurações…)
```

Documentação interativa da API: `http://localhost:8000/api/docs`.

## Executar com Docker (recomendado)

Requisitos: Docker com Docker Compose.

```bash
cp .env.example .env
# Edite .env e preencha pelo menos:
#   SECRET_KEY=        (gere com: openssl rand -hex 32)
#   POSTGRES_PASSWORD= (qualquer senha forte)
docker compose up -d --build
```

Acesse **http://localhost:3000** e crie sua conta (o primeiro usuário vira administrador).

Serviços: `postgres`, `redis`, `backend` (aplica as migrações ao iniciar), `worker`, `beat` e `frontend`.

```bash
docker compose ps                 # situação
docker compose logs -f worker     # acompanhar as pesquisas
docker compose down               # parar (os dados ficam no volume pgdata)
```

Em produção atrás de HTTPS, defina `COOKIE_SECURE=true` e ajuste `CORS_ORIGINS`.
Para impedir novos cadastros após criar sua conta, use `ALLOW_REGISTRATION=false`.

## Publicar na internet para usar no celular (Supabase + Railway)

O `Dockerfile` da raiz gera **um único serviço** com a tela, a API e o agendador embutido
(`TASK_MODE=embedded`, sem Redis). O banco fica no Supabase.

1. **Supabase:** no projeto, *Connect* → **Session pooler** → copie a URL
   (`postgresql://postgres.<ref>:[SENHA]@aws-…pooler.supabase.com:5432/postgres`).
   Se não souber a senha do banco: *Project Settings → Database → Reset database password*.
   As tabelas são criadas automaticamente na primeira inicialização (já criadas se você seguiu o assistente).
2. **Railway:** *New Project → Deploy from GitHub repo* → escolha este repositório e o ramo do projeto.
   O `railway.json` já indica o Dockerfile e o teste de saúde (`/api/health`).
3. Em **Variables**, adicione:

   | Variável | Valor |
   |---|---|
   | `DATABASE_URL` | a URL do *Session pooler* com a senha |
   | `SECRET_KEY` | um texto aleatório longo (ex.: `openssl rand -hex 32`) |
   | `COOKIE_SECURE` | `true` |
   | `CORS_ORIGINS` | o endereço gerado, ex.: `https://jobfinder.up.railway.app` |

4. Em **Settings → Networking → Generate Domain** para obter o link.
5. Abra o link no celular, crie sua conta e depois defina `ALLOW_REGISTRATION=false` para ninguém mais se cadastrar.
6. No celular: menu do navegador → **Adicionar à tela inicial** (abre em tela cheia, como app).

Não mantenha mais de uma réplica: o agendador embutido deve rodar em uma só instância.
As chaves de API (SerpAPI, IA, Telegram…) podem ser cadastradas depois pela tela Configurações.

## Publicar no Vercel (com banco e agendamento no Supabase)

São **dois projetos no Vercel** importados do mesmo repositório:

| Projeto | Root Directory | Variáveis |
|---|---|---|
| **API** (ex.: `jobfinder-api`) | `backend` | `DATABASE_URL` = URL do *Transaction pooler* do Supabase (porta 6543) com a senha · `SECRET_KEY` = texto aleatório longo · `TASK_MODE=inline` · `COOKIE_SECURE=true` · `CRON_SECRET` = segredo do agendador |
| **Tela** (ex.: `jobfinder`) | `frontend` | `BACKEND_URL` = endereço da API, ex.: `https://jobfinder-api.vercel.app` |

* No Vercel não há processo contínuo: a pesquisa roda dentro da requisição (`TASK_MODE=inline`,
  até 5 min por chamada) e o **agendamento é feito pelo Supabase** (pg_cron + pg_net), que chama
  `/api/cron/searches` a cada 10 min, `/reminders` a cada 15 min, `/links` a cada 3 h e `/weekly` às segundas.
  A URL da API e o `CRON_SECRET` ficam no Vault do Supabase (`jobfinder_api_url`, `jobfinder_cron_secret`).
* Depois de criar sua conta, defina `ALLOW_REGISTRATION=false` no projeto da API e faça *Redeploy*.

## Executar sem Docker

Requisitos: Python 3.12+, Node 20+, PostgreSQL 14+ e (opcional) Redis.

```bash
# 1) Banco
createuser -P jobfinder        # senha: jobfinder (ou ajuste DATABASE_URL)
createdb -O jobfinder jobfinder

# 2) Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env         # preencha SECRET_KEY; para não usar Redis/Celery: TASK_MODE=embedded
alembic upgrade head
uvicorn app.main:app --port 8000

# (somente com TASK_MODE=celery, em outros terminais)
celery -A app.worker.celery_app worker --loglevel=INFO
celery -A app.worker.celery_app beat --loglevel=INFO

# 3) Frontend
cd ../frontend
npm install
npm run dev                     # ou: npm run build && npm start
```

Acesse http://localhost:3000. Se o backend estiver em outro endereço, defina `BACKEND_URL` antes do build.
Sem Redis o cache funciona em memória (modo `embedded`).

## Configurar as APIs

Todas as chaves são **opcionais**. Podem ser informadas de dois jeitos:

1. **Na tela Configurações → Integrações** (recomendado): por usuário, criptografadas no banco (Fernet),
   exibidas mascaradas, com botão **Testar conexão**.
2. **No arquivo `.env`** (valem para todos os usuários): veja os nomes em [`.env.example`](.env.example).

| Integração | Para que serve | Onde obter | Custo |
|---|---|---|---|
| **SerpAPI** (`SERPAPI_API_KEY`) | **Recomendado.** Google, Google Vagas e todas as fontes “via buscador”: LinkedIn (páginas públicas indexadas), Indeed, Glassdoor, Catho, InfoJobs, Gupy, Vagas.com.br, Trabalha Brasil, Empregos.com.br, BNE, Programathor, GeekHunter, 99jobs, Abler, Pandapé, Revelo, Wellfound, Monster, ZipRecruiter e páginas de carreira (ATS) | https://serpapi.com/manage-api-key | Plano gratuito pequeno; pago a partir de ~US$ 75/mês |
| **Google Programmable Search** (`GOOGLE_CSE_API_KEY` + `GOOGLE_CSE_CX`) | Alternativa ao SerpAPI para as fontes “via buscador” | https://developers.google.com/custom-search/v1/introduction | 100 consultas/dia grátis; US$ 5 por 1.000. **Fechado para novos clientes; desligamento anunciado para 01/01/2027** |
| **Adzuna** (`ADZUNA_APP_ID` + `ADZUNA_APP_KEY`) | Vagas do Brasil e de outros países via API oficial | https://developer.adzuna.com/ | Gratuito com limites |
| **Jooble** (`JOOBLE_API_KEY`) | Agregador via API oficial | https://jooble.org/api/about | Gratuito mediante cadastro |
| **IA** (`AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL`) | Leitura de currículo com IA e análise aprofundada. Provedores: `anthropic`, `openai` ou `openai_compatible` (qualquer API compatível, inclusive modelos locais) | https://console.anthropic.com/ ou https://platform.openai.com/ | Por uso. Limitado por `AI_MAX_JOBS_PER_RUN` (padrão 15 por pesquisa) e `AI_MIN_RULE_SCORE` |
| **Telegram** (`TELEGRAM_BOT_TOKEN`) | Alertas no Telegram. Crie um bot com @BotFather e informe seu *chat id* em Notificações | https://core.telegram.org/bots | Gratuito |
| **SMTP** (`SMTP_*`) | Alertas e relatório semanal por e-mail (porta 587 com STARTTLS ou 465 com SSL) | Seu provedor de e-mail (ex.: senha de app do Gmail) | Depende do provedor |

Sem nenhuma chave, o sistema já busca em **Remotive, Remote OK, We Work Remotely, Arbeitnow e nas páginas de
carreira de empresas que usam Greenhouse, Lever, Ashby e SmartRecruiters**.

## Primeiros passos no sistema

1. **Crie a conta** em `/login` (é preciso aceitar o tratamento de dados — LGPD).
2. **Meu perfil:** importe o currículo (PDF/DOCX), revise o que foi extraído, clique em *Aplicar ao perfil* e
   complete cargos desejados, modalidades, localização, pretensão salarial e palavras-chave. Salve.
3. **Buscas automáticas:** ajuste o perfil “Busca principal” (cargos, regiões, empresas, fontes e frequência)
   ou crie outros. Use *Prévia* para ver as consultas que serão feitas.
4. **Painel → Pesquisar agora** para a primeira coleta. Depois disso, o agendamento roda sozinho.
5. **Fontes de vagas:** ative/desative fontes, defina limites diários e informe empresas a monitorar nos
   ATS (ex.: `nubank` para `boards.greenhouse.io/nubank`). Use *Testar* para uma consulta real.
6. **Notificações:** escolha canais e regras (todas, ≥70/80/90%, empresas, só remotas).
7. **Vagas → detalhe:** veja a explicação da nota, mova para o kanban e candidate-se **no site original**.

## Fontes de vagas

| Fonte | Como é acessada | Precisa de chave? |
|---|---|---|
| Remotive | API pública oficial | Não |
| Remote OK | Feed JSON público (com atribuição) | Não |
| We Work Remotely | Feeds RSS públicos por categoria | Não |
| Arbeitnow | API pública (Europa; desativada por padrão) | Não |
| Greenhouse, Lever, Ashby, SmartRecruiters | APIs públicas de vagas das empresas (páginas de carreira) | Não |
| Google Vagas | SerpAPI (`google_jobs`) | SerpAPI |
| LinkedIn | Somente páginas **públicas** de vagas indexadas pelo Google (`linkedin.com/jobs/view`). Sem login, sem raspagem do site | SerpAPI ou Google CSE |
| Indeed, Glassdoor, Catho, InfoJobs, Gupy, Vagas.com.br, Trabalha Brasil, Empregos.com.br, BNE, Programathor, GeekHunter, 99jobs, Abler, Pandapé, Revelo, Wellfound, Monster, ZipRecruiter | Busca no Google restrita ao site (`site:`), aceitando apenas URLs de vaga individual | SerpAPI ou Google CSE |
| Páginas de carreira (ATS) via Google | Descobre empresas em Greenhouse/Lever/Ashby/Gupy e passa a consultar a API pública delas | SerpAPI ou Google CSE |
| Adzuna | API oficial | Adzuna |
| Jooble | API oficial | Jooble |

Observações honestas:
* **LinkedIn não oferece API pública de vagas** para uso pessoal. O JobFinder não faz login, não simula sessão e
  não raspa o LinkedIn; usa apenas resultados públicos de buscadores.
* A API do portal da **Gupy** deixou de responder publicamente (HTTP 404). As vagas da Gupy são encontradas
  pelo Google (`site:gupy.io`).
* Sites sem API pública não são raspados diretamente; dependem do buscador. Os dados vêm do trecho indexado,
  por isso essas vagas aparecem como “dados parciais” e a confiança da análise é menor.
* Datas aproximadas (ex.: “há 3 dias”, vindas do Google Vagas) são marcadas como aproximadas. Datas de
  “atualização” de agregadores não são tratadas como data de publicação.

## Como a compatibilidade é calculada

Cada critério recebe uma nota de 0 a 100 e um peso (ajustável em **Configurações**):

| Critério | Peso padrão |
|---|---|
| Compatibilidade do cargo | 22 |
| Competências técnicas (obrigatórias 85% / desejáveis 15%) | 22 |
| Experiência (anos exigidos × seus anos) | 10 |
| Localização | 8 |
| Modalidade | 8 |
| Formação acadêmica | 7 |
| Senioridade | 6 |
| Faixa salarial (convertida para valor mensal) | 6 |
| Idiomas | 5 |
| Competências comportamentais | 3 |
| Tipo de contrato | 3 |

* **Critérios sem informação na vaga ficam “não avaliados”** e saem da média — não viram zero nem 100.
  A proporção avaliada define a **confiança** (alta/média/baixa).
* Se o cargo for pouco parecido (nota de cargo < 60), a nota final é limitada para não inflar vagas de outra área.
* Palavras-chave obrigatórias ausentes reduzem a nota; desejáveis somam bônus; palavras excluídas e empresas
  bloqueadas excluem a vaga.
* Os requisitos são separados em **obrigatórios** e **desejáveis** pelos títulos da descrição
  (“Requisitos”, “Diferenciais”, “Requirements”, “Nice to have”…) e marcados como atendido, parcial, não atendido
  ou não verificável.
* Com IA configurada, as melhores vagas novas recebem análise adicional e a nota final passa a ser
  60% regras + 40% IA (o detalhamento da IA aparece separado).
* Ao mudar o perfil, os pesos ou as empresas bloqueadas, todas as vagas são reavaliadas e a mudança entra no
  **histórico da nota**.

## Testes

```bash
cd backend
source .venv/bin/activate
pip install -r requirements-dev.txt
# usa um banco separado: crie-o antes (createdb -O jobfinder jobfinder_test)
pytest -q                       # testes unitários, de integração da API e dos conectores (HTTP simulado)
RUN_LIVE=1 pytest -q tests/test_live_sources.py   # consultas reais às fontes públicas (requer internet)

cd ../frontend
npm run lint && npm run build
```

O que é coberto: normalização (salário, local, datas, senioridade, URLs canônicas), extração de requisitos,
motor de compatibilidade, deduplicação e republicação, pipeline completo com fontes simuladas e com falha,
autenticação, perfil e importação de currículo PDF/DOCX, filtros, exportação, candidaturas, criptografia de
credenciais, preferências, LGPD, isolamento entre usuários e os conectores (respostas HTTP simuladas e
reais com `RUN_LIVE=1`).

## Segurança e LGPD

* Senhas com **bcrypt**; sessão em **cookie httpOnly** (SameSite=Lax; `Secure` com `COOKIE_SECURE=true`)
  ou token Bearer; limite de tentativas de login e de pesquisas.
* Cada consulta ao banco é filtrada pelo usuário logado (testado).
* Credenciais de integrações **criptografadas** (Fernet) e nunca devolvidas por completo; nenhuma chave no código.
* Validação de entrada com Pydantic; uploads limitados a PDF/DOCX de até 8 MB; cabeçalhos de segurança.
* **LGPD:** consentimento no cadastro, finalidade explicada, exportação de todos os dados em JSON
  (Configurações → Privacidade) e exclusão definitiva da conta com todos os dados.

## Limitações conhecidas

* As fontes brasileiras e o LinkedIn **dependem de SerpAPI ou Google CSE** (pagos acima da cota gratuita);
  sem chave, a busca usa apenas as fontes abertas, que têm mais vagas remotas/internacionais.
* O Google Programmable Search não aceita novos clientes e tem desligamento anunciado para 01/01/2027;
  prefira o SerpAPI.
* Vagas vindas de buscador têm descrição parcial; a nota é calculada com menos critérios (confiança menor).
* A verificação de link só consulta diretamente as APIs de ATS. Para LinkedIn, Indeed, Glassdoor, Catho e
  InfoJobs ela não acessa o site (respeitando termos e bloqueios); essas vagas são marcadas como
  “situação desconhecida” quando deixam de aparecer por 60 dias.
* A extração por regras (currículo e requisitos) é heurística; a IA melhora bastante a qualidade.
* A compatibilidade de cargo usa similaridade textual e uma tabela de traduções PT→EN; cargos muito
  específicos podem precisar ser escritos também em inglês nos perfis de busca.

# Match Licitações IA

Painel que **lê os PDFs dos seus atestados (CATs)**, **busca sozinho as licitações abertas no PNCP** e **entrega só as que o seu acervo técnico atende**, com índice de aderência, matriz de comprovação (requisito × atestado × evidência) e prazos.

- **Painel:** https://rafaelroriz-age.github.io/licit-ia-dash/
- **API:** https://licit-ia-api.onrender.com (documentação em `/api/docs`)

## Como usar

1. Entre com o seu usuário e senha (usuários cadastrados em `APP_USERS`; o `admin` usa `ADMIN_PASSWORD` local).
2. **Acervo técnico** → arraste os PDFs das CATs/atestados. A IA lê inclusive PDFs escaneados e extrai objeto, atividades, quantitativos e palavras-chave de busca. Tudo pode ser editado. Ao concluir a leitura, o sistema **reprocessa automaticamente** as licitações com o novo acervo (acompanhe no painel de status).
3. **Configurações** → confira as UFs de interesse (padrão GO, TO, DF), palavras extras, pré-filtro de escopo e o score mínimo (padrão 70%).
4. **Dashboard** → "Buscar no PNCP agora" (ou espere a busca automática diária às 07:00).
5. **Licitações → Aderentes** mostra só o que os atestados atendem. Abra uma licitação para ver a recomendação, quais exigências de habilitação batem com quais atestados (com evidência), o documento do PNCP lido e a contagem regressiva. Marque "Acompanhar", "Vou participar" ou "Descartar".
6. Se o Supabase for pausado por inatividade, use o botão **"Reativar banco de dados"** exibido no topo do painel.

Também dá para importar um edital pelo link do PNCP ou cadastrar um edital manualmente (com PDF ou texto).

> A primeira visita do dia pode levar até ~1 minuto: o servidor gratuito do Render "dorme" sem uso.

## Como funciona

```
GitHub Pages (React) ──JWT──► Render free (FastAPI) ──► Supabase Postgres (dados + PDFs)
                                         ├──► PNCP (busca de editais abertos + documentos)
                                         └──► DeepSeek deepseek-flash (leitura de PDF e análise)
GitHub Actions: CI · deploy · busca diária 07:00 · keep-alive
```

1. **Atestado:** texto por página com `pypdfium2`; páginas escaneadas viram imagem e são transcritas pela IA; depois a IA estrutura os dados.
2. **Busca:** perfil consolidado dos atestados (palavras-chave técnicas, atividades e objeto) é buscado no PNCP (`status=recebendo_proposta`, UFs do perfil).
3. **Pré-filtro de escopo sem IA:** valida o objeto contra a taxonomia de serviços do acervo (edificações, instalações, estrutura, impermeabilização etc.), bloqueia credenciamentos, fornecimento de bens/materiais, locação, mão de obra terceirizada, eventos e similares, e aplica o limiar de aderência configurado (padrão 45%) antes de chamar a IA.
4. **Análise IA:** baixa Edital/Termo de Referência/anexos do PNCP (PDF ou ZIP), recorta a qualificação técnica e cruza com cada atestado. A IA valida primeiro se o objeto está no escopo do acervo e só pontua requisitos com evidência real em matriz (ATENDE/PARCIAL/NAO). O score é calculado no backend: ≥ 90% alta, 70–89% com ressalvas, < 70% baixa; lacuna obrigatória limita a 69% e objeto fora do escopo limita a 30%.
5. **Outras fontes:** além do PNCP, a busca lê avisos de licitação nos diários oficiais municipais (API aberta do Querido Diário) e as páginas de licitação cadastradas em Configurações, respeitando o `robots.txt` de cada site. Esses itens passam pelo mesmo pré-filtro e aparecem em **Licitações → Outras fontes**; o aviso não traz exigências de habilitação, então a análise completa roda quando o PDF do edital é anexado (ou baixado da página cadastrada). Detalhes em [DEC-006](00_docs/projeto/decisoes.md).
6. **Reavaliação automática:** ao incluir, editar, reler ou excluir um atestado, o sistema dispara nova busca e revalida as oportunidades abertas, atualizando o dashboard e indicando o reprocessamento na tela.

## Desenvolvimento local

```bash
# backend
python -m venv .venv && .venv/Scripts/pip install -r backend/requirements-dev.txt   # Windows
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --reload             # usa ../.env
../.venv/Scripts/python -m pytest -q

# frontend
cd frontend && npm ci && VITE_API_URL=http://localhost:8000 npm run dev
```

Sem `DATABASE_URL`, o backend usa SQLite local (`backend/local.db`).

## Operação

| Tarefa | Como |
| --- | --- |
| Deploy do frontend | automático a cada merge na `main` que altere `frontend/` |
| Deploy do backend | automático a cada merge na `main` que altere `backend/` (testes → API do Render) |
| Busca diária | workflow `cron-sync.yml` (07:00); manual em Actions → "Run workflow". Falha em parte das fontes vira aviso no resumo; só fica vermelha se a busca não rodar |
| Keep-alive | workflow `keep-alive.yml`, a cada 10 min das 07h às 21h; falha se a API ou o banco não responder |
| Trocar a senha | gere o hash: `python -c "import bcrypt;print(bcrypt.hashpw(b'NOVA', bcrypt.gensalt()).decode())"` e atualize `ADMIN_PASSWORD_HASH` no Render (Environment) |
| Trocar a chave/modelo da IA | `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL` no Render |
| Ajustar a IA | prompts versionados em `backend/app/prompts/*.md` |
| Criar/atualizar o serviço no Render | `python scripts/deploy_render.py` (lê o `.env`) |
| Recarregar CATs locais | `python scripts/seed_atestados.py --api <API_URL>` |
| Teste ponta a ponta | `python scripts/smoke_test.py --api <API_URL> [--sync]` |

A branch `main` é protegida: mudanças entram por pull request com os checks `backend` e `frontend` verdes.

## Segurança e dados

- Segredos só em variáveis de ambiente (Render / GitHub Secrets / `.env` local, que está no `.gitignore`).
- PDFs de CATs **não** vão para o git (`*.pdf` e `atestados_locais/` no `.gitignore`).
- Os textos e imagens dos documentos são enviados à DeepSeek para leitura e análise. Detalhes em [DEC-005](00_docs/projeto/decisoes.md).
- A recomendação é apoio à decisão: confira as evidências antes de protocolar.

Documentação de produto e arquitetura em [00_docs/](00_docs/).

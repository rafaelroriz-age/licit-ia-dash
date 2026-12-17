# Deploy no Render — Painel Match Licitações IA

> Base: [arquitetura.md](../arquitetura.md) (stack e seção 9 — MCP Render já conectado ao workspace, [DEC-001](./decisoes.md)) e [orcamento-custos-operacionais.md](./orcamento-custos-operacionais.md) (orçamento em Azure, usado aqui como comparação).
> Fonte de preços/especificação: [render.com/pricing](https://render.com/pricing), [render.com/docs/projects](https://render.com/docs/projects) e [render.com/docs/blueprint-spec](https://render.com/docs/blueprint-spec) (consultados nesta sessão — confirmar novamente antes da aprovação final, pois preços podem mudar).

## 1. Objetivo

Sim, é possível usar o Render para este sistema: criar um **Project dedicado** (`licit-ia-dash`) que agrupa todos os serviços (frontend, backend, worker, banco, fila) em ambientes isolados, com uma **chave de API de LLM configurável por ambiente** — permitindo usar um modelo mais barato (ex.: `gpt-4o-mini`) sem alterar código, só variável de ambiente.

## 2. Render "Project" e Environments

- Um **Project** no Render agrupa múltiplos **Environments** (ex.: `homologacao`, `producao`), cada um com seus próprios serviços e variáveis de ambiente isoladas.
- **Workspace Hobby (gratuito)** permite até **2 environments por Project** — suficiente para `homologacao` + `producao` sem custo de assinatura.
- Recursos que exigem **workspace Pro ($25/mês fixo)**: autoscaling horizontal, ambientes protegidos avançados, mais de 1 assento (usuário) com acesso ao dashboard, isolamento de rede entre ambientes.
- Recomendação: começar em **Hobby** para o piloto (1 responsável técnico); migrar para **Pro** quando mais de uma pessoa do time precisar administrar o Render ou quando autoscaling for necessário em produção.

## 3. Mapeamento arquitetura → serviços Render

| Componente ([arquitetura.md](../arquitetura.md)) | Serviço no Render | Observações |
| --- | --- | --- |
| Frontend React/Vite | **Static Site** | Build automático a cada push; CDN global incluído; custo $0. |
| Backend NestJS (API REST) | **Web Service** (runtime `node` ou `docker`) | Auto-deploy via GitHub; health check em `/health`. |
| Workers BullMQ (sincronização PNCP, análise IA) | **Background Worker** | Mesmo repositório/imagem do backend, `startCommand` apontando para o processo de worker. |
| Job agendado alternativo | **Cron Job** (opcional) | Alternativa ao agendamento interno do BullMQ; cobrança por minuto executado (a partir de $0,00016/min). |
| PostgreSQL 16 + `pgvector` | **Render Postgres** | `pgvector` é extensão **suportada nativamente** (`CREATE EXTENSION vector;`) — confirmado na documentação oficial. |
| Redis (fila BullMQ) | **Render Key Value** (compatível com Redis) | Antigo "Render Redis"; mesmo protocolo, usado como broker do BullMQ. |
| Object Storage (documentos CAT/edital) | **Fora do Render** — usar S3-compatível externo (Cloudflare R2 recomendado) | Render não oferece object storage nativo; a URL assinada já prevista na arquitetura (ADR-04) funciona igual com R2. |
| Motor de IA (LLM) | **Fora do Render** — chamada HTTPS externa (Azure OpenAI/OpenAI/outro) | Chave e modelo guardados como variável de ambiente por Environment. |

## 4. Estratégia: chave de API com modelo mais barato

- Backend expõe a configuração do motor de IA via variáveis de ambiente, **não hardcoded**: `LLM_API_KEY`, `LLM_MODEL`, `LLM_PROVIDER` — já alinhado à ADR-03 (motor híbrido embeddings + LLM).
- Em `homologacao`, usar um modelo de custo mínimo (ex.: `gpt-4o-mini` ou equivalente) para testes; em `producao`, manter o mesmo padrão barato e reservar um modelo mais caro (ex.: `gpt-4o`) só como fallback manual para editais de maior complexidade/valor.
- Cada Environment do Render tem suas próprias variáveis — permite usar **chaves de API diferentes** (ex.: conta de testes vs. conta de produção) sem risco de misturar consumo/billing.
- Segredos devem ser criados com `sync: false` no Blueprint (o Render pede o valor pelo Dashboard, nunca commitado em `render.yaml`) — mesmo princípio de "segredos só por variável de ambiente" já adotado em [DEC-001](./decisoes.md).

## 5. Blueprint de referência (`render.yaml`)

Estrutura ilustrativa usando `projects`/`environments` (validar campo a campo com `render blueprints validate` antes do uso real):

```yaml
projects:
  - name: licit-ia-dash
    environments:
      - name: homologacao
        services:
          - type: web
            name: licit-web-homolog
            runtime: static
            buildCommand: npm run build
            staticPublishPath: ./apps/web/dist
          - type: web
            name: licit-api-homolog
            runtime: docker
            dockerfilePath: ./apps/api/Dockerfile
            healthCheckPath: /health
            plan: starter
            envVars:
              - key: DATABASE_URL
                fromDatabase: { name: licit-db-homolog, property: connectionString }
              - key: REDIS_URL
                fromService: { type: keyvalue, name: licit-cache-homolog, property: connectionString }
              - key: LLM_MODEL
                value: gpt-4o-mini
              - key: LLM_API_KEY
                sync: false
          - type: worker
            name: licit-worker-homolog
            runtime: docker
            dockerfilePath: ./apps/api/Dockerfile
            dockerCommand: node dist/worker.js
            plan: starter
            envVars:
              - fromGroup: licit-shared-homolog
          - type: keyvalue
            name: licit-cache-homolog
            plan: starter
            ipAllowList: []
        databases:
          - name: licit-db-homolog
            plan: basic-1gb
        envVarGroups:
          - name: licit-shared-homolog
            envVars:
              - key: LLM_MODEL
                value: gpt-4o-mini

      - name: producao
        services:
          - type: web
            name: licit-web-prod
            runtime: static
            buildCommand: npm run build
            staticPublishPath: ./apps/web/dist
          - type: web
            name: licit-api-prod
            runtime: docker
            dockerfilePath: ./apps/api/Dockerfile
            healthCheckPath: /health
            plan: standard
            scaling:
              minInstances: 1
              maxInstances: 3
              targetCPUPercent: 60
            envVars:
              - key: DATABASE_URL
                fromDatabase: { name: licit-db-prod, property: connectionString }
              - key: REDIS_URL
                fromService: { type: keyvalue, name: licit-cache-prod, property: connectionString }
              - key: LLM_MODEL
                value: gpt-4o-mini
              - key: LLM_API_KEY
                sync: false
          - type: worker
            name: licit-worker-prod
            runtime: docker
            dockerfilePath: ./apps/api/Dockerfile
            dockerCommand: node dist/worker.js
            plan: standard
          - type: keyvalue
            name: licit-cache-prod
            plan: standard
            ipAllowList: []
        databases:
          - name: licit-db-prod
            plan: pro-4gb
            highAvailability:
              enabled: true
```

> Autoscaling (`scaling`) e alta disponibilidade do Postgres (`highAvailability`) exigem **workspace Pro ou superior**.

## 6. Estimativa de custo no Render

Câmbio de referência: **USD 1 ≈ R$ 5,50** (ajustar pela cotação vigente).

### 6.1 Cenário Piloto (1 ambiente, workspace Hobby)

| Item | Plano | USD/mês | R$/mês |
| --- | --- | --- | --- |
| Workspace | Hobby | 0 | 0 |
| Static Site (frontend) | — | 0 | 0 |
| Web Service (backend) | Starter | 7 | 39 |
| Background Worker | Starter | 7 | 39 |
| Render Postgres (+pgvector) | Basic-1gb | 19 | 105 |
| Render Key Value | Starter | 10 | 55 |
| Object storage externo (Cloudflare R2, <5GB) | — | 1–3 | 5–17 |
| LLM (gpt-4o-mini, ~30 análises/mês) | — | 8–18 | 44–100 |
| Embeddings | — | 1–3 | 5–17 |
| **Total** | | **~53–67** | **~292–368** |

Comparável (um pouco mais barato) ao cenário Piloto/Homologação em Azure já orçado (~US$ 79–162 / R$ 440–890).

### 6.2 Cenário Produção (2 ambientes, workspace Pro)

| Item | Plano | USD/mês | R$/mês |
| --- | --- | --- | --- |
| Workspace | Pro | 25 | 138 |
| Homologação (reduzida, mesmos itens do piloto) | Starter/Basic | ~44 | ~242 |
| Static Site (produção) | — | 0 | 0 |
| Web Service (produção, autoscale 1–3 instâncias) | Standard | 25–75 | 138–413 |
| Background Worker (produção) | Standard | 25 | 138 |
| Render Postgres (+pgvector, HA opcional) | Pro-4gb | 55 (+custo de standby se HA ativado) | 303+ |
| Render Key Value | Standard | 32 | 176 |
| Object storage externo (R2, 20–50GB) | — | 5–10 | 28–55 |
| LLM (mix gpt-4o-mini/gpt-4o, 80–150 análises/mês) | — | 70–220 | 385–1.210 |
| Embeddings | — | 5–15 | 28–83 |
| **Total** | | **~286–461** | **~1.575–2.540** |

Também abaixo da faixa estimada em Azure para produção (~US$ 365–869 / R$ 2.075–4.790), **exceto** se alta disponibilidade (HA) do Postgres for ativada — validar custo exato do standby no Dashboard antes de decidir.

## 7. Passo a passo para criar o Project no Render

1. No [Render Dashboard](https://dashboard.render.com), clicar em *New > Project* e criar `licit-ia-dash` com o primeiro Environment (`homologacao`).
2. Adicionar o segundo Environment (`producao`) pelo botão *+ Add environment*.
3. Conectar o repositório do monorepo e subir o `render.yaml` (Blueprint) — o Render provisiona automaticamente Static Site, Web Service, Worker, Postgres e Key Value por Environment.
4. Preencher os valores solicitados para as variáveis marcadas `sync: false` (ex.: `LLM_API_KEY`) diretamente no Dashboard — nunca no arquivo versionado.
5. Configurar auto-deploy por branch: `develop` → `homologacao`, `main` → `producao` (`autoDeployTrigger`).
6. Ativar health checks (`/health`) e notificações de falha de deploy/serviço.
7. (Opcional) Usar o servidor MCP Render já conectado ao workspace ([DEC-001](./decisoes.md)) para consultar status de deploy/serviços diretamente do ambiente de desenvolvimento, sem abrir o Dashboard.

## 8. Riscos e limitações específicas do Render

- **Sem região no Brasil** — regiões disponíveis são Oregon, Ohio, Virginia (EUA), Frankfurt e Singapore; usuários no Brasil terão latência maior que em Azure Brazil South. Avaliar impacto real (o sistema é majoritariamente assíncrono/dashboard interno, então tende a ser tolerável).
- **Sem object storage nativo** — soma um fornecedor externo (Cloudflare R2 ou similar) à lista de dependências operacionais.
- **Autoscaling e HA exigem workspace Pro** — o custo de $25/mês fixo só se justifica quando o time precisa desses recursos ou de múltiplos assentos.
- **HA do Postgres não tem preço fechado na tabela pública** — confirmar valor exato do standby no Dashboard antes de orçar produção com HA ativado.
- Preços sujeitos a mudança — revalidar em [render.com/pricing](https://render.com/pricing) antes da aprovação final do orçamento.

## 9. Recomendação

- **Piloto/Homologação**: viável e mais barato que Azure — usar workspace Hobby, 1 Environment, modelo de LLM barato (`gpt-4o-mini`).
- **Produção**: viável e competitivo em custo, mas exige workspace Pro. Decisão entre Render e Azure para produção deve considerar também: necessidade de região no Brasil (latência), preferências de compliance da empresa e já-existência de outros serviços Azure (caso a empresa opere workloads lá).
- Sugestão de sequência: validar o piloto inteiramente no Render (baixo custo, setup rápido) e só então decidir o provedor definitivo de produção com dados reais de uso — mesmo próximo passo já registrado em [orcamento-custos-operacionais.md](./orcamento-custos-operacionais.md).

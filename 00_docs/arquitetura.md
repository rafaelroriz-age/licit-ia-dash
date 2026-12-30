# Arquitetura — Painel Match Licitações IA

> Fonte de domínio: [Apresentação Sistema.md](../01_output-context/Apresentação%20Sistema.md) e demonstração [Painel_Match_Licitacoes_Demo_Prazos-2.md](../01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md).
> Documentos derivados: [backlog.md](./backlog.md) · [prompts.md](./prompts.md) · [decisoes.md](./projeto/decisoes.md)

## 1. Visão geral do sistema

O Painel Match Licitações IA cruza o acervo técnico da empresa (Certidões de Acervo Técnico — CATs, atestados, documentos comprobatórios) com os requisitos de editais de licitação pública, gerando:

- **Índice de Aderência Técnica (Score)** por edital.
- **Matriz Inteligente de Comprovação Técnica** (rastreabilidade requisito ↔ atestado ↔ evidência ↔ lacuna ↔ ação).
- **Gestão de Prazos** do certame (publicação, esclarecimentos, impugnação, propostas, sessão pública).
- **KPIs gerenciais** (atestados cadastrados, editais monitorados, distribuição por faixa de aderência, editais em recebimento de propostas).

Diferencial evolutivo em relação à demonstração estática: os editais deixam de ser digitados manualmente e passam a ser **importados em tempo real do Portal Nacional de Contratações Públicas (PNCP)**, via API pública de consulta.

## 2. Stack tecnológica e justificativas

| Camada | Escolha | Justificativa |
| --- | --- | --- |
| Frontend | React 18 + TypeScript + Vite | SPA orientada a dashboard (cards, tabelas, cronogramas); a demo já usa esse padrão visual em HTML/CSS/JS estático — migração natural para componentes reutilizáveis. |
| UI Kit | Tailwind CSS + shadcn/ui + Recharts | Agilidade de estilização e componentes acessíveis prontos; Recharts cobre gráficos de KPI e distribuição de aderência. |
| Estado/Dados | TanStack Query + Zustand | Cache e revalidação de chamadas à API; estado leve de UI (filtros, wizard de análise) sem exigir Redux. |
| Backend | Node.js 20 + TypeScript + NestJS | Estrutura modular com injeção de dependência, ideal para múltiplos domínios (atestados, editais, análise, prazos) e para orquestrar integrações externas (PNCP, IA) com testabilidade. |
| Banco de dados | PostgreSQL 16 + extensão `pgvector` | Modelo relacional forte para rastreabilidade (matriz de comprovação) e suporte nativo a busca por similaridade vetorial (embeddings de requisitos x evidências). |
| Fila/Jobs | Redis + BullMQ | Processamento assíncrono: sincronização periódica com o PNCP, geração de análise de aderência (chamadas a LLM), reprocessamento de documentos. |
| Armazenamento de arquivos | Object storage compatível S3 (ex.: Azure Blob Storage) | PDFs de CATs, atestados e editais não devem ficar no banco relacional; URLs assinadas para download seguro. |
| Motor de IA | LLM (Azure OpenAI/OpenAI GPT) + embeddings para similaridade semântica | Extração de requisitos técnicos do texto do edital, comparação semântica com o acervo técnico e geração de recomendação/justificativa (a demo mostra outputs desse tipo: % de aderência, evidência textual, ação recomendada). |
| Integração externa | PNCP API de Consulta (REST pública, sem autenticação) | Fonte oficial de editais/contratações; substitui o cadastro manual do modo demonstração ("não consulta o PNCP em tempo real"). |
| Autenticação | JWT + RBAC | Perfis: Administrador, Gestor Técnico, Analista de Licitações, Jurídico — cada um com permissões distintas sobre cadastro, análise e aprovação. |
| Deploy | Docker + CI/CD | Reaproveita o servidor MCP Render já configurado no workspace ([DEC-001](./projeto/decisoes.md)) como um dos alvos possíveis de deploy; plano detalhado (Project, environments, custos) em [deploy-render.md](./projeto/deploy-render.md) e ADR-05. |

## 3. Diagrama de arquitetura

```mermaid
flowchart LR
    subgraph Cliente
        WEB[Frontend React/Vite]
    end

    subgraph Backend["Backend NestJS (API REST + Workers)"]
        API[API Gateway / Módulos REST]
        AUTH[Módulo Auth/RBAC]
        ATESTADOS[Módulo Atestados/CAT]
        EDITAIS[Módulo Editais]
        ANALISE[Módulo Motor de Aderência]
        MATRIZ[Módulo Matriz de Comprovação]
        PRAZOS[Módulo Gestão de Prazos]
        KPI[Módulo KPIs/Dashboard]
        QUEUE[(Fila BullMQ/Redis)]
    end

    subgraph IA["Serviço de IA"]
        LLM[LLM - extração e raciocínio]
        EMB[Embeddings - similaridade semântica]
    end

    subgraph Dados
        PG[(PostgreSQL + pgvector)]
        BLOB[(Object Storage - documentos)]
    end

    subgraph Externo
        PNCP[PNCP API de Consulta]
    end

    WEB -->|HTTPS/JWT| API
    API --> AUTH
    API --> ATESTADOS
    API --> EDITAIS
    API --> ANALISE
    API --> MATRIZ
    API --> PRAZOS
    API --> KPI

    ATESTADOS --> PG
    ATESTADOS --> BLOB
    EDITAIS --> PG
    EDITAIS --> QUEUE
    QUEUE -->|job de sincronização| PNCP
    PNCP -->|contratações/editais| EDITAIS

    ANALISE --> QUEUE
    QUEUE -->|job de análise| LLM
    QUEUE --> EMB
    LLM --> ANALISE
    EMB --> PG
    ANALISE --> MATRIZ
    MATRIZ --> PG

    PRAZOS --> PG
    KPI --> PG
```

## 4. Modelo de dados

```mermaid
erDiagram
    EMPRESA ||--o{ USUARIO : possui
    EMPRESA ||--o{ ATESTADO : possui
    USUARIO }o--o{ EDITAL : acompanha

    ATESTADO ||--o{ ATESTADO_TAG : classificado_por
    TAG ||--o{ ATESTADO_TAG : usada_em

    EDITAL ||--o{ REQUISITO_EDITAL : possui
    EDITAL ||--|| CRONOGRAMA : possui
    EDITAL ||--|| ANALISE_ADERENCIA : gera

    REQUISITO_EDITAL ||--o{ MATRIZ_COMPROVACAO : avaliado_em
    ATESTADO ||--o{ MATRIZ_COMPROVACAO : evidencia

    ANALISE_ADERENCIA ||--o{ REQUISITO_EDITAL : consolida

    EMPRESA {
        uuid id PK
        string razao_social
        string cnpj
    }
    USUARIO {
        uuid id PK
        uuid empresa_id FK
        string nome
        string email
        string perfil
    }
    ATESTADO {
        uuid id PK
        uuid empresa_id FK
        string numero_cat
        string orgao_contratante
        string objeto
        string contratada
        date data_emissao
        string status
        string arquivo_url
    }
    TAG {
        uuid id PK
        string nome
    }
    ATESTADO_TAG {
        uuid atestado_id FK
        uuid tag_id FK
    }
    EDITAL {
        uuid id PK
        string numero_controle_pncp
        string orgao
        string modalidade
        string objeto
        text requisitos_texto
        datetime data_publicacao
        datetime abertura_proposta
        datetime encerramento_proposta
        string fonte
        string status
    }
    REQUISITO_EDITAL {
        uuid id PK
        uuid edital_id FK
        string descricao
        string categoria
        boolean obrigatorio
    }
    MATRIZ_COMPROVACAO {
        uuid id PK
        uuid requisito_id FK
        uuid atestado_id FK
        string nivel_atendimento
        text evidencia
        text lacuna
        text acao_recomendada
    }
    ANALISE_ADERENCIA {
        uuid id PK
        uuid edital_id FK
        decimal score_percentual
        string recomendacao
        text justificativa
        datetime gerado_em
    }
    CRONOGRAMA {
        uuid id PK
        uuid edital_id FK
        datetime publicacao
        datetime pedidos_esclarecimento
        datetime impugnacao
        datetime inicio_propostas
        datetime fim_propostas
        datetime sessao_publica
    }
```

## 5. Contratos de API (REST interna)

| Método | Endpoint | Descrição | Autorização |
| --- | --- | --- | --- |
| POST | `/auth/login` | Autenticação e emissão de JWT | Público |
| GET/POST | `/atestados` | Listar / cadastrar CAT (metadados + upload de documento) | Analista+ |
| GET/PATCH/DELETE | `/atestados/{id}` | Detalhe, atualização e exclusão de atestado | Gestor Técnico |
| GET/POST | `/editais` | Listar editais monitorados / cadastrar manualmente | Analista+ |
| POST | `/editais/importar-pncp` | Disparar importação de edital(is) a partir de filtros do PNCP (UF, palavra‑chave, modalidade, status) | Gestor Técnico |
| GET | `/editais/{id}` | Detalhe do edital, incluindo requisitos extraídos | Analista+ |
| POST | `/editais/{id}/analisar` | Disparar (assíncrono) o motor de aderência para o edital | Analista+ |
| GET | `/editais/{id}/analise` | Consultar Score, recomendação e status do processamento | Analista+ |
| GET | `/editais/{id}/matriz` | Consultar Matriz de Comprovação Técnica | Analista+ |
| GET | `/editais/{id}/cronograma` | Consultar prazos e contagem regressiva | Todos |
| GET | `/kpis/resumo` | Indicadores gerenciais (atestados, editais, faixas de aderência, propostas em aberto) | Todos |
| GET | `/tags` | Listar taxonomia de tags técnicas usadas nos atestados | Todos |

### Integração externa — PNCP (Consulta)

- Base pública: `https://pncp.gov.br/api/consulta` (Swagger: `/swagger-ui/index.html?configUrl=/pncp-api/v3/api-docs/swagger-config`); Dados Abertos: portal `gov.br/pncp`.
- Uso previsto: consulta de contratações/editais publicados (por período, UF, modalidade, palavra‑chave) e de contratações com período de recebimento de proposta em aberto — equivalente à busca feita hoje manualmente em `pncp.gov.br/app/editais`.
- Sem autenticação para consulta pública; **camada anti-corrupção** (`PncpClient`) isola o formato de resposta do PNCP do modelo de domínio interno (`Edital`, `RequisitoEdital`), permitindo trocar/versionar a integração sem impactar o restante do sistema.
- Job agendado (BullMQ + cron) sincroniza editais por critérios de interesse da empresa (ex.: `objeto contém "saneamento" OR "rodovia"`, `status = recebendo proposta`) e enfileira a extração de requisitos.

## 6. Estrutura de pastas proposta

```
licit_ia_dash/
├── apps/
│   ├── web/                 # Frontend React (Vite)
│   │   ├── src/
│   │   │   ├── pages/       # Dashboard, Atestados, Editais, Análise, Matriz, Prazos
│   │   │   ├── components/
│   │   │   ├── hooks/
│   │   │   └── lib/api.ts
│   │   └── ...
│   └── api/                 # Backend NestJS
│       ├── src/
│       │   ├── auth/
│       │   ├── atestados/
│       │   ├── editais/
│       │   ├── integrations/pncp/
│       │   ├── analise-aderencia/   # motor de IA (LLM + embeddings)
│       │   ├── matriz-comprovacao/
│       │   ├── prazos/
│       │   ├── kpis/
│       │   └── shared/
│       └── test/
├── packages/
│   └── shared-types/         # DTOs/tipos compartilhados web ⇄ api
├── infra/
│   ├── docker/
│   └── ci-cd/
└── 00_docs/                  # documentação de produto/arquitetura (este diretório)
```

## 7. Decisões de arquitetura (ADRs)

### ADR-01 — Separação em módulos NestJS por domínio, não microsserviços

**Contexto:** o sistema tem múltiplos domínios (atestados, editais, análise, prazos) mas volume/equipe inicial não justificam a complexidade operacional de microsserviços.
**Decisão:** monólito modular (NestJS) com fronteiras claras por módulo, permitindo extração futura para serviços independentes se necessário (ex.: motor de IA isolado por custo/escala).
**Consequência:** menor custo operacional inicial; risco de acoplamento mitigado por módulos com interfaces bem definidas e fila assíncrona entre eles.

### ADR-02 — PNCP como fonte de editais via camada anti-corrupção

**Contexto:** a demonstração atual não consulta o PNCP em tempo real; o objetivo do produto real é eliminar a digitação manual de editais.
**Decisão:** adotar a API pública de Consulta do PNCP como fonte primária de editais, acessada por um client dedicado (`PncpClient`) que traduz a resposta externa para o modelo de domínio interno.
**Consequência:** dependência de disponibilidade/formato de uma API de terceiro (governo); mitigação via cache local, sincronização assíncrona (não bloqueante) e cadastro manual mantido como fallback.

### ADR-03 — Motor de aderência híbrido (embeddings + LLM)

**Contexto:** a Matriz de Comprovação Técnica exige tanto similaridade semântica (requisito ↔ evidência) quanto justificativa textual compreensível para o usuário (ex.: "atende parcialmente porque...").
**Decisão:** usar embeddings + `pgvector` para o ranqueamento inicial de evidências candidatas e um LLM para consolidar o percentual de aderência, a recomendação e a justificativa/ação recomendada.
**Consequência:** custo de chamadas a LLM por edital analisado; mitigação com cache de análises, reprocessamento sob demanda e limites de tamanho de contexto por requisito (não pelo edital inteiro).

### ADR-04 — Documentos em object storage, não no banco relacional

**Contexto:** CATs, atestados e editais são frequentemente PDFs grandes.
**Decisão:** armazenar apenas metadados e URL assinada no PostgreSQL; o binário fica em object storage compatível S3.
**Consequência:** menor custo/latência do banco; necessidade de gerenciar expiração/renovação de URLs assinadas.

### ADR-05 — Render como alvo de deploy para Piloto/Homologação

**Contexto:** o workspace já tem um servidor MCP Render conectado ([DEC-001](./projeto/decisoes.md)); `pgvector` é suportado nativamente pelo Render Postgres, e o modelo de LLM é configurável via variável de ambiente (ADR-03), permitindo usar uma chave de API de modelo mais barato sem alterar código.
**Decisão:** usar um Project dedicado no Render (`licit-ia-dash`), com Environments `homologacao`/`producao`, para o Piloto e para uma primeira versão de Produção, mantendo Azure como alternativa caso surjam requisitos de região Brasil, HA de banco com custo fechado ou integração com outros workloads Azure da empresa. Plano completo em [deploy-render.md](./projeto/deploy-render.md).
**Consequência:** custo operacional menor que o cenário Azure equivalente (ver comparação em deploy-render.md); dependência de um provedor externo de object storage (Render não oferece nativamente) e ausência de região no Brasil (latência).

## 8. Requisitos não funcionais atendidos

| RNF | Como é atendido |
| --- | --- |
| Segurança | JWT + RBAC por perfil; segredos apenas via variável de ambiente (ver seção 9); URLs assinadas para documentos sensíveis. |
| Auditabilidade | Matriz de Comprovação Técnica versiona evidência/lacuna/ação por requisito; histórico de análises armazenado (não sobrescreve). |
| Desempenho | Processamento de análise (IA) é assíncrono via fila; frontend consulta status sem bloquear a UI. |
| Escalabilidade | Módulos independentes permitem extrair o motor de IA para serviço próprio caso o volume de editais cresça. |
| Disponibilidade de dados externos | Fallback de cadastro manual de edital caso o PNCP esteja indisponível ou o edital não esteja lá indexado. |
| Manutenibilidade | Camada anti-corrupção isola mudanças de contrato do PNCP; DTOs compartilhados entre front/back via `packages/shared-types`. |

## 9. Integrações de desenvolvimento (MCP)

- MCP client no workspace via arquivo `.vscode/mcp.json`.
- Servidores MCP externos conectados por `stdio`:
  - GitHub (`@modelcontextprotocol/server-github`)
  - Render (`@niyogi/render-mcp`)
  - Playwright (`@playwright/mcp`)
  - Figma (`figma-developer-mcp`)

### Segurança

- Segredos somente por variável de ambiente.
- Nenhuma chave de API salva em arquivo versionado.
- Credenciais mínimas por provedor (princípio do menor privilégio).

### ADR-06 — MVP em infraestrutura gratuita (substitui parcialmente ADR-01, 03, 04 e 05 no MVP)

**Contexto:** o MVP precisa rodar 100% em camadas gratuitas (Render free + GitHub Pages) e ficar utilizável sem operação manual. Render free tem disco efêmero, dorme após 15 min e o Postgres gratuito do Render expira em 30 dias; não há Redis gratuito persistente.
**Decisão:**
- Backend **FastAPI (Python 3.12)** em vez de NestJS — melhor ecossistema para PDF (pypdfium2) e menor consumo de memória no plano free (512 MB).
- Banco **Supabase Postgres (sa-east-1)**, schema `licit` acessado por role dedicada `licit_app` via pooler (IPv4); o schema não é exposto pela API REST do Supabase.
- PDFs dos atestados guardados em `bytea` no próprio Postgres (CATs < 1 MB); editais não são guardados, só os trechos de texto analisados.
- **Sem Redis/BullMQ:** fila na tabela `jobs` do próprio PostgreSQL ([DEC-008](./projeto/decisoes.md)) + tabela `sync_runs`; agendamento por **GitHub Actions** (busca diária 07:00 BRT e keep-alive em horário comercial).
- **Sem pgvector:** pré-filtro léxico (cobertura ponderada por IDF entre objeto do edital e acervo) e IA apenas nos melhores candidatos.
- IA **DeepSeek `deepseek-flash`** (V4.1 Flash, JSON mode + visão): lê CATs escaneadas renderizando as páginas como imagem; extrai requisitos e monta a matriz. Score calculado no backend (média ponderada; lacuna obrigatória limita a 69%).
- Autenticação de **usuário único** (hash bcrypt + JWT em variáveis de ambiente), sem RBAC no MVP.
**Consequência:** custo fixo zero e custo variável de centavos por análise; primeira visita do dia pode levar ~1 min (cold start); a evolução para a arquitetura alvo (seções 2–5) continua possível porque o domínio (atestados, editais, requisitos, matriz) é o mesmo.

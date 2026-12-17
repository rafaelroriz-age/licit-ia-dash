# Orçamento de Custos Operacionais — Painel Match Licitações IA

> Base: [arquitetura.md](../arquitetura.md) (stack tecnológica, seção 2) e [decisoes.md](./decisoes.md) (DEC-002).
> Este orçamento cobre **custos de operação (OPEX)** — infraestrutura em nuvem, serviços gerenciados e APIs de IA. Não inclui custos de desenvolvimento (CAPEX), licenças de ferramentas internas de time ou folha de pagamento.

## 1. Premissas de dimensionamento

Como ainda não há dados reais de uso, o orçamento assume dois cenários. **Ajuste as premissas abaixo conforme o volume real da empresa antes de aprovar o orçamento final.**

| Premissa | Piloto / Homologação | Produção |
| --- | --- | --- |
| Usuários ativos | 10–15 (equipe técnica + jurídico) | 30–50 |
| Ambientes | 1 (homolog = staging único) | 2 (homologação + produção) |
| Editais importados do PNCP/mês | até 60 | 150–300 |
| Análises de aderência (IA) por mês | até 30 | 80–150 |
| Volume de documentos (CATs/editais) | < 5 GB | 20–50 GB/ano (crescente) |
| Modelo de LLM padrão | GPT-4o-mini (ou equivalente custo-baixo) | Mix GPT-4o-mini (padrão) + GPT-4o (casos complexos) |
| Região sugerida | Brazil South (Azure) ou equivalente | Brazil South (Azure) ou equivalente |

Câmbio de referência usado nas estimativas em R$: **USD 1 ≈ R$ 5,50** (ajustar pela cotação vigente na data da aprovação).

## 2. Estimativa de custo mensal por componente

### 2.1 Cenário Piloto / Homologação

| Componente | Serviço sugerido | Custo mensal (USD) | Custo mensal (R$) | Observação |
| --- | --- | --- | --- | --- |
| Frontend (React/Vite) | Azure Static Web Apps (Free/Standard) ou Vercel Hobby | 0–10 | 0–55 | Free tier costuma cobrir tráfego de piloto interno. |
| Backend (NestJS) | Azure App Service B1 ou Container Apps (min. instâncias) | 25–55 | 140–300 | Escala sob demanda; pode dormir fora do horário comercial em homolog. |
| PostgreSQL 16 + pgvector | Azure DB for PostgreSQL Flexible Server (Burstable B1ms) | 25–35 | 140–195 | Inclui backup padrão de 7 dias. |
| Redis (BullMQ) | Azure Cache for Redis (Basic C0, 250MB) | 16–24 | 90–130 | Suficiente para fila de sincronização PNCP + jobs de análise. |
| Object Storage (documentos) | Azure Blob Storage (Hot tier, < 5GB) | 3–7 | 15–40 | Custo dominado por nº de operações (upload/URL assinada), não por GB. |
| LLM — extração + análise | Azure OpenAI / OpenAI (GPT-4o-mini) | 8–18 | 45–100 | ~30 análises/mês, contexto por requisito (não edital inteiro) — ver ADR-03. |
| Embeddings | text-embedding-3-small (ou equivalente) | 1–3 | 5–15 | Baixo custo por token; maior volume vem do reprocessamento do acervo. |
| Observabilidade (logs/métricas) | Azure Monitor / App Insights (tier básico) | 0–9 | 0–50 | Free tier de App Insights costuma cobrir piloto. |
| CI/CD | GitHub Actions (tier gratuito) | 0 | 0 | 2.000 min/mês grátis geralmente suficiente para 1 ambiente. |
| Domínio + certificado | Registro.br/DNS + SSL gerenciado | ~1 | ~5 | Certificado gratuito (Let's Encrypt/gerenciado pela plataforma). |
| **Total estimado** | | **~79–162** | **~440–890** | Ordem de grandeza para aprovação de piloto. |

### 2.2 Cenário Produção

| Componente | Serviço sugerido | Custo mensal (USD) | Custo mensal (R$) | Observação |
| --- | --- | --- | --- | --- |
| Frontend (React/Vite) | Azure Static Web Apps Standard / CDN | 10–27 | 55–150 | CDN reduz latência para usuários fora da região primária. |
| Backend (NestJS) | App Service S1 ou Container Apps com autoscale (2+ instâncias) | 90–220 | 500–1.200 | 2 ambientes (homolog reduzido + produção dimensionada). |
| PostgreSQL 16 + pgvector | Flexible Server General Purpose (2 vCore/8GB) + backup estendido | 110–200 | 600–1.100 | Retenção de backup maior por requisito de auditabilidade (seção 8 da arquitetura). |
| Redis (BullMQ) | Cache for Redis Standard C1 (1GB, réplica) | 45–75 | 250–410 | Alta disponibilidade para não perder jobs de sincronização/análise. |
| Object Storage (documentos) | Blob Storage (20–50GB + egress) | 11–27 | 60–150 | Cresce com o volume de atestados/editais anexados. |
| LLM — extração + análise | Mix GPT-4o-mini (padrão) + GPT-4o (casos complexos) | 70–220 | 400–1.200 | Maior variável do orçamento; depende do nº real de análises/mês. |
| Embeddings | text-embedding-3-small | 5–15 | 30–80 | Escala com tamanho do acervo técnico e nº de editais. |
| Observabilidade (logs/métricas/alertas) | App Insights + alertas | 15–36 | 80–200 | Alertas de falha de job (sincronização PNCP, fila de análise). |
| Backup adicional / DR | Snapshot cross-region (opcional) | 9–27 | 50–150 | Opcional; recomendado se o acervo técnico for crítico para continuidade de negócio. |
| CI/CD | GitHub Actions (minutos extras, se necessário) | 0–18 | 0–100 | Só se ultrapassar o tier gratuito com múltiplos pipelines. |
| Domínio + SSL + CDN/WAF | Registro + certificado + proteção básica | 9–27 | 50–150 | WAF opcional; avaliar exposição pública da API. |
| **Total estimado** | | **~365–869** | **~2.075–4.790** | Faixa larga por depender diretamente do volume real de análises IA. |

## 3. O que mais impacta o orçamento (variáveis-chave)

1. **Volume de análises de aderência (IA)** — é o item de maior variação. Cada análise consome tokens de extração de requisitos + tokens de consolidação (Score/recomendação/justificativa). O cache de análises (ADR-03) e o reprocessamento sob demanda (em vez de reanálise automática) são a principal alavanca de economia.
2. **Escolha do modelo de LLM** — GPT-4o-mini (ou equivalente) cobre a maior parte dos casos; reservar GPT-4o (mais caro) apenas para editais com maior complexidade/valor, como fallback manual.
3. **Número de ambientes ativos 24/7** — manter homologação "dormindo" fora do horário comercial (App Service/Container Apps com scale-to-zero) reduz custo de banco/backend sem impacto em produção.
4. **Retenção de documentos e backups** — política de retenção (quantos anos de CATs/editais manter "quentes" em Blob Storage) afeta o custo de armazenamento a médio prazo.

## 4. Fora do escopo deste orçamento

- Custo de desenvolvimento (mão de obra das equipes backend/frontend/IA/DevOps) — tratado como CAPEX do projeto, não OPEX do sistema em produção.
- Licenciamento de ferramentas internas de produtividade (ex.: GitHub, Figma) já cobertas por assinaturas corporativas existentes.
- Suporte humano de operação (plantão, atendimento a usuários) — deve ser orçado separadamente pela área responsável.

## 5. Próximos passos para fechar o orçamento

1. Validar as premissas de volume (usuários, editais/mês, análises/mês) com o time de licitações.
2. Solicitar cotação formal ao provedor de nuvem escolhido (Azure) e ao provedor de LLM (Azure OpenAI/OpenAI) com os volumes validados.
3. Definir política de retenção de documentos e backups para fechar o custo de armazenamento em produção.
4. Revisar este orçamento a cada trimestre nos primeiros 6 meses de operação, ajustando pela telemetria real de uso (App Insights + relatório de consumo de LLM).

---

*Estimativas de ordem de grandeza para fins de aprovação de orçamento; valores finais dependem de cotação atualizada junto ao provedor de nuvem/IA e da cotação cambial vigente.*

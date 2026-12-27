# Status do Projeto — Painel Match Licitações IA

## Fase atual

**MVP em produção** — backend FastAPI (Render free), frontend React (GitHub Pages), banco Supabase e IA DeepSeek implantados ([DEC-005](./decisoes.md), ADR-06 em [arquitetura.md](../arquitetura.md)). Fluxo completo funcionando: upload de CATs (inclusive escaneadas) → busca diária no PNCP → pré-filtro → análise de aderência com matriz de comprovação → painel de aderentes e prazos. Instruções de uso e operação no [README](../../README.md).

## Artefatos entregues

- [arquitetura.md](../arquitetura.md) — stack, diagrama, modelo de dados, contratos de API, ADRs.
- [backlog.md](../backlog.md) — épicos e histórias com agente responsável.
- [prompts.md](../prompts.md) — prompts prontos por história.
- [decisoes.md](./decisoes.md) — DEC-001 (MCP), DEC-002 (integração PNCP), DEC-003 (orçamento OPEX), DEC-004 (Render como alvo de deploy).
- [orcamento-custos-operacionais.md](./orcamento-custos-operacionais.md) — orçamento de custos operacionais (cenários Piloto e Produção, referência Azure).
- [deploy-render.md](./deploy-render.md) — plano de deploy no Render (Project/Environments, blueprint `render.yaml`, custo específico no Render).

## Bloqueios

- Premissas de volume do orçamento (usuários, editais/mês, análises de IA/mês) ainda não validadas com o time de negócio — responsável: gestor de projeto + stakeholder de licitações.
- Escopo formal (`escopo.md`) e registro de riscos (`riscos.md`) ainda não produzidos.
- Perfis de acesso (Administrador, Gestor Técnico, Analista, Jurídico) e isolamento multiempresa do Anexo I do contrato-proposta: adiados por decisão do responsável em 27/12/2026. Operação atual com dois usuários (1 admin e 1 do cliente), sem diferença de permissões, em empresa única (ver BUS-11).

## Próximos passos (pós-MVP)

- Validar com o cliente a qualidade das análises em 10–20 editais reais e ajustar os prompts em `backend/app/prompts/`.
- Avaliar multiusuário/RBAC (Épico 1) e notificações por e-mail de novos aderentes.

## Próximos passos (planejamento original)

1. Validar premissas de volume do orçamento com o time de licitações e ajustar [orcamento-custos-operacionais.md](./orcamento-custos-operacionais.md).
2. Solicitar cotação formal ao provedor de nuvem (Azure) e ao provedor de LLM com os volumes validados.
3. Formalizar `escopo.md` (dentro/fora) e `riscos.md` do projeto.
4. Iniciar Épico 0 do backlog (fundação técnica: monorepo, banco, CI/CD) com o agente `devops`.

# Backlog — Painel Match Licitações IA

> Baseado em: [arquitetura.md](./arquitetura.md) · [Apresentação Sistema.md](../01_output-context/Apresentação%20Sistema.md) · [Painel_Match_Licitacoes_Demo_Prazos-2.md](../01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md)
> Prompts prontos para cada história: [prompts.md](./prompts.md) (ver âncora indicada na coluna "Prompt").
> Agentes referenciados correspondem aos modos/agentes configurados neste workspace (ver seletor de modo/agente do VS Code).

## Como usar este backlog

1. Cada história tem um **Agente Responsável** — invoque esse agente/modo no VS Code e cole o prompt indicado na coluna **Prompt**.
2. Histórias com dependência (coluna **Depende de**) devem ser executadas em ordem.
3. Prioridade: **P0** (fundação/bloqueante), **P1** (essencial ao MVP), **P2** (evolução pós-MVP).

---

## Épico 0 — Fundação técnica

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E0-US1 | Como time técnico, preciso do monorepo (`apps/web`, `apps/api`, `packages/shared-types`) inicializado com lint, testes e scripts de build, para começar o desenvolvimento sobre uma base padronizada. | P0 | `devops` | — | [#e0-us1](./prompts.md#e0-us1) |
| E0-US2 | Como time técnico, preciso do banco PostgreSQL com extensão `pgvector` provisionado (local via Docker Compose e ambiente de homologação), para suportar dados relacionais e busca semântica. | P0 | `devops` | E0-US1 | [#e0-us2](./prompts.md#e0-us2) |
| E0-US3 | Como time técnico, preciso de um pipeline de CI (lint + testes + build) e de Dockerfiles para `web` e `api`, para garantir qualidade contínua e viabilizar deploy. | P0 | `devops` | E0-US1 | [#e0-us3](./prompts.md#e0-us3) |
| E0-US4 | Como arquiteto, preciso validar que a estrutura de código implementada reflete o blueprint de `arquitetura.md` (módulos, camadas, contratos), para evitar divergência entre design e implementação. | P0 | `arquiteto-software` | E0-US1 | [#e0-us4](./prompts.md#e0-us4) |

## Épico 1 — Autenticação e perfis de acesso

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E1-US1 | Como usuário, quero fazer login com e-mail/senha e receber um JWT, para acessar o painel de forma segura. | P0 | `backend` | E0-US2 | [#e1-us1](./prompts.md#e1-us1) |
| E1-US2 | Como administrador, quero atribuir perfis (Administrador, Gestor Técnico, Analista, Jurídico) a usuários, para controlar o que cada um pode ver/editar. | P0 | `backend` | E1-US1 | [#e1-us2](./prompts.md#e1-us2) |
| E1-US3 | Como usuário, quero uma tela de login e um shell autenticado (menu/rotas protegidas), para navegar apenas nas áreas permitidas ao meu perfil. | P0 | `Engenheiro Frontend` | E1-US1 | [#e1-us3](./prompts.md#e1-us3) |

## Épico 2 — Cadastro do acervo técnico (Atestados/CATs)

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E2-US1 | Como analista, quero cadastrar um atestado (CAT) com metadados (órgão, objeto, contratada, data, status) e anexar o documento comprobatório, para formar o acervo técnico da empresa. | P0 | `backend` | E1-US2 | [#e2-us1](./prompts.md#e2-us1) |
| E2-US2 | Como analista, quero classificar atestados com tags técnicas (ex.: "Saneamento", "Gerenciamento de projetos"), para facilitar a busca e o cruzamento com editais. | P1 | `backend` | E2-US1 | [#e2-us2](./prompts.md#e2-us2) |
| E2-US3 | Como analista, quero uma tela de listagem em cards (como na demonstração) e um formulário de cadastro/edição de atestados, para gerenciar o acervo sem depender de planilhas. | P0 | `Engenheiro Frontend` | E2-US1 | [#e2-us3](./prompts.md#e2-us3) |
| E2-US4 | Como usuário, quero uma experiência de upload/cadastro de atestado clara (estados de carregamento, erro, sucesso) alinhada ao design do painel, para reduzir erros de preenchimento. | P1 | `Especialista UI/UX` | E2-US3 | [#e2-us4](./prompts.md#e2-us4) |

## Épico 3 — Integração com o PNCP (importação de editais)

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E3-US1 | Como sistema, preciso de um `PncpClient` (camada anti-corrupção) que consulte a API pública de Consulta do PNCP e traduza a resposta para o modelo de domínio `Edital`/`RequisitoEdital`, para não acoplar o domínio ao formato externo. | P0 | `backend` | E0-US2 | [#e3-us1](./prompts.md#e3-us1) |
| E3-US2 | Como gestor técnico, quero importar editais do PNCP por filtro (palavra-chave, UF, modalidade, status "recebendo proposta"), para substituir a digitação manual feita hoje. | P0 | `backend` | E3-US1 | [#e3-us2](./prompts.md#e3-us2) |
| E3-US3 | Como sistema, quero um job agendado (fila + cron) que sincronize periodicamente os editais de interesse, para manter a base atualizada sem ação manual constante. | P1 | `backend` | E3-US2 | [#e3-us3](./prompts.md#e3-us3) |
| E3-US4 | Como analista, quero uma tela de busca/importação de editais (com os mesmos filtros usados no Portal PNCP), para escolher o que entra no monitoramento da empresa. | P1 | `Engenheiro Frontend` | E3-US2 | [#e3-us4](./prompts.md#e3-us4) |
| E3-US5 | Como gestor técnico, quero poder cadastrar um edital manualmente quando ele não estiver disponível/indexado no PNCP, para não perder oportunidades por indisponibilidade externa. | P1 | `backend` | E3-US1 | [#e3-us5](./prompts.md#e3-us5) |

## Épico 4 — Motor de aderência técnica (IA)

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E4-US1 | Como sistema, preciso extrair os requisitos técnicos estruturados a partir do texto livre de um edital (usando LLM), para viabilizar a comparação item a item. | P0 | `Engenheiro de IA` | E3-US2 | [#e4-us1](./prompts.md#e4-us1) |
| E4-US2 | Como sistema, preciso gerar embeddings dos requisitos do edital e das evidências dos atestados, e ranquear candidatos por similaridade semântica (`pgvector`), para pré-selecionar as evidências mais relevantes antes do raciocínio do LLM. | P0 | `Engenheiro de IA` | E4-US1 | [#e4-us2](./prompts.md#e4-us2) |
| E4-US3 | Como analista, quero que o sistema gere o Índice de Aderência Técnica (Score %) e uma recomendação objetiva (apto/lacunas/consórcio), com justificativa textual, para decidir rapidamente se vale participar do certame. | P0 | `Engenheiro de IA` | E4-US2 | [#e4-us3](./prompts.md#e4-us3) |
| E4-US4 | Como sistema, quero expor o processamento da análise como job assíncrono com status consultável, para não bloquear a navegação do usuário enquanto o LLM processa. | P0 | `backend` | E4-US3 | [#e4-us4](./prompts.md#e4-us4) |
| E4-US5 | Como analista, quero uma tela que mostre o Score, a recomendação e a justificativa por edital, com estado de "processando" enquanto a análise roda, para acompanhar o resultado sem recarregar a página manualmente. | P0 | `Engenheiro Frontend` | E4-US4 | [#e4-us5](./prompts.md#e4-us5) |

## Épico 5 — Matriz de Comprovação Técnica

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E5-US1 | Como sistema, preciso persistir, para cada requisito do edital, qual(is) atestado(s) atendem, o nível de atendimento (integral/parcial/inexistente), a evidência textual, a lacuna e a ação recomendada, para dar rastreabilidade completa à análise. | P0 | `backend` | E4-US3 | [#e5-us1](./prompts.md#e5-us1) |
| E5-US2 | Como analista/jurídico, quero visualizar a Matriz de Comprovação Técnica em formato de tabela (requisito × atestados × resultado × ação), como na demonstração, para instruir a fase de habilitação com segurança. | P0 | `Engenheiro Frontend` | E5-US1 | [#e5-us2](./prompts.md#e5-us2) |
| E5-US3 | Como jurídico, quero destacar visualmente lacunas (ex.: "Experiência específica: NÃO") e ações necessárias, para priorizar rapidamente o que falta resolver antes do prazo. | P1 | `Especialista UI/UX` | E5-US2 | [#e5-us3](./prompts.md#e5-us3) |

## Épico 6 — Gestão de prazos e cronograma

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E6-US1 | Como sistema, preciso armazenar e expor o cronograma do edital (publicação, esclarecimentos, impugnação, início/fim de propostas, sessão pública), extraído do PNCP ou cadastrado manualmente, para viabilizar o acompanhamento de prazos. | P1 | `backend` | E3-US2 | [#e6-us1](./prompts.md#e6-us1) |
| E6-US2 | Como analista, quero ver contagem regressiva e classificação de prioridade (por proximidade do encerramento) por edital, para não perder prazos críticos. | P1 | `Engenheiro Frontend` | E6-US1 | [#e6-us2](./prompts.md#e6-us2) |

## Épico 7 — Dashboard e KPIs gerenciais

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E7-US1 | Como sistema, preciso expor um endpoint consolidado de KPIs (atestados cadastrados, editais monitorados, distribuição por faixa de aderência, editais em recebimento de proposta), para alimentar o painel gerencial. | P1 | `backend` | E5-US1, E6-US1 | [#e7-us1](./prompts.md#e7-us1) |
| E7-US2 | Como gestor, quero um dashboard inicial com os KPIs e atalhos para os editais mais urgentes/aderentes, para ter visão executiva do ambiente de licitações em um único lugar. | P1 | `Engenheiro Frontend` | E7-US1 | [#e7-us2](./prompts.md#e7-us2) |
| E7-US3 | Como gestor, quero que o dashboard siga uma hierarquia visual clara (KPIs → alertas de prazo → oportunidades por aderência), para tomar decisões rápidas sem poluição visual. | P2 | `Especialista UI/UX` | E7-US2 | [#e7-us3](./prompts.md#e7-us3) |

## Épico 8 — Qualidade, deploy e operação

| ID | História | Prioridade | Agente Responsável | Depende de | Prompt |
| --- | --- | --- | --- | --- | --- |
| E8-US1 | Como time técnico, quero testes automatizados (unitários + integração) cobrindo o motor de aderência e a integração com o PNCP, para evitar regressões em partes críticas do sistema. | P1 | `engenheiro-software` | E4-US4, E3-US2 | [#e8-us1](./prompts.md#e8-us1) |
| E8-US2 | Como time técnico, quero o ambiente de homologação/produção provisionado (containers, variáveis de ambiente, segredos), para publicar incrementos do sistema com segurança. | P1 | `devops` | E0-US3 | [#e8-us2](./prompts.md#e8-us2) |
| E8-US3 | Como stakeholder, quero uma checagem periódica de que a implementação continua aderente ao blueprint de arquitetura (módulos, contratos, ADRs), para sustentar decisões de longo prazo. | P2 | `arquiteto-software` | E8-US2 | [#e8-us3](./prompts.md#e8-us3) |

---

## Resumo de responsabilidade por agente

| Agente | Épicos onde atua |
| --- | --- |
| `arquiteto-software` | E0, E8 |
| `devops` | E0, E8 |
| `backend` | E1, E2, E3, E4, E5, E6, E7 |
| `Engenheiro de IA` | E4 |
| `Engenheiro Frontend` | E1, E2, E3, E4, E5, E6, E7 |
| `Especialista UI/UX` | E2, E5, E7 |
| `engenheiro-software` | E8 |

---

## Backlog operacional — revisão da busca por acervo (22/12/2026)

Prioridade P0: confiabilidade/segurança de produção. P1: qualidade da descoberta.
P2: evolução do produto. Este quadro complementa o backlog original; critérios
de aceite são propostas de implementação, não funcionalidades já entregues.

| ID | Prioridade | Tipo | História / constatação | Critério de aceite |
| --- | --- | --- | --- | --- |
| BUS-01 | P0 | Confiabilidade | **Implementado (30/12/2026).** Persistir jobs e eventos no PostgreSQL (hoje BackgroundTasks e pendência em memória dependem do processo Render). | Reiniciar durante coleta, OCR ou análise não duplica tarefas; job retoma do último checkpoint com heartbeat, lease e tentativas limitadas. |
| BUS-02 | P0 | Confiabilidade | **Implementado (30/12/2026).** Concorrência entre análises manuais e sync ainda depende de estados sem claim atômico. | Dois workers não analisam o mesmo edital simultaneamente; teste concorrente no PostgreSQL. |
| BUS-03 | P0 | Qualidade | **Implementado (já atendido pelo fluxo CAT, coberto por teste em 30/12/2026).** A IA pode usar objeto quando PDF/TR não está disponível e produzir score alto; precisa separar indicação preliminar de validação documental. | Sem evidência documental, mostrar "análise preliminar"; nunca recomendar participação como habilitação confirmada; explicitar documentos faltantes. |
| BUS-04 | P1 | IA e pesquisa | Avaliar precisão/recall do novo perfil lexical e calibrar limiar por acervo/atividade; taxonomia de engenharia não cobre todos os domínios. | Dataset anotado de editais relevantes e irrelevantes (incluindo sinônimos), report de precisão/recall e custo de IA, limiar versionado. |
| BUS-05 | P1 | Pesquisa | Paginação fixa de 2 páginas por consulta pode perder certames; termos similares podem trazer duplicatas. | Orçamento de requisições, cursor/checkpoint e cobertura por consulta/UF, com deduplicação e métricas; verificar contrato real de pesquisa PNCP. |
| BUS-06 | P1 | UX | Explicar cada pré-seleção e permitir revisar falsos positivos/negativos. | Exibir termos coincidentes, pré-score e motivo de descarte; amostra de excluídos revisável; feedback não altera resultados sem nova avaliação. |
| BUS-07 | P1 | Pesquisa | Implementar busca híbrida lexical + embeddings (pgvector), sem substituir regras explícitas do cliente. | Reranking com similaridade semântica, avaliação lado a lado e fallback lexical; sem aumento não aprovado do custo. |
| BUS-08 | P1 | Dados | Editais abertos antigos e revogados precisam de atualização oficial, mesmo sem aparecer em novas consultas. | Atualizar situação, prazos e hashes dos documentos, invalidar resultado quando objeto/TR muda e notificar cliente. |
| BUS-09 | P1 | Observabilidade | Hoje o progresso é texto/counters; falta telemetria estruturada de etapas, falhas, descartes e cobertura real. | Eventos persistidos e API com etapas, total/completados, jobs pendentes, custo, latência, contagem de falhas por fonte; dashboard de operação. |
| BUS-10 | P1 | Produto | Alertas de nova oportunidade aderente e prazo crítico. | Preferências e resumo por canal, deduplicação, opt-out, link para edital e evidência no acervo. |
| BUS-11 | P1 | Segurança | A aplicação compartilha acervo entre contas (modelo atual de empresa única). Avaliar requisito antes de atender empresas distintas. | Se multiempresa for requerido, isolamento por organização em todas as queries, arquivos, jobs e permissões; testes de acesso cruzado. |
| BUS-12 | P2 | Produto | Assistente de lacunas de habilitação por requisito e plano de evidências. | Checklist exportável com CAT, trecho, quantitativos, lacuna e prazo; aprovação humana explícita. |
| BUS-13 | P2 | Produto | Perfil de busca revisável com categorias, termos e exclusões específicos por atividade. | Usuário pré-visualiza e aprova termos técnicos, sem enviar conteúdo sensível ou identificadores ao PNCP; versionamento e auditoria. |

**Validação da entrega atual:** triagem antes de gravar novos editais, consultas
derivadas do acervo, prévia das consultas salvas, progresso por etapa, respeito à
UF/exclusões, retomada da fila após reinício, reavaliação pendente no mesmo
processo e indicação de falhas parciais. O perfil é heurístico; não representa
habilitação técnica comprovada e não garante cobertura integral do PNCP.

## Épico CAT — acervo e habilitação (23/12/2026)

| ID | Prioridade | Estado | Critério de aceite |
| --- | --- | --- | --- |
| CAT-001 | P0 | Implementado | Categorias com/sem CAT e pendente, migração aditiva idempotente sem perder PDFs. |
| CAT-002 | P0 | Implementado | Classificação explícita e filtro de lista; número CAT não basta sem confirmação. |
| CAT-003 | P0 | Implementado | Extração de exigência e citação por requisito antes do matching, desconhecido em revisão. |
| CAT-004 | P0 | Implementado | CAT obrigatória não recebe sem CAT; dispensa consulta sem CAT com fallback; validação de IDs. |
| CAT-005 | P0 | Pendente | Confirmar categorias dos documentos existentes e reanalisar editais reais com amostra rotulada. |
| CAT-006 | P1 | Pendente | Anexar CAT separada, ART e documentos correlatos; versionamento, vínculo e verificação no CREA. |
| CAT-007 | P1 | Pendente | Revisão humana das exigências extraídas, página e cláusula, correção auditada e reprocessamento. |
| CAT-008 | P1 | Pendente | Teste de qualidade OCR, casos mistos, alternativas e quantitativos; precisão/recall por categoria. |
| CAT-009 | P1 | Pendente | Checkpoints persistentes, idempotência e bloqueio de alterações concorrentes no matching. |
| CAT-010 | P2 | Pendente | Storage privado com versões, segurança por organização, se a operação exigir múltiplas empresas. |

Documentação do desenho e migração: [acervo-tecnico-cat.md](./acervo-tecnico-cat.md).

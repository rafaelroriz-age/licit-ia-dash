# Prompts por história do backlog

> Cada bloco abaixo corresponde a uma história do [backlog.md](./backlog.md). Copie o prompt, selecione o **agente/modo** indicado no VS Code e cole o texto.
> Todos os prompts assumem que o agente tem acesso a [arquitetura.md](./arquitetura.md) e ao [backlog.md](./backlog.md) no workspace.

---

### E0-US1
**Agente:** `devops`

```
Inicialize o monorepo do "Painel Match Licitações IA" conforme a estrutura de pastas definida em 00_docs/arquitetura.md (seção 6): apps/web (React + Vite + TypeScript), apps/api (NestJS + TypeScript), packages/shared-types.
Configure lint (ESLint) e formatação (Prettier) compartilhados, scripts de build/test em cada app, e um workspace manager (npm/pnpm workspaces).
Não implemente funcionalidades de negócio ainda — apenas a fundação do repositório.
```

### E0-US2
**Agente:** `devops`

```
Provisione o PostgreSQL 16 com a extensão pgvector via Docker Compose para ambiente local, e documente como habilitar o mesmo serviço em homologação.
Use como referência o modelo de dados em 00_docs/arquitetura.md (seção 4). Crie a migração inicial apenas com a extensão habilitada (sem tabelas de negócio ainda).
Documente variáveis de ambiente necessárias em um .env.example, sem valores reais.
```

### E0-US3
**Agente:** `devops`

```
Configure um pipeline de CI (lint + testes + build) para apps/web e apps/api, e crie Dockerfiles de produção para os dois.
Use 00_docs/arquitetura.md (seções 2 e 6) como referência de stack e estrutura. Não configure deploy para produção ainda — apenas build e testes automatizados a cada push/PR.
```

### E0-US4
**Agente:** `arquiteto-software`

```
Revise a implementação inicial do monorepo (apps/web, apps/api, packages/shared-types) e confirme que a estrutura de módulos, camadas e nomenclatura estão coerentes com o blueprint em 00_docs/arquitetura.md.
Aponte divergências encontradas e, se necessário, registre um ADR adicional em 00_docs/arquitetura.md justificando ajustes ao blueprint original.
```

---

### E1-US1
**Agente:** `backend`

```
Implemente o módulo de autenticação (apps/api/src/auth) descrito em 00_docs/arquitetura.md: endpoint POST /auth/login que valida e-mail/senha e retorna um JWT.
Use hashing de senha seguro (bcrypt/argon2) e armazene apenas o hash. Cubra com testes unitários o fluxo de sucesso e falha de autenticação.
```

### E1-US2
**Agente:** `backend`

```
Implemente RBAC no módulo de autenticação: perfis Administrador, Gestor Técnico, Analista, Jurídico (ver 00_docs/arquitetura.md, seção 8 - Segurança).
Adicione guard/decorator de autorização por perfil reutilizável nos demais módulos da API, e endpoint para o Administrador atribuir perfil a um usuário.
```

### E1-US3
**Agente:** `Engenheiro Frontend`

```
Implemente a tela de login e o shell autenticado do "Painel Match Licitações IA" em apps/web, consumindo POST /auth/login.
Proteja rotas conforme o perfil do usuário (Administrador, Gestor Técnico, Analista, Jurídico), ocultando/desabilitando itens de menu não permitidos.
Siga a stack definida em 00_docs/arquitetura.md (React + Vite + TypeScript + Tailwind + shadcn/ui + TanStack Query).
```

---

### E2-US1
**Agente:** `backend`

```
Implemente o módulo de Atestados/CATs (apps/api/src/atestados) conforme o modelo de dados em 00_docs/arquitetura.md (seção 4, entidade ATESTADO):
- POST /atestados (metadados + upload do documento para object storage, ver ADR-04)
- GET /atestados e GET /atestados/{id}
- PATCH e DELETE /atestados/{id}
Persista apenas metadados e URL do documento no PostgreSQL; o binário vai para o object storage configurado.
```

### E2-US2
**Agente:** `backend`

```
Adicione suporte a tags técnicas nos atestados (entidades TAG e ATESTADO_TAG em 00_docs/arquitetura.md, seção 4).
Implemente endpoints para listar tags (GET /tags) e associar/desassociar tags a um atestado existente.
```

### E2-US3
**Agente:** `Engenheiro Frontend`

```
Implemente as telas de listagem (em cards) e de cadastro/edição de atestados em apps/web, consumindo os endpoints de /atestados e /tags.
Use como referência visual o layout de cards de atestados descrito em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md (seção "Base de atestados").
```

### E2-US4
**Agente:** `Especialista UI/UX`

```
Revise e refine a experiência de cadastro/upload de atestados (fluxo implementado pelo Engenheiro Frontend), cobrindo estados de carregamento, erro de upload, validação de campos obrigatórios e confirmação de sucesso.
Baseie-se no tom visual da demonstração em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md e proponha ajustes de microcopy e hierarquia visual, sem alterar a stack tecnológica definida em 00_docs/arquitetura.md.
```

---

### E3-US1
**Agente:** `backend`

```
Implemente um PncpClient em apps/api/src/integrations/pncp seguindo o ADR-02 de 00_docs/arquitetura.md (camada anti-corrupção).
O client deve consultar a API pública de Consulta do PNCP (https://pncp.gov.br/api/consulta) e traduzir a resposta para os modelos de domínio internos Edital e RequisitoEdital (seção 4 da arquitetura).
Isole completamente o formato de resposta do PNCP dentro deste módulo; o restante do sistema não deve conhecer o formato externo.
Trate indisponibilidade/erro da API externa sem quebrar o restante da aplicação (timeout, retry com backoff, log estruturado).
```

### E3-US2
**Agente:** `backend`

```
Implemente POST /editais/importar-pncp, que recebe filtros (palavra-chave, UF, modalidade, status "recebendo proposta") e usa o PncpClient (E3-US1) para buscar e persistir editais como entidade Edital.
Evite duplicidade de editais já importados (chave de deduplicação: número de controle PNCP).
```

### E3-US3
**Agente:** `backend`

```
Implemente um job agendado (BullMQ + cron, ver 00_docs/arquitetura.md seção 2) que reexecuta periodicamente a importação de editais para os filtros de interesse salvos pela empresa, mantendo a base sincronizada sem ação manual.
Registre logs de execução (quantidade de editais novos/atualizados por execução).
```

### E3-US4
**Agente:** `Engenheiro Frontend`

```
Implemente a tela de busca/importação de editais em apps/web, com os mesmos filtros disponíveis no Portal PNCP (palavra-chave, UF, modalidade, status), consumindo POST /editais/importar-pncp.
Referência de UX: https://pncp.gov.br/app/editais (filtros de busca por palavra-chave e status).
```

### E3-US5
**Agente:** `backend`

```
Implemente POST /editais (cadastro manual) como alternativa ao E3-US2, para quando o edital não estiver disponível/indexado no PNCP.
Reutilize o mesmo modelo de domínio Edital/RequisitoEdital; o campo "fonte" deve indicar "manual" versus "pncp".
```

---

### E4-US1
**Agente:** `Engenheiro de IA`

```
Implemente o serviço de extração de requisitos técnicos (apps/api/src/analise-aderencia) que usa um LLM para transformar o texto livre de "objeto e requisitos técnicos" de um Edital em uma lista estruturada de RequisitoEdital (descrição, categoria, obrigatório/desejável).
Use como exemplo de entrada/saída esperada o edital de demonstração em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md (seção "Edital em análise" e "Resultado da aderência").
Defina o prompt/instruções do LLM de forma versionável (arquivo separado), não hardcoded inline, para permitir ajustes futuros sem redeploy de código.
```

### E4-US2
**Agente:** `Engenheiro de IA`

```
Implemente a geração de embeddings (requisitos do edital e evidências dos atestados) e o ranqueamento por similaridade semântica usando pgvector, conforme ADR-03 de 00_docs/arquitetura.md.
Para cada requisito, retorne os top-N atestados/evidências candidatos por similaridade, para servir de entrada ao passo de raciocínio do LLM (E4-US3).
```

### E4-US3
**Agente:** `Engenheiro de IA`

```
Implemente a geração do Índice de Aderência Técnica (Score %), recomendação (apto / apto com ressalvas / lacunas) e justificativa textual por edital, combinando o ranqueamento semântico (E4-US2) com raciocínio de um LLM.
Use como referência de formato de saída esperado a tabela "Requisitos e Evidências" em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md (percentuais e evidências por requisito).
Persista o resultado na entidade AnaliseAderencia (00_docs/arquitetura.md, seção 4).
```

### E4-US4
**Agente:** `backend`

```
Exponha POST /editais/{id}/analisar (dispara job assíncrono via fila) e GET /editais/{id}/analise (consulta status/resultado), integrando com o serviço de análise implementado pelo Engenheiro de IA (E4-US1 a E4-US3).
O status deve refletir: pendente, processando, concluído, erro.
```

### E4-US5
**Agente:** `Engenheiro Frontend`

```
Implemente a tela de análise de aderência de um edital em apps/web: exibir Score, recomendação e justificativa, com polling/estado de "processando" enquanto o job assíncrono (E4-US4) não conclui.
Siga o layout de referência em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md (seção "Resultado da aderência").
```

---

### E5-US1
**Agente:** `backend`

```
Implemente o módulo de Matriz de Comprovação Técnica (apps/api/src/matriz-comprovacao), persistindo para cada requisito do edital: atestado(s) relacionados, nível de atendimento (integral/parcial/inexistente), evidência, lacuna e ação recomendada (entidade MatrizComprovacao em 00_docs/arquitetura.md, seção 4).
Popule esses dados a partir do resultado da análise de aderência (E4-US3). Exponha GET /editais/{id}/matriz.
```

### E5-US2
**Agente:** `Engenheiro Frontend`

```
Implemente a tela da Matriz de Comprovação Técnica (tabela requisito × atestados × resultado × ação necessária) consumindo GET /editais/{id}/matriz.
Use como referência exata de layout a tabela "Matriz de comprovação técnica" em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md.
```

### E5-US3
**Agente:** `Especialista UI/UX`

```
Refine visualmente a tela da Matriz de Comprovação Técnica (implementada em E5-US2), destacando lacunas (ex.: "NÃO atende") com cor/ícone de alerta e priorizando visualmente as ações recomendadas mais urgentes.
Não altere a estrutura de dados nem os endpoints; foque em hierarquia visual, cor e legibilidade.
```

---

### E6-US1
**Agente:** `backend`

```
Implemente o módulo de Prazos (apps/api/src/prazos), persistindo o cronograma do edital (publicação, pedidos de esclarecimento, impugnação, início/fim de propostas, sessão pública — entidade Cronograma em 00_docs/arquitetura.md, seção 4).
Extraia esses dados automaticamente ao importar um edital do PNCP (E3-US2); permita edição manual quando o edital for cadastrado manualmente (E3-US5).
Exponha GET /editais/{id}/cronograma.
```

### E6-US2
**Agente:** `Engenheiro Frontend`

```
Implemente a visualização de cronograma/prazos de um edital em apps/web, com contagem regressiva e classificação de prioridade por proximidade do encerramento, consumindo GET /editais/{id}/cronograma.
Use como referência a tabela "Cronograma" em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md.
```

---

### E7-US1
**Agente:** `backend`

```
Implemente GET /kpis/resumo (apps/api/src/kpis), consolidando: quantidade de atestados cadastrados, editais monitorados, distribuição de editais por faixa de aderência (alta/ressalvas/baixa) e quantidade de editais em "recebendo proposta".
Use como referência os indicadores da seção "Indicadores (KPIs)" em 01_output-context/Painel_Match_Licitacoes_Demo_Prazos-2.md.
```

### E7-US2
**Agente:** `Engenheiro Frontend`

```
Implemente a tela de Dashboard inicial em apps/web, exibindo os KPIs de GET /kpis/resumo e atalhos para os editais mais urgentes (por prazo) e mais aderentes (por Score), reaproveitando as telas de E4-US5 e E6-US2.
```

### E7-US3
**Agente:** `Especialista UI/UX`

```
Revise a hierarquia visual do Dashboard (implementado em E7-US2): KPIs em destaque no topo, seguidos de alertas de prazo e depois oportunidades por aderência.
Proponha ajustes de layout/espaçamento para reduzir poluição visual, mantendo a stack e os componentes já definidos em 00_docs/arquitetura.md.
```

---

### E8-US1
**Agente:** `engenheiro-software`

```
Escreva testes automatizados (unitários e de integração) cobrindo:
- PncpClient (E3-US1) e o fluxo de importação de editais (E3-US2), incluindo cenários de erro/indisponibilidade da API externa;
- o fluxo assíncrono de análise de aderência (E4-US4), incluindo os estados pendente/processando/concluído/erro.
Priorize casos de borda mencionados nos ADRs de 00_docs/arquitetura.md (ex.: indisponibilidade do PNCP, custo/latência de chamadas ao LLM).
```

### E8-US2
**Agente:** `devops`

```
Provisione o ambiente de homologação/produção (containers de apps/web e apps/api, banco PostgreSQL com pgvector, Redis, object storage), com gestão de segredos via variável de ambiente (nunca versionados).
Documente o processo de deploy e rollback.
```

### E8-US3
**Agente:** `arquiteto-software`

```
Revise a implementação atual do sistema frente ao blueprint em 00_docs/arquitetura.md: módulos implementados, contratos de API, modelo de dados e ADRs.
Liste divergências relevantes e, quando necessário, atualize a arquitetura ou registre uma nova decisão em 00_docs/projeto/decisoes.md.
```

# Decisoes de Projeto

## DEC-001 - Padrao inicial para conexao de servidores MCP externos

### Contexto

O projeto precisa usar servidores MCP para quatro integracoes imediatas:

- GitHub
- Render
- Playwright
- Figma

Ainda nao havia documentacao de arquitetura/decisao no repositorio.

### Alternativas avaliadas

1. Configurar MCP por usuario em ambiente local, sem versionar no projeto.
2. Versionar um arquivo de referencia com os servidores MCP e variaveis de ambiente.

### Decisao

Adotar a alternativa 2:

- Versionar `.vscode/mcp.json` com os quatro servidores MCP.
- Ler credenciais apenas de variaveis de ambiente.
- Manter `.env.example` com placeholders sem valores reais.

### Consequencias

- Beneficio: onboarding mais rapido e padrao unico para o time.
- Risco: dependencia de pacotes de terceiros MCP.
- Mitigacao: configuracao reversivel (remocao/desabilitacao de servidor no `mcp.json`).

### Dados enviados a terceiros

- GitHub MCP: metadados e conteudo de repositorios/PRs/issues conforme uso de ferramentas.
- Render MCP: dados de servicos/deploy via API Render.
- Playwright MCP: navegacao e snapshots de paginas durante automacao.
- Figma MCP: metadados de arquivos/componentes Figma consultados.

Obs.: somente dados estritamente necessarios por operacao.

## DEC-002 - Arquitetura do produto e integracao com o PNCP

### Contexto

O produto (Painel Match Licitacoes IA) evolui do modo demonstracao — dados de edital digitados manualmente, sem consulta ao PNCP em tempo real — para um sistema que precisa buscar editais reais.
Fontes oficiais disponiveis: Portal Nacional de Contratacoes Publicas (busca `pncp.gov.br/app/editais`), API publica de Consulta (`pncp.gov.br/api/consulta`, Swagger em `/swagger-ui/index.html?configUrl=/pncp-api/v3/api-docs/swagger-config`) e pagina de Dados Abertos do PNCP.

### Alternativas avaliadas

1. Manter cadastro manual de editais (modo demonstracao) e nao integrar com fonte externa.
2. Integrar com a API publica de Consulta do PNCP via camada anti-corrupcao dedicada, mantendo cadastro manual como fallback.
3. Depender de scraping do portal web do PNCP em vez da API oficial.

### Decisao

Adotar a alternativa 2. Detalhes tecnicos completos (stack, modulos, modelo de dados, contratos de API e ADRs) estao documentados em [arquitetura.md](../arquitetura.md).

### Consequencias

- Beneficio: elimina digitacao manual de editais e mantem rastreabilidade de qual edital veio de qual fonte (`manual` vs `pncp`).
- Risco: dependencia de disponibilidade/formato de API de terceiro (governo).
- Mitigacao: `PncpClient` isola o formato externo do dominio interno (ADR-02 em arquitetura.md); cadastro manual permanece disponivel como fallback.

### Dados enviados a terceiros

- PNCP API de Consulta: apenas parametros de busca (palavra-chave, UF, modalidade, status); API publica, sem autenticacao, sem envio de dados da empresa.
- Motor de IA (LLM/embeddings): texto de editais e trechos de atestados sao enviados ao provedor de IA configurado para extracao de requisitos e calculo de aderencia — ver ADR-03 em arquitetura.md.

### Backlog e execucao

Backlog detalhado por epico/historia, com agente responsavel e prompt pronto de execucao, em [backlog.md](../backlog.md) e [prompts.md](../prompts.md).

## DEC-003 - Orcamento de custos operacionais (OPEX) do sistema

### Contexto

Antes de aprovar a evolucao do MVP para producao, o projeto precisa de uma estimativa de custo recorrente de infraestrutura/APIs de IA, alinhada ao stack definido em [arquitetura.md](../arquitetura.md).

### Alternativas avaliadas

1. Nao orcar custos ate a implementacao estar concluida (decisao tardia, risco de surpresa de custo).
2. Produzir orcamento de ordem de grandeza agora, com premissas explicitas de volume, revisado apos telemetria real.

### Decisao

Adotar a alternativa 2. Orcamento completo (por cenario Piloto/Homologacao e Producao, por componente de custo) em [orcamento-custos-operacionais.md](./orcamento-custos-operacionais.md).

### Consequencias

- Beneficio: viabiliza aprovacao de budget e comparacao de provedores antes do go-live.
- Risco: premissas de volume (usuarios, editais/mes, analises de IA/mes) ainda nao validadas com o time de negocio; maior variavel de custo e o volume de analises de aderencia via LLM.
- Mitigacao: revisar o orcamento trimestralmente nos primeiros 6 meses de operacao, com base em consumo real (App Insights + relatorio de uso de LLM).

### Dados enviados a terceiros

- Nenhum dado novo; orcamento e um artefato de planejamento, sem chamada a servicos externos.

## DEC-004 - Render como alvo de deploy para Piloto/Producao (ADR-05)

### Contexto

O workspace ja tem um servidor MCP Render conectado (DEC-001). Confirmado na documentacao oficial do Render (consultada nesta sessao) que o Render Postgres suporta `pgvector` nativamente e que o modelo de Project/Environments cobre o cenario de homologacao + producao sem custo de assinatura no piloto (workspace Hobby).

### Alternativas avaliadas

1. Usar exclusivamente Azure (conforme orcamento-custos-operacionais.md) como alvo de deploy.
2. Usar o Render, ja integrado ao workspace via MCP, como alvo de deploy do Piloto/Homologacao e avaliar para Producao.

### Decisao

Adotar a alternativa 2 para o Piloto (baixo custo, setup rapido) e manter Azure como alternativa para Producao caso surjam requisitos de regiao Brasil, HA de banco com custo fechado ou integracao com outros workloads Azure da empresa. Plano tecnico completo (mapeamento de servicos, blueprint `render.yaml`, estimativa de custo) em [deploy-render.md](./deploy-render.md) e ADR-05 em arquitetura.md.

### Consequencias

- Beneficio: custo operacional estimado menor que o cenario Azure equivalente; reaproveita integracao MCP ja configurada.
- Risco: Render nao possui regiao no Brasil (latencia) nem object storage nativo (exige fornecedor externo, ex.: Cloudflare R2); autoscaling/HA exigem workspace Pro.
- Mitigacao: decisao final de Producao so apos validar volume real de uso (mesmo proximo passo do orcamento OPEX); object storage compativel S3 ja previsto na arquitetura (ADR-04), trocar de provedor nao exige mudanca de codigo.

### Dados enviados a terceiros

- Render: codigo-fonte (via deploy), variaveis de ambiente/segredos (chave de API de LLM, credenciais de banco) armazenados no proprio Render.
- Nenhuma mudanca nos dados ja enviados a PNCP ou ao provedor de LLM (ver DEC-002).

## DEC-005 - MVP gratuito: FastAPI no Render free, Supabase, GitHub Pages e DeepSeek

### Contexto

O cliente precisa parar de abrir licitação por licitação no PNCP: o sistema deve ler os PDFs dos atestados, buscar sozinho os editais abertos e entregar só o que o acervo atende. Restrição: infraestrutura gratuita e sistema pronto para uso sem nova iteração.

### Alternativas avaliadas

1. Implementar a arquitetura-alvo (NestJS, Redis, pgvector, object storage) — não cabe no plano gratuito.
2. MVP simplificado (ADR-06 em arquitetura.md) com Supabase como banco persistente e GitHub Actions como agendador.

### Decisao

Adotar a alternativa 2. IA escolhida pelo usuário: DeepSeek (`deepseek-flash`). PDFs dos CATs ficam fora do git (`.gitignore`) e só existem no PC do usuário e no banco privado.

### Consequencias

- Beneficio: custo fixo zero; busca diária automática; análise com rastreabilidade (requisito × atestado × evidência).
- Risco: cold start do Render free (~1 min); instabilidade da API do PNCP; pausa do Supabase free após 7 dias sem uso.
- Mitigacao: keep-alive e busca diária via GitHub Actions mantêm API e banco ativos; retries com backoff no PNCP; importação por link e cadastro manual como alternativa.

### Dados enviados a terceiros

- DeepSeek (provedor chinês): texto/imagens das páginas dos CATs e trechos dos editais, para extração e análise. Não enviar documentos que não possam sair da empresa.
- Supabase (AWS São Paulo): banco com atestados (incluindo o PDF), editais e análises.
- Render (EUA): código e variáveis de ambiente/segredos.
- PNCP: apenas termos de busca e UFs.

## DEC-006 - Outras fontes de licitação além do PNCP

### Contexto

O cliente pediu dados de licitações de outros locais além do PNCP (27/12/2026). Pela Lei 14.133 os órgãos publicam no PNCP, mas municípios pequenos ainda publicam avisos só no diário oficial, e órgãos mantêm páginas próprias de licitações.

### Alternativas avaliadas

1. Raspar a busca de portais privados de disputa (Portal de Compras Públicas, BLL, Licitanet). Descartada: o `robots.txt` do Portal de Compras Públicas proíbe automatizar a busca e a API dele exige autenticação.
2. API aberta do Querido Diário (Open Knowledge Brasil) para diários oficiais municipais + leitura de páginas públicas cadastradas pelo usuário, respeitando `robots.txt`.

### Decisao

Adotar a alternativa 2 (`backend/app/services/fontes_externas.py`). Itens novos passam pelo mesmo pré-filtro do acervo. Aviso de diário não gasta IA na busca: fica como oportunidade preliminar até o usuário anexar o PDF do edital. Página cuja linha aponta para PDF do edital tem o documento baixado e analisado por completo. Robô identificado por User-Agent próprio, uma requisição por página por busca, sem contornar bloqueio ou captcha.

### Consequencias

- Beneficio: cobre avisos fora do PNCP e páginas que o cliente já acompanha à mão.
- Risco: aviso de diário não tem exigências de habilitação nem, às vezes, data de sessão; leitura de página é heurística e pode trazer ruído ou perder itens quando o site muda; em 27/12/2026 a API do Querido Diário recusou a conexão TLS a partir de dois ambientes de teste. Causa confirmada em 30/12/2026: a API mudou para `api.queridodiario.org.br` e o endereço antigo (`.ok.org.br`) deixou de aceitar TLS.
- Mitigacao: falha em outra fonte deixa a busca "parcial", nunca derruba o PNCP; aviso sem data sai do painel após 30 dias sem decisão; resultados de outras fontes ficam separados no filtro "Outras fontes" e só entram em "Aderentes" após análise do edital completo.

### Dados enviados a terceiros

- Querido Diário: termos técnicos de busca (derivados do acervo) e códigos IBGE dos municípios das UFs do perfil. Nenhum documento ou dado da empresa.
- Sites cadastrados: apenas requisições de leitura das páginas e PDFs públicos.

## DEC-007 - Comparar as exigências do edital/TR por natureza da capacidade técnica

Data: 27/12/2026

### Contexto

O cliente pediu (23/12) que o sistema abra o edital ou TR e compare com a capacidade técnico-operacional exigida, não apenas com o objeto. No TR de diagnóstico de manifestações patológicas da AGEHAB (130 mil caracteres), dois problemas apareceram: o recorte de 45 mil caracteres perdia o item 13.2.2 (CAT do técnico-profissional), consumido por menções a esclarecimento e sessão pública no início; e o requisito técnico-operacional (atestado acompanhado de ART, item 13.2.1.3) ficava com "CAT indeterminada", porque o TR cita CAT em outra cláusula, o que tornava a análise parcial.

### Decisao

- Recorte por prioridade: janelas em torno de termos de habilitação técnica têm peso alto; cronograma, responsável técnico e consórcio, janela curta e peso baixo. As janelas escolhidas voltam na ordem do documento.
- Dispensa de CAT validada por natureza: um requisito técnico-operacional sem CAT na citação é aceito quando a CAT do texto já pertence a um requisito técnico-profissional validado (e vice-versa). Na mesma natureza continua indeterminado.
- Atestado "registrado" ou "averbado" no CREA/CAU conta como exigência de CAT; atestado "acompanhado de ART" não conta, e gera a ação "anexar a ART de cada atestado".
- Parecer estruturado na tela do edital: (1) exigência de CAT com a cláusula, (2) pasta consultada por requisito, (3) documentos do acervo para anexar, (4) pendências e riscos, incluindo exigências que atestado não comprova (registro no conselho, vínculo, equipe mínima) e a regra de consórcio com citação literal.

### Consequencias

- Beneficio: TR com capacidade operacional por atestado e profissional por CAT deixa de cair em "análise parcial" e entra em "Aderentes" quando o acervo comprova.
- Risco: a classificação ainda depende de a IA separar os requisitos por natureza; se rotular os dois como técnico-profissional, a dispensa fica indeterminada (resultado conservador).
- Mitigacao: toda classificação exige citação literal encontrada no texto; consórcio só é considerado com citação que fale em consórcio e coerente com o valor.

## DEC-008 - Fila de trabalhos no próprio PostgreSQL

Data: 30/12/2026

### Contexto

Busca, leitura de atestados e análises rodavam na memória do processo. No Render gratuito, que dorme e reinicia, um reinício perdia o trabalho, e no deploy a versão nova marcava como erro a busca que a antiga ainda executava (BUS-01). Análise manual e busca também podiam processar o mesmo edital ao mesmo tempo (BUS-02).

### Alternativas avaliadas

1. Redis com fila dedicada (Celery, RQ): mais um serviço para pagar e operar.
2. Tabela `jobs` no PostgreSQL já existente, com duas threads no processo da API.

### Decisao

Adotar a alternativa 2 (`backend/app/services/jobs.py`). O trabalho é gravado na mesma transação do pedido. Quem executa renova uma concessão de 3 minutos; se o processo morre, ela vence e outro processo retoma, no máximo 3 vezes. O edital tem reserva própria, atômica, e o resultado só é gravado por quem ainda tem a reserva.

### Consequencias

- Beneficio: reinício não perde nem duplica trabalho; editais já validados não voltam à IA; clique repetido não paga a IA de novo.
- Risco: a retomada leva até 3 minutos, e só acontece com o servidor acordado (o keep-alive cobre das 07h às 21h). A coleta no PNCP recomeça do início, sem duplicar editais; o ponto de retomada é por edital analisado e, nos atestados, depois do OCR.
- Mitigacao: depois de 3 quedas o trabalho termina em "erro", com o motivo na tela.

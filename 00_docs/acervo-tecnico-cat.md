# ADR — gestão de acervo técnico e matching por CAT

## Entrega e contexto

O PR #3 corrigiu a busca PNCP em 23/12/2026 (merge a3d6eb1): perfil consultável,
triagem antes de gravar, progresso por etapa e recuperação de estados. Os workflows
CI, Pages e Render concluíram com sucesso; o workflow do Render verificou /api/health.
A nova entrega é independente e introduz classificação explícita de acervo e requisitos.

## Decisão de dados

Manter as tabelas existentes `atestados` (metadados JSON de atividades, número CAT,
status e texto extraído) e `atestado_arquivos` (PDF privado no PostgreSQL). Não duplicar
tabelas ou migrar documentos para Storage nesta entrega. As duas categorias lógicas
são consultáveis por índice em `atestados.categoria_acervo`:

- `acervo_tecnico_com_cat`: número de CAT preenchido e confirmação do operador após conferir o PDF.
- `acervo_tecnico_sem_cat`: operador confirmou ausência de CAT; não aceita número de CAT.
- `pendente`: estado intermediário para documentos novos, reprocessados e legados.
  Número inferido por IA não equivale a validação pelo CREA.

`requisitos.exige_cat` (boolean nullable) e `requisitos.evidencia_cat` (text) guardam
classificação e citação do edital. `editais.exige_cat` agrega: true se algum requisito exige,
false se todos identificados dispensam, null se não determinado. Exigência mista permanece
detalhada por requisito. Matriz existente conserva os IDs de atestados e evidências.

## Fluxo e controles

1. Upload mantém o PDF existente, extrai dados e sugere número de CAT. Categoria inicial pendente.
2. Operador confere documento e classifica via tela Acervo técnico > Editar.
3. Edital PNCP ou upload manual: extrair requisitos, quantitativos e CAT **sem** fornecer o acervo à IA.
4. Validar presença da citação no texto recebido. Ausência de cláusula ou ambiguidade resulta em null.
5. Agrupar requisitos: true recebe exclusivamente COM_CAT confirmado; false recebe SEM_CAT,
   com fallback COM_CAT quando não atendido; null não envia documentos ao matching.
6. Validar IDs devolvidos pelo modelo na fronteira de persistência. Documentos pendentes jamais
   comprovam. PARCIAL não é ATENDIDO. Edital parcial/indeterminado tem score limitado a 69 e não
   aparece na listagem de aderentes. Resultados legados sem classificação ficam identificados como revisão.
7. Alterar categoria/número, reler ou excluir documento invalida análises concluídas, conserva
   histórico e agenda a reavaliação (se habilitada).

O perfil de descoberta PNCP ainda utiliza atividades de atestados prontos, mesmo pendentes;
relevância comercial é diferente de comprovação de habilitação.

## Contratos

- GET /api/atestados?categoria=acervo_tecnico_com_cat (ou sem_cat/pendente)
- PATCH /api/atestados/{id}: categoria_acervo, numero_cat; 422 para inconsistências.
- GET /api/editais/{id}: exige_cat, requisitos[].exige_cat, requisitos[].evidencia_cat.
- Upload do edital utiliza o endpoint já existente; não requer chamada nova.
- Nenhuma credencial ou documento real integra os testes.

## Migração e rollback

Migração idempotente em startup (PostgreSQL com lock transacional, SQLite para testes).
Adiciona colunas e índice, sem remover ou mover arquivos. Registros legados entram como pendentes.
As classificações precisam ser confirmadas pelo cliente; resultados antigos continuam consultáveis,
mas não são tratados como habilitação atual. Primeiro revisar os atestados e depois disparar busca
ou análise manual. Em rollback de código, as novas colunas permanecem preservadas; não executar DROP.
Testar uma cópia do banco de produção antes de uma eventual migração para Storage.

## Limites e backlog

A confirmação é do operador, não verificação automática de autenticidade/registro no CREA.
A extração é heurística baseada no texto disponível; ausência de informação não é dispensa de CAT.
Não há garantia de completude do PDF/OCR ou de habilitação jurídica. Não criar regras absolutas
para alternativas de comprovação sem revisar a cláusula concreta. Pendências: anexar CAT separada
com vínculo/versão, verificação oficial de autenticidade, revisão humana de requisito e evidência,
associação de páginas, classificação em lote, avaliação de precisão e recall, fila persistente,
Storage privado e isolamento multiempresa quando requerido.

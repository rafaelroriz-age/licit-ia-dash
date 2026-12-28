export const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "http://localhost:8000";

const TOKEN_KEY = "licit_token";
const USER_KEY = "licit_usuario";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string | null) {
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }
}

export interface UsuarioLogado {
  usuario: string;
  nome: string | null;
  perfil: string;
}
export function getUsuario(): UsuarioLogado | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as UsuarioLogado) : null;
  } catch {
    return null;
  }
}
export function setUsuario(u: UsuarioLogado | null) {
  if (u) localStorage.setItem(USER_KEY, JSON.stringify(u));
  else localStorage.removeItem(USER_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: () => void = () => {};
export function setOnUnauthorized(fn: () => void) {
  onUnauthorized = fn;
}

async function parseError(r: Response): Promise<string> {
  try {
    const j = await r.json();
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    /* ignore */
  }
  return `Erro ${r.status}`;
}

export async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers = new Headers(opts.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (opts.body && !(opts.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let r: Response;
  try {
    r = await fetch(`${API_URL}/api${path}`, { ...opts, headers });
  } catch {
    throw new ApiError(0, "Servidor indisponível (pode estar acordando — tente de novo em alguns segundos)");
  }
  if (r.status === 401 && path !== "/auth/login") {
    setToken(null);
    onUnauthorized();
  }
  if (!r.ok) throw new ApiError(r.status, await parseError(r));
  if (r.status === 204) return undefined as T;
  const ct = r.headers.get("content-type") || "";
  if (ct.includes("application/json")) return (await r.json()) as T;
  return (await r.blob()) as unknown as T;
}

export const json = (body: unknown) => JSON.stringify(body);

// ------------------------------------------------------------------ tipos

export interface Atividade {
  descricao: string;
  quantidade?: number | null;
  unidade?: string | null;
}

export type CategoriaAcervo = "pendente" | "acervo_tecnico_com_cat" | "acervo_tecnico_sem_cat";

export interface Atestado {
  id: number;
  arquivo_nome: string;
  numero_cat: string | null;
  categoria_acervo: CategoriaAcervo;
  titulo: string | null;
  profissional: string | null;
  empresa_contratada: string | null;
  contratante: string | null;
  objeto: string | null;
  atividades: Atividade[];
  data_inicio: string | null;
  data_fim: string | null;
  cidade: string | null;
  uf: string | null;
  valor: number | null;
  palavras_chave: string[];
  tags: string[];
  paginas: number;
  paginas_ocr: number;
  status: "processando" | "pronto" | "erro";
  erro: string | null;
  criado_em: string;
  texto_extraido?: string | null;
}

export interface EditalResumo {
  id: number;
  numero_controle_pncp: string | null;
  fonte: "pncp" | "manual" | "diario" | "web";
  orgao_nome: string | null;
  unidade_nome: string | null;
  uf: string | null;
  municipio: string | null;
  modalidade: string | null;
  titulo: string | null;
  objeto: string | null;
  valor_estimado: number | null;
  data_publicacao: string | null;
  data_abertura_proposta: string | null;
  data_encerramento_proposta: string | null;
  cronograma?: Record<string, string | null> | null;
  link_pncp: string | null;
  pre_score: number | null;
  score: number | null;
  faixa: "alta" | "ressalvas" | "baixa" | null;
  recomendacao: string | null;
  status_analise: string;
  status_usuario: "novo" | "acompanhando" | "participar" | "descartado";
  analise_parcial: boolean;
  exige_cat: boolean | null;
  escopo_compativel: boolean | null;
  motivo_escopo: string | null;
  erro: string | null;
  analisado_em: string | null;
  palavra_chave_origem: string | null;
}

export interface MatrizItem {
  atestado_id: number;
  nivel: "ATENDE" | "PARCIAL" | "NAO";
  evidencia: string | null;
}

export interface Requisito {
  id: number;
  ordem: number;
  descricao: string;
  categoria: string | null;
  obrigatorio: boolean;
  quantitativo_exigido: string | null;
  exige_cat: boolean | null;
  evidencia_cat: string | null;
  aderencia: number;
  resultado: "ATENDIDO" | "PARCIAL" | "LACUNA";
  evidencia: string | null;
  lacuna: string | null;
  acao_recomendada: string | null;
  /** com_cat | sem_cat | sem_cat_e_com_cat (fallback) */
  pasta_consultada?: string | null;
  matriz: MatrizItem[];
}

export interface ExigenciaDocumental {
  descricao: string;
  clausula: string | null;
}

export interface EditalDetalhe extends EditalResumo {
  informacao_complementar: string | null;
  link_sistema_origem: string | null;
  cronograma: Record<string, string | null>;
  justificativa: string | null;
  risco_principal: string | null;
  documento_analisado: string | null;
  consorcio_permitido?: boolean | null;
  evidencia_consorcio?: string | null;
  outras_exigencias?: ExigenciaDocumental[];
  notas: string | null;
  requisitos: Requisito[];
  atestados: { id: number; numero_cat: string | null; titulo: string | null; arquivo_nome: string }[];
}

export interface Perfil {
  ufs: string[];
  palavras_chave_extra: string[];
  palavras_excluidas: string[];
  usar_palavras_atestados: boolean;
  score_minimo: number;
  pre_score_minimo: number;
  max_palavras_busca: number;
  max_analises_por_sync: number;
  usar_diarios: boolean;
  fontes_web: FonteWeb[];
}

export interface FonteWeb {
  nome: string;
  url: string;
  uf: string | null;
}

export interface SyncRun {
  id: number;
  origem: string;
  iniciado_em: string;
  finalizado_em: string | null;
  status: "executando" | "concluido" | "parcial" | "erro";
  etapa: string | null;
  encontrados: number;
  novos: number;
  candidatos: number;
  analisados: number;
  aderentes: number;
  log: string | null;
}

export interface Kpis {
  atestados: number;
  atestados_processando: number;
  editais_monitorados: number;
  analisados: number;
  aderentes: number;
  alta: number;
  ressalvas: number;
  baixa: number;
  recebendo_propostas: number;
  encerrando_7_dias: number;
  score_minimo: number;
  ultima_sync: SyncRun | null;
}

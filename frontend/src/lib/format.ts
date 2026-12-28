// Datas do backend/PNCP chegam sem fuso e representam horário de Brasília (UTC-3).
export function parseBR(d: string | null | undefined): Date | null {
  if (!d) return null;
  const s = /[zZ]|[+-]\d{2}:\d{2}$/.test(d) ? d : `${d.length <= 10 ? d + "T00:00:00" : d}-03:00`;
  const dt = new Date(s);
  return isNaN(dt.getTime()) ? null : dt;
}

const fmtData = new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", year: "numeric" });
const fmtDataHora = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "America/Sao_Paulo",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function data(d: string | null | undefined): string {
  const dt = parseBR(d);
  return dt ? fmtData.format(dt) : "—";
}
export function dataHora(d: string | null | undefined): string {
  const dt = parseBR(d);
  return dt ? fmtDataHora.format(dt).replace(",", "") : "—";
}

export function moeda(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function restante(d: string | null | undefined, agora = new Date()): { texto: string; dias: number | null; prioridade: "high" | "mid" | "low" | "closed" } {
  const dt = parseBR(d);
  if (!dt) return { texto: "Sem data", dias: null, prioridade: "low" };
  const ms = dt.getTime() - agora.getTime();
  if (ms <= 0) return { texto: "Encerrado", dias: 0, prioridade: "closed" };
  const dias = Math.floor(ms / 86400000);
  const horas = Math.floor((ms % 86400000) / 3600000);
  const min = Math.floor((ms % 3600000) / 60000);
  const texto = dias > 0 ? `${dias}d ${horas}h` : `${horas}h ${min}min`;
  return { texto, dias, prioridade: dias < 3 ? "high" : dias < 7 ? "mid" : "low" };
}

// Situação do período de propostas e mensagem de prioridade, como na demonstração do cliente.
export function situacaoProposta(
  inicio: string | null | undefined,
  fim: string | null | undefined,
  agora = new Date(),
): { status: string; cor: "green" | "yellow" | "red" | "neutral"; mensagem: string } {
  const ini = parseBR(inicio);
  const r = restante(fim, agora);
  if (ini && agora < ini) {
    const dias = Math.ceil((ini.getTime() - agora.getTime()) / 86400000);
    return { status: "Aguardando abertura", cor: "yellow", mensagem: `Período de propostas ainda não iniciado (abre em ${dias} dia(s))` };
  }
  if (r.prioridade === "closed") return { status: "Prazo encerrado", cor: "red", mensagem: "O prazo para apresentação da proposta terminou" };
  if (r.dias === null) return { status: "Recebendo propostas", cor: "neutral", mensagem: "Data de encerramento não informada" };
  if (r.prioridade === "high") return { status: "Recebendo propostas", cor: "red", mensagem: "PRIORIDADE MÁXIMA: concluir e enviar a proposta" };
  if (r.prioridade === "mid") return { status: "Recebendo propostas", cor: "yellow", mensagem: "Prazo curto: finalizar documentação e validações" };
  return { status: "Recebendo propostas", cor: "green", mensagem: "Prazo operacional adequado" };
}

export const FONTES: Record<string, string> = {
  pncp: "PNCP",
  manual: "Manual",
  diario: "Diário oficial",
  web: "Página web",
};

export function faixaLabel(f: string | null): string {
  return f === "alta" ? "Alta aderência" : f === "ressalvas" ? "Com ressalvas" : f === "baixa" ? "Baixa aderência" : "Não analisado";
}

export const STATUS_ANALISE: Record<string, string> = {
  pendente: "Pendente",
  aguardando: "Na fila da IA",
  analisando: "Analisando…",
  concluida: "Analisado",
  erro: "Erro na análise",
  descartado_prefiltro: "Fora do perfil",
};

export const STATUS_USUARIO: Record<string, string> = {
  novo: "Novo",
  acompanhando: "Acompanhando",
  participar: "Vou participar",
  descartado: "Descartado",
};

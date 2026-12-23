import { useEffect, useRef, useState } from "react";
import { api, type SyncRun } from "../lib/api";
import { dataHora } from "../lib/format";
import { useAsync, useInterval } from "../lib/hooks";
import { useToast } from "./Toast";

const ORIGENS: Record<string, string> = {
  manual: "manual",
  cron: "automática",
  atestado: "reavaliação do acervo",
  acervo: "reavaliação do acervo",
};

function progresso(etapa: string | null) {
  const m = /^(Validando com IA|Buscando no PNCP) (\d+) de (\d+):\s*(.*)/.exec(etapa || "");
  if (!m) return null;
  return { validando: m[1] === "Validando com IA", atual: Number(m[2]), total: Number(m[3]), descricao: m[4] };
}

export default function SyncPanel({ onFim }: { onFim?: () => void }) {
  const toast = useToast();
  const { data: runs, reload, error, loading } = useAsync(() => api<SyncRun[]>("/sync/status"), []);
  const [verLog, setVerLog] = useState(false);
  const [disparando, setDisparando] = useState(false);
  const ultimo = runs?.[0];
  const rodando = ultimo?.status === "executando";
  const prog = rodando ? progresso(ultimo?.etapa || null) : null;
  const reprocessando = ultimo?.origem === "atestado" || ultimo?.origem === "acervo";

  // Detecta também buscas automáticas iniciadas enquanto a tela está aberta.
  useInterval(() => reload(true), rodando ? 4000 : 15000);
  const anterior = useRef<string | null>(null);
  useEffect(() => {
    if (!ultimo) return;
    const chave = `${ultimo.id}:${ultimo.status}`;
    if (anterior.current && anterior.current !== chave && !rodando) onFim?.();
    anterior.current = chave;
  }, [ultimo?.id, ultimo?.status, rodando, onFim]);

  const disparar = async () => {
    setDisparando(true);
    try {
      await api<SyncRun>("/sync", { method: "POST" });
      toast("Busca solicitada. As consultas e a seleção usam seu acervo técnico.");
      await reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setDisparando(false);
    }
  };

  return (
    <div className="async-banner loading" style={{ flexDirection: "column", alignItems: "stretch" }}>
      <div className="row" style={{ flexWrap: "wrap" }}>
        {rodando && <span className="spinner" aria-hidden="true" />}
        <div style={{ flex: "1 1 240px", minWidth: 0 }} role="status" aria-live="polite">
          {loading && !ultimo && <span>Consultando status da busca…</span>}
          {!loading && !ultimo && !error && <span>Nenhuma busca feita ainda. Busque licitações pelo seu acervo técnico.</span>}
          {error && <div style={{ color: "var(--red)" }}>Não foi possível atualizar o status. Tentaremos novamente.</div>}
          {ultimo && rodando && (
            <>
              <b>{reprocessando ? "Reavaliando oportunidades pelo acervo" : "Buscando licitações pelo acervo técnico"}</b>
              <div style={{ marginTop: 6 }}>
                {prog ? (
                  <>
                    <b>{prog.validando ? "3. Validando exigências com IA" : "1. Consultando PNCP com termos do acervo"}: {prog.atual} de {prog.total}</b>
                    <div className="hint">{prog.validando ? "Editais pré-selecionados ou inseridos manualmente" : "Consulta técnica em andamento"} — {prog.descricao}</div>
                    {prog.total > 0 && <progress style={{ width: "100%", accentColor: "var(--primary)" }} aria-label={prog.validando ? "Progresso da validação" : "Progresso da coleta"} value={Math.max(0, prog.atual - 1)} max={prog.total} />}
                  </>
                ) : <div>{ultimo.etapa || "Preparando o perfil técnico dos atestados…"}</div>}
              </div>
              <div className="hint" style={{ marginTop: 4 }}>
                {ultimo.encontrados} retornados pelo PNCP · {ultimo.novos} novos compatíveis com a triagem · {ultimo.analisados} validações concluídas · {ultimo.aderentes} aderentes
              </div>
            </>
          )}
          {ultimo && !rodando && (
            <>
              <b>Última {reprocessando ? "reavaliação" : "busca"}:</b> {dataHora(ultimo.finalizado_em || ultimo.iniciado_em)} ({ORIGENS[ultimo.origem] || ultimo.origem})
              {ultimo.status === "erro" || ultimo.status === "parcial" ? (
                <div style={{ color: "var(--red)", marginTop: 4 }}>
                  <b>{ultimo.status === "parcial" ? "Concluída com falhas" : "Busca não concluída"}.</b> {ultimo.etapa}
                </div>
              ) : (
                <div style={{ marginTop: 4 }}>
                  {ultimo.encontrados} retornados pelo PNCP · {ultimo.novos} novos pré-selecionados · {ultimo.candidatos} na fila inicial · {ultimo.analisados} validados com IA · <b>{ultimo.aderentes} aderentes nesta execução</b>
                  {ultimo.candidatos > ultimo.analisados && <div className="hint">Há candidatos restantes para as próximas buscas.</div>}
                  {ultimo.candidatos === 0 && <div className="hint">Nenhum edital novo ou pendente passou para validação. Revise o perfil de busca se necessário.</div>}
                </div>
              )}
            </>
          )}
        </div>
        <button className="btn primary" onClick={disparar} disabled={rodando || disparando || loading}>
          {rodando || disparando ? "Em andamento…" : ultimo?.status === "erro" || ultimo?.status === "parcial" ? "Tentar novamente" : "Buscar no PNCP agora"}
        </button>
        {ultimo?.log && (
          <button className="btn ghost" onClick={() => setVerLog(!verLog)} aria-expanded={verLog}>
            {verLog ? "Ocultar log" : "Log"}
          </button>
        )}
      </div>
      {verLog && ultimo?.log && <pre className="log">{ultimo.log}</pre>}
    </div>
  );
}

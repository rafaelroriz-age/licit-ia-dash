import { useEffect, useRef, useState } from "react";
import { api, type SyncRun } from "../lib/api";
import { dataHora } from "../lib/format";
import { useAsync, useInterval } from "../lib/hooks";
import { useToast } from "./Toast";

const ORIGENS: Record<string, string> = {
  manual: "manual",
  cron: "automática",
  atestado: "reprocessamento do acervo",
  acervo: "reprocessamento do acervo",
};

function progresso(etapa: string | null): { atual: number; total: number; atualEdital: string } | null {
  if (!etapa) return null;
  const m = /Validando com IA (\d+) de (\d+):\s*(.*)/.exec(etapa);
  if (!m) return null;
  return { atual: Number(m[1]), total: Number(m[2]), atualEdital: m[3] || "" };
}

export default function SyncPanel({ onFim }: { onFim?: () => void }) {
  const toast = useToast();
  const { data: runs, reload } = useAsync(() => api<SyncRun[]>("/sync/status"), []);
  const [verLog, setVerLog] = useState(false);
  const ultimo = runs?.[0];
  const rodando = ultimo?.status === "executando";
  const prog = progresso(ultimo?.etapa || null);
  const reprocessandoAcervo = rodando && (ultimo?.origem === "atestado" || ultimo?.origem === "acervo");

  useInterval(
    async () => {
      await reload(true);
    },
    rodando ? 4000 : null,
  );

  const anterior = useRef(false);
  useEffect(() => {
    if (anterior.current && !rodando) onFim?.();
    anterior.current = rodando;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rodando]);

  const disparar = async () => {
    try {
      await api<SyncRun>("/sync", { method: "POST" });
      toast("Busca iniciada: o sistema vai consultar o PNCP e filtrar pelo seu acervo técnico.");
      await reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    }
  };

  return (
    <div className="async-banner loading" style={{ flexDirection: "column", alignItems: "stretch" }}>
      <div className="row">
        {rodando && <span className="spinner" aria-hidden="true" />}
        <div style={{ flex: 1 }}>
          {!ultimo && <span>Nenhuma busca feita ainda. Clique em “Buscar no PNCP agora”.</span>}
          {ultimo && rodando && (
            <span>
              {reprocessandoAcervo ? (
                <>
                  <b>Reprocessando seu acervo técnico…</b> Buscando novas licitações e revalidando as oportunidades com base nos atestados atualizados.
                </>
              ) : (
                <>
                  <b>Filtrando e validando licitações com base nos seus atestados…</b>
                </>
              )}
              {prog && (
                <div style={{ marginTop: 4 }}>
                  <b>
                    {reprocessandoAcervo ? "Revalidando" : "Validando"} exigências com IA: {prog.atual} de {prog.total}
                  </b>{" "}
                  edital(is) pré-selecionados pelo acervo
                  {prog.atualEdital ? ` — agora: ${prog.atualEdital}` : ""}
                </div>
              )}
              {!prog && ultimo.etapa && <div style={{ marginTop: 4 }}>{ultimo.etapa}</div>}
            </span>
          )}
          {ultimo && !rodando && (
            <span>
              Última {ultimo.origem === "atestado" || ultimo.origem === "acervo" ? "reavaliação do acervo" : "busca"}:{" "}
              <b>{dataHora(ultimo.finalizado_em || ultimo.iniciado_em)}</b> ({ORIGENS[ultimo.origem] || ultimo.origem}) —{" "}
              {ultimo.status === "erro" ? (
                <span style={{ color: "var(--red)" }}>{ultimo.etapa}</span>
              ) : (
                <>
                  {ultimo.encontrados} editais abertos encontrados, <b>{ultimo.candidatos} dentro do escopo do acervo</b>,{" "}
                  {ultimo.analisados} validados com IA, <b>{ultimo.aderentes} aderentes</b>
                </>
              )}
            </span>
          )}
        </div>
        <button className="btn primary" onClick={disparar} disabled={rodando}>
          {rodando ? (reprocessandoAcervo ? "Reprocessando…" : "Em andamento…") : "Buscar no PNCP agora"}
        </button>
        {ultimo?.log && (
          <button className="btn ghost" onClick={() => setVerLog(!verLog)}>
            {verLog ? "Ocultar log" : "Log"}
          </button>
        )}
      </div>
      {verLog && ultimo?.log && <pre className="log">{ultimo.log}</pre>}
    </div>
  );
}

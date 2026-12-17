import { useEffect, useRef, useState } from "react";
import { api, type SyncRun } from "../lib/api";
import { dataHora } from "../lib/format";
import { useAsync, useInterval } from "../lib/hooks";
import { useToast } from "./Toast";

export default function SyncPanel({ onFim }: { onFim?: () => void }) {
  const toast = useToast();
  const { data: runs, reload } = useAsync(() => api<SyncRun[]>("/sync/status"), []);
  const [verLog, setVerLog] = useState(false);
  const ultimo = runs?.[0];
  const rodando = ultimo?.status === "executando";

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
      toast("Busca iniciada: o sistema vai consultar o PNCP e analisar os editais compatíveis.");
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
              <b>Buscando e analisando…</b> {ultimo.etapa}
            </span>
          )}
          {ultimo && !rodando && (
            <span>
              Última busca: <b>{dataHora(ultimo.finalizado_em || ultimo.iniciado_em)}</b> ({ultimo.origem === "cron" ? "automática" : "manual"}) —{" "}
              {ultimo.status === "erro" ? (
                <span style={{ color: "var(--red)" }}>{ultimo.etapa}</span>
              ) : (
                <>
                  {ultimo.encontrados} editais abertos encontrados, {ultimo.candidatos} compatíveis, {ultimo.analisados} analisados pela IA,{" "}
                  <b>{ultimo.aderentes} aderentes</b>
                </>
              )}
            </span>
          )}
        </div>
        <button className="btn primary" onClick={disparar} disabled={rodando}>
          {rodando ? "Em andamento…" : "Buscar no PNCP agora"}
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

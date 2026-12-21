import { useEffect, useRef, useState } from "react";
import { API_URL, api } from "../lib/api";

interface StatusSupabase {
  configurado: boolean;
  status: string | null;
  ativo: boolean;
  mensagem: string;
}

export default function SupabaseBanner({ onRecovered }: { onRecovered?: () => void }) {
  const [dbOk, setDbOk] = useState<boolean | null>(null);
  const [reativando, setReativando] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const eraOk = useRef(true);

  const checar = async () => {
    try {
      const r = await fetch(`${API_URL}/api/health`);
      if (!r.ok) return;
      const j = (await r.json()) as { db?: string };
      const ok = j.db === "ok";
      setDbOk(ok);
      if (ok) {
        setReativando(false);
        setStatus(null);
        setErro(null);
        if (!eraOk.current) onRecovered?.();
        eraOk.current = true;
      } else {
        eraOk.current = false;
      }
    } catch {
      /* servidor dormindo — o banner de "acordando" cuida disso */
    }
  };

  useEffect(() => {
    checar();
    const id = setInterval(checar, reativando ? 6000 : 20000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reativando]);

  const reativar = async () => {
    setErro(null);
    setReativando(true);
    try {
      const r = await api<StatusSupabase>("/infra/supabase/reativar", { method: "POST" });
      setStatus(r.mensagem);
      if (r.ativo) setReativando(false);
    } catch (e) {
      setErro((e as Error).message);
      setReativando(false);
    }
  };

  if (dbOk !== false) return null;

  return (
    <div className="async-banner error" role="alert" style={{ marginBottom: 14 }}>
      <span style={{ flex: 1 }}>
        {reativando ? (
          <>
            <b>Reativando o banco de dados Supabase…</b> {status || "Aguarde, isso pode levar até 3 minutos."}
          </>
        ) : (
          <>
            <b>Banco de dados Supabase pausado por inatividade.</b> Clique para reativar e voltar a usar o painel.
          </>
        )}
        {erro && <div style={{ marginTop: 4 }}>{erro}</div>}
      </span>
      <button className="btn primary" onClick={reativar} disabled={reativando}>
        {reativando ? "Reativando…" : "Reativar banco de dados"}
      </button>
    </div>
  );
}

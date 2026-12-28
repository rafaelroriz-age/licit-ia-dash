import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type EditalResumo } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { dataHora, parseBR, restante } from "../lib/format";
import { Empty, ErrorBox, Loading, Panel, ScorePill } from "../components/ui";

const MARCOS: { k: string; label: string }[] = [
  { k: "esclarecimento_ate", label: "Esclarecimentos até" },
  { k: "impugnacao_ate", label: "Impugnação até" },
  { k: "sessao_publica", label: "Sessão pública" },
];

function proximoMarco(e: EditalResumo): { label: string; quando: string } | null {
  const agora = Date.now();
  const futuros = MARCOS.map((m) => ({ label: m.label, v: e.cronograma?.[m.k], t: parseBR(e.cronograma?.[m.k])?.getTime() }))
    .filter((m): m is { label: string; v: string; t: number } => !!m.v && m.t !== undefined && m.t > agora)
    .sort((a, b) => a.t - b.t);
  return futuros.length ? { label: futuros[0].label, quando: dataHora(futuros[0].v) } : null;
}

export default function Prazos() {
  const { data, error, loading, reload } = useAsync(async () => {
    const [ad, ac] = await Promise.all([api<EditalResumo[]>("/editais?filtro=aderentes"), api<EditalResumo[]>("/editais?filtro=acompanhando")]);
    const mapa = new Map<number, EditalResumo>();
    [...ac, ...ad].forEach((e) => mapa.set(e.id, e));
    return [...mapa.values()]
      .filter((e) => restante(e.data_encerramento_proposta).prioridade !== "closed")
      .sort((a, b) => (parseBR(a.data_encerramento_proposta)?.getTime() ?? 9e15) - (parseBR(b.data_encerramento_proposta)?.getTime() ?? 9e15));
  }, []);
  const [, setTick] = useState(0);
  useInterval(() => setTick((t) => t + 1), 30000);

  return (
    <Panel titulo="Calendário de propostas" sub="Licitações aderentes e as que você está acompanhando, da mais urgente para a mais distante. Vermelho: menos de 3 dias · Amarelo: menos de 7 dias.">
      {error && <ErrorBox msg={error} onRetry={() => reload()} />}
      {loading && !data ? (
        <Loading />
      ) : !data?.length ? (
        <Empty titulo="Nenhum prazo em aberto" />
      ) : (
        <div className="list">
          {data.map((e) => {
            const r = restante(e.data_encerramento_proposta);
            const marco = proximoMarco(e);
            return (
              <Link key={e.id} to={`/editais/${e.id}`} className="list-item">
                <div className={`countdown priority-${r.prioridade}`} style={{ marginTop: 0, minWidth: 150, padding: "10px 12px", flexDirection: "column", alignItems: "flex-start", gap: 2 }}>
                  <strong style={{ fontSize: 18 }}>{r.texto}</strong>
                  <span className="small">{dataHora(e.data_encerramento_proposta)}</span>
                </div>
                <div className="li-main">
                  <div className="li-title">{e.objeto || e.titulo}</div>
                  <div className="li-meta">
                    {e.orgao_nome} · {e.municipio ? `${e.municipio}/` : ""}
                    {e.uf} · início das propostas {dataHora(e.data_abertura_proposta)}
                  </div>
                  {marco && (
                    <div className="li-meta">
                      <b>Próximo marco:</b> {marco.label} {marco.quando}
                    </div>
                  )}
                </div>
                <ScorePill e={e} />
              </Link>
            );
          })}
        </div>
      )}
    </Panel>
  );
}

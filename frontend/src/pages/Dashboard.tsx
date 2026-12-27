import { Link, useNavigate } from "react-router-dom";
import { api, type EditalResumo, type Kpis } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { EditalItem, Empty, ErrorBox, Loading, Panel } from "../components/ui";
import SyncPanel from "../components/SyncPanel";
import { parseBR } from "../lib/format";

export default function Dashboard() {
  const navigate = useNavigate();
  const kpis = useAsync(() => api<Kpis>("/kpis/resumo"), []);
  const aderentes = useAsync(() => api<EditalResumo[]>("/editais?filtro=aderentes"), []);

  const recarregar = () => {
    kpis.reload(true);
    aderentes.reload(true);
  };

  const k = kpis.data;
  const emAtualizacao =
    k?.ultima_sync?.status === "executando" || (k?.atestados_processando ?? 0) > 0;
  useInterval(() => {
    kpis.reload(true);
    aderentes.reload(true);
  }, emAtualizacao ? 6000 : null);
  const lista = aderentes.data || [];
  const urgentes = [...lista]
    .sort((a, b) => (parseBR(a.data_encerramento_proposta)?.getTime() ?? 9e15) - (parseBR(b.data_encerramento_proposta)?.getTime() ?? 9e15))
    .slice(0, 6);
  const melhores = [...lista].sort((a, b) => (b.score ?? 0) - (a.score ?? 0)).slice(0, 8);

  return (
    <>
      {kpis.error && <ErrorBox msg={kpis.error} onRetry={recarregar} />}
      <div className="grid-kpis">
        <button className="kpi-btn" onClick={() => navigate("/atestados")}>
          <span>Atestados</span>
          <strong>{k?.atestados ?? "–"}</strong>
          <em>{k?.atestados_processando ? `${k.atestados_processando} processando` : "no acervo"}</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/editais?f=todos")}>
          <span>Monitorados</span>
          <strong>{k?.editais_monitorados ?? "–"}</strong>
          <em>editais abertos</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/editais")}>
          <span>Alta aderência</span>
          <strong>{k?.alta ?? "–"}</strong>
          <em>score ≥ 90%</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/editais?f=analisados")}>
          <span>Com ressalvas</span>
          <strong>{k?.ressalvas ?? "–"}</strong>
          <em>70% a 89%</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/editais?f=descartados")}>
          <span>Baixa aderência</span>
          <strong>{k?.baixa ?? "–"}</strong>
          <em>abaixo de 70%</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/editais?f=analisados")}>
          <span>Recebendo propostas</span>
          <strong>{k?.recebendo_propostas ?? "–"}</strong>
          <em>período ainda aberto</em>
        </button>
        <button className="kpi-btn" onClick={() => navigate("/prazos")}>
          <span>Encerram em 7 dias</span>
          <strong>{k?.encerrando_7_dias ?? "–"}</strong>
          <em>aderentes</em>
        </button>
      </div>

      <SyncPanel onFim={recarregar} />

      {k && k.atestados === 0 && (
        <Empty titulo="Comece pelo acervo técnico">
          <p>Envie os PDFs das suas CATs/atestados. A IA lê os documentos (inclusive escaneados) e passa a buscar no PNCP só o que eles comprovam.</p>
          <Link className="btn primary" to="/atestados">
            Enviar atestados
          </Link>
        </Empty>
      )}

      <div className="grid-2" style={{ marginTop: 18 }}>
        <Panel titulo="Prazos mais urgentes" sub="Licitações aderentes, pela data de encerramento das propostas">
          {aderentes.loading ? <Loading /> : urgentes.length ? <div className="list">{urgentes.map((e) => <EditalItem key={e.id} e={e} />)}</div> : <Empty titulo="Nenhuma licitação aderente aberta" />}
        </Panel>
        <Panel titulo="Oportunidades por aderência" sub={`Score mínimo configurado: ${k?.score_minimo ?? 70}%`} acoes={<Link className="btn ghost" to="/editais">Ver todas</Link>}>
          {aderentes.loading ? <Loading /> : melhores.length ? <div className="list">{melhores.map((e) => <EditalItem key={e.id} e={e} />)}</div> : <Empty titulo="Ainda sem resultados">Rode uma busca no PNCP para preencher esta lista.</Empty>}
        </Panel>
      </div>
    </>
  );
}

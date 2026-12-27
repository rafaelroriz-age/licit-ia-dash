import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { EditalResumo } from "../lib/api";
import { dataHora, FONTES, restante } from "../lib/format";

export function Loading({ texto = "Carregando…" }: { texto?: string }) {
  return (
    <div className="async-banner loading">
      <span className="spinner" aria-hidden="true" /> {texto}
    </div>
  );
}

export function ErrorBox({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  return (
    <div className="async-banner error" role="alert">
      <span style={{ flex: 1 }}>{msg}</span>
      {onRetry && (
        <button className="btn ghost" onClick={onRetry}>
          Tentar de novo
        </button>
      )}
    </div>
  );
}

export function Empty({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="empty-state">
      <strong>{titulo}</strong>
      {children}
    </div>
  );
}

export function Panel({ titulo, sub, acoes, children, step }: { titulo: string; sub?: ReactNode; acoes?: ReactNode; children: ReactNode; step?: string }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <div className="title-wrap">
          {step && <span className="step">{step}</span>}
          <div>
            <h2>{titulo}</h2>
            {sub && <div className="panel-sub">{sub}</div>}
          </div>
        </div>
        {acoes && <div className="btns">{acoes}</div>}
      </div>
      <div className="panel-body">{children}</div>
    </section>
  );
}

export function ScorePill({ e }: { e: Pick<EditalResumo, "score" | "faixa" | "status_analise" | "exige_cat" | "analise_parcial"> }) {
  if (e.score === null || e.status_analise !== "concluida") {
    const t = e.status_analise === "analisando" || e.status_analise === "aguardando" ? "IA…" : "—";
    return <div className="score-pill none">{t}</div>;
  }
  if (e.exige_cat == null || e.analise_parcial) return <div className="score-pill none" title="Classificação CAT ou análise documental pendente">Revisar</div>;
  return <div className={`score-pill ${e.faixa}`}>{Math.round(e.score)}%</div>;
}

export function EditalItem({ e }: { e: EditalResumo }) {
  const r = restante(e.data_encerramento_proposta);
  const cor = r.prioridade === "high" ? "red" : r.prioridade === "mid" ? "yellow" : r.prioridade === "closed" ? "neutral" : "green";
  return (
    <Link to={`/editais/${e.id}`} className="list-item">
      <ScorePill e={e} />
      <div className="li-main">
        <div className="li-title">{e.objeto || e.titulo}</div>
        <div className="li-meta">
          {e.orgao_nome} · {e.municipio ? `${e.municipio}/` : ""}
          {e.uf} · {e.modalidade}
        </div>
        <div className="row" style={{ marginTop: 6 }}>
          <span className={`badge ${cor}`}>⏱ {r.texto}</span>
          <span className="small muted">Encerra {dataHora(e.data_encerramento_proposta)}</span>
          {e.status_usuario !== "novo" && <span className="badge blue">{labelUsuario(e.status_usuario)}</span>}
          {(e.analise_parcial || e.exige_cat == null) && e.status_analise === "concluida" && <span className="badge yellow">Revisão documental</span>}
          {e.status_analise === "concluida" && e.escopo_compativel === false && <span className="badge red">Fora do escopo</span>}
          {e.status_analise === "erro" && <span className="badge red">Erro na análise</span>}
          {(e.fonte === "diario" || e.fonte === "web") && e.status_analise === "pendente" && <span className="badge yellow">Preliminar: falta o edital</span>}
          <span className={`source-tag ${e.fonte}`}>{FONTES[e.fonte] || e.fonte}</span>
        </div>
      </div>
    </Link>
  );
}

function labelUsuario(s: string) {
  return s === "participar" ? "Vou participar" : s === "acompanhando" ? "Acompanhando" : s === "descartado" ? "Descartado" : s;
}

export function Modal({ titulo, onClose, children }: { titulo: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="modal-back" onMouseDown={(ev) => ev.target === ev.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={titulo}>
        <div className="panel-head">
          <h2 style={{ margin: 0, fontSize: 16.5 }}>{titulo}</h2>
          <button className="btn ghost" onClick={onClose} aria-label="Fechar">
            ✕
          </button>
        </div>
        <div className="panel-body">{children}</div>
      </div>
    </div>
  );
}

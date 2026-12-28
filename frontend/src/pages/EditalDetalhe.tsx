import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, json, type EditalDetalhe as Edital } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { dataHora, faixaLabel, moeda, restante, situacaoProposta, STATUS_ANALISE } from "../lib/format";
import { Empty, ErrorBox, Loading, Panel } from "../components/ui";
import { useToast } from "../components/Toast";

const PASTAS: Record<string, string> = {
  com_cat: "Acervo Técnico com CAT",
  sem_cat: "Acervo Técnico sem CAT",
  sem_cat_e_com_cat: "Acervo Técnico sem CAT, completado pelo Acervo com CAT",
};

function categoriaLabel(c: string | null) {
  const n = (c || "").toLowerCase();
  return n.includes("operacional") ? "Técnico-operacional" : n.includes("profissional") ? "Técnico-profissional" : "Requisito";
}

export default function EditalDetalhe() {
  const { id } = useParams();
  const toast = useToast();
  const navigate = useNavigate();
  const { data: e, error, loading, reload, setData } = useAsync(() => api<Edital>(`/editais/${id}`), [id]);
  const [notas, setNotas] = useState("");
  const [, setTick] = useState(0);

  useEffect(() => setNotas(e?.notas || ""), [e?.notas]);
  const emAnalise = e && (e.status_analise === "analisando" || e.status_analise === "aguardando");
  useInterval(() => reload(true), emAnalise ? 5000 : null);
  useInterval(() => setTick((t) => t + 1), 30000);

  if (loading && !e) return <Loading />;
  if (error && !e) return <ErrorBox msg={error} onRetry={() => reload()} />;
  if (!e) return null;

  const patch = async (body: Record<string, unknown>, msg: string) => {
    try {
      setData(await api<Edital>(`/editais/${e.id}`, { method: "PATCH", body: json(body) }));
      toast(msg);
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const reanalisar = async () => {
    try {
      await api(`/editais/${e.id}/analisar`, { method: "POST" });
      toast("Reanálise iniciada");
      reload(true);
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const enviarPdf = async (arquivo: File | undefined) => {
    if (!arquivo) return;
    const fd = new FormData();
    fd.append("arquivo", arquivo);
    try {
      await api(`/editais/${e.id}/arquivo`, { method: "POST", body: fd });
      toast("PDF recebido. A IA está analisando o edital completo…");
      reload(true);
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const excluir = async () => {
    if (!confirm("Excluir esta licitação do painel?")) return;
    try {
      await api(`/editais/${e.id}`, { method: "DELETE" });
      toast("Licitação excluída");
      navigate("/editais");
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const r = restante(e.data_encerramento_proposta);
  const sit = situacaoProposta(e.data_abertura_proposta, e.data_encerramento_proposta);
  const preliminar = e.exige_cat == null || e.analise_parcial;
  const decisao =
    e.escopo_compativel === false || e.faixa === "baixa"
      ? {
          texto:
            e.consorcio_permitido === false
              ? "Recomendação: não avançar sem atestado complementar (o edital veda consórcio)"
              : "Recomendação: não avançar sem atestado complementar ou consórcio",
          cls: "risk-block",
        }
      : preliminar
        ? { texto: "Recomendação: conferir o edital completo antes de decidir", cls: "" }
        : e.faixa === "alta"
          ? { texto: "Recomendação: avançar para análise jurídica e quantitativa", cls: "ok-block" }
          : { texto: "Recomendação: avançar resolvendo as ressalvas da matriz", cls: "" };
  const score = e.score ?? 0;
  const corFill = e.faixa === "alta" ? "" : e.faixa === "ressalvas" ? "yellow" : "red";
  const nomeAt = (aid: number) => {
    const a = e.atestados.find((x) => x.id === aid);
    return a ? a.numero_cat ? `CAT ${a.numero_cat}` : a.titulo || a.arquivo_nome : `#${aid}`;
  };
  const colunas = e.atestados.filter((a) => e.requisitos.some((rq) => rq.matriz.some((m) => m.atestado_id === a.id && m.nivel !== "NAO")));
  const colunasMatriz = colunas.length ? colunas : e.atestados.slice(0, 6);
  // Documentos a anexar na habilitação: atestados que atendem (ou atendem em parte) cada exigência.
  const anexos = colunas.map((a) => {
    const usos = e.requisitos.flatMap((rq) =>
      rq.matriz.filter((m) => m.atestado_id === a.id && m.nivel !== "NAO").map((m) => ({ rq, nivel: m.nivel })),
    );
    return { a, usos, atende: usos.some((u) => u.nivel === "ATENDE") };
  });
  const pendencias = e.requisitos.filter((rq) => rq.resultado !== "ATENDIDO" || rq.exige_cat == null || rq.acao_recomendada);
  const outras = e.outras_exigencias || [];

  const marcos: { k: string; label: string; v: string | null | undefined }[] = [
    { k: "pub", label: "Publicação", v: e.data_publicacao },
    { k: "esc", label: "Esclarecimentos até", v: e.cronograma?.esclarecimento_ate },
    { k: "imp", label: "Impugnação até", v: e.cronograma?.impugnacao_ate },
    { k: "ini", label: "Início das propostas", v: e.data_abertura_proposta },
    { k: "fim", label: "Fim das propostas", v: e.data_encerramento_proposta },
    { k: "ses", label: "Sessão pública", v: e.cronograma?.sessao_publica },
  ];

  return (
    <>
      <div className="page-title">
        <div>
          <Link to="/editais" className="small">
            ← Licitações
          </Link>
          <h2 style={{ marginTop: 6 }}>{e.titulo || "Licitação"}</h2>
          <div className="muted small">
            {e.orgao_nome} {e.unidade_nome && e.unidade_nome !== e.orgao_nome ? `· ${e.unidade_nome}` : ""} · {e.municipio ? `${e.municipio}/` : ""}
            {e.uf} · {e.modalidade} · Valor estimado {moeda(e.valor_estimado)}
          </div>
        </div>
        <div className="btns">
          {e.link_pncp && (
            <a className="btn ghost" href={e.link_pncp} target="_blank" rel="noreferrer">
              Abrir no PNCP ↗
            </a>
          )}
          {e.link_sistema_origem && (
            <a className="btn ghost" href={e.link_sistema_origem} target="_blank" rel="noreferrer">
              {e.fonte === "diario" ? "Abrir diário oficial ↗" : e.fonte === "web" ? "Abrir página de origem ↗" : "Sistema de disputa ↗"}
            </a>
          )}
          <button className="btn ghost" onClick={reanalisar} disabled={!!emAnalise}>
            Reanalisar
          </button>
          <button className="btn danger-outline" onClick={excluir}>
            Excluir
          </button>
        </div>
      </div>

      <Panel titulo="Objeto" step="1">
        {(e.fonte === "diario" || e.fonte === "web") && (
          <div className="alert" style={{ marginTop: 0, marginBottom: 12 }}>
            <b>Encontrado em {e.fonte === "diario" ? "diário oficial municipal (Querido Diário)" : `página cadastrada${e.palavra_chave_origem ? `: ${e.palavra_chave_origem}` : ""}`}.</b>{" "}
            {e.documento_analisado
              ? `Edital analisado: ${e.documento_analisado}.`
              : "O aviso não traz as exigências de habilitação. Baixe o edital no link de origem e anexe o PDF para a análise completa com a matriz de comprovação."}
            <div style={{ marginTop: 8 }}>
              <label className="btn ghost" style={{ cursor: "pointer" }}>
                {e.documento_analisado ? "Substituir PDF do edital" : "Anexar PDF do edital"}
                <input type="file" accept="application/pdf,.pdf" style={{ display: "none" }} disabled={!!emAnalise} onChange={(ev) => enviarPdf(ev.target.files?.[0])} />
              </label>
            </div>
          </div>
        )}
        <p style={{ margin: 0 }}>{e.objeto}</p>
        {e.informacao_complementar && e.informacao_complementar !== e.objeto && (
          <details className="explain">
            <summary>Informação complementar</summary>
            <div className="explain-body">{e.informacao_complementar}</div>
          </details>
        )}
      </Panel>

      <Panel
        titulo="Resultado da aderência"
        step="2"
        sub={
          e.analisado_em
            ? `Analisado em ${dataHora(e.analisado_em)}${
                e.documento_analisado
                  ? ` · documento(s) lido(s): ${e.documento_analisado}`
                  : " · sem PDF do edital/TR (análise pelo objeto)"
              }`
            : STATUS_ANALISE[e.status_analise]
        }
      >
        {emAnalise && <Loading texto="A IA está lendo o edital/TR e cruzando as exigências com os seus atestados… (1 a 3 minutos)" />}
        {e.status_analise === "erro" && <ErrorBox msg={e.erro || "Falha na análise"} onRetry={reanalisar} />}
        {e.status_analise === "concluida" && e.escopo_compativel === false && (
          <div className="alert risk-block" style={{ marginBottom: 12 }}>
            <strong>Fora do escopo do acervo</strong>
            {e.motivo_escopo || "O objeto deste edital não corresponde às atividades comprovadas nos seus atestados técnicos."}
          </div>
        )}
        {e.status_analise === "descartado_prefiltro" && (
          <div className="alert">
            Fora do perfil pelo pré-filtro (pré-score {e.pre_score ?? 0}%). {e.erro} Se quiser, clique em <b>Reanalisar</b> para a IA avaliar mesmo assim.
          </div>
        )}
        {e.status_analise === "concluida" && (
          <div className="score-box">
            <div className="meter-block">
              <div className="meter-value">{Math.round(score)}%</div>
              <div className="meter-label">Índice de aderência técnica</div>
              <div className="meter-track">
                <div className={`meter-fill ${corFill}`} style={{ width: `${score}%` }} />
                <div className="meter-marker" style={{ left: "70%" }} title="70%" />
                <div className="meter-marker" style={{ left: "90%" }} title="90%" />
              </div>
              <div className="meter-scale">
                <span>0</span>
                <span>70</span>
                <span>90</span>
                <span>100</span>
              </div>
            </div>
            <div className="result-title">
              <h3>{e.exige_cat == null || e.analise_parcial ? "Revisar documentação e exigência de CAT" : e.recomendacao}</h3>
              <p>{e.exige_cat == null || e.analise_parcial ? "Resultado preliminar ou anterior à classificação CAT" : faixaLabel(e.faixa)}</p>
              <div className={`alert decision-box ${decisao.cls}`}>
                <b>{decisao.texto.toUpperCase()}</b>
              </div>
              {e.justificativa && <p style={{ marginTop: 8, color: "var(--text)" }}>{e.justificativa}</p>}
              {e.risco_principal && (
                <div className="alert risk-block">
                  <strong>Risco principal</strong>
                  {e.risco_principal}
                </div>
              )}
              <div className="alert">
                <b>Exigência de CAT:</b> {e.exige_cat === true ? "Obrigatória em pelo menos um requisito" : e.exige_cat === false ? "Não obrigatória nos requisitos identificados" : "Indeterminada — revise ou reanalise o edital"}
              </div>
              {e.analise_parcial && (
                <div className="alert">
                  Análise parcial:{" "}
                  {e.documento_analisado
                    ? "nem todos os documentos do PNCP puderam ser lidos ou a seção de qualificação técnica não foi localizada, então parte dos requisitos foi inferida do objeto."
                    : "o PDF do edital/termo de referência não foi localizado no PNCP; os requisitos foram inferidos apenas do objeto da contratação."}{" "}
                  Confira o texto oficial antes de decidir.
                </div>
              )}
              <div className="ai-caveat">ⓘ Apoio à decisão gerado por IA. Confirme as evidências nos documentos antes de protocolar.</div>
            </div>
          </div>
        )}
        <div className="human-gate">
          <div className="row">
            <b className="small">Sua decisão:</b>
            {(["acompanhando", "participar", "descartado", "novo"] as const).map((s) => (
              <button
                key={s}
                className={`btn ${e.status_usuario === s ? "primary" : "ghost"}`}
                onClick={() => patch({ status_usuario: s }, "Decisão salva")}
              >
                {s === "acompanhando" ? "Acompanhar" : s === "participar" ? "Vou participar" : s === "descartado" ? "Descartar" : "Sem decisão"}
              </button>
            ))}
          </div>
          <div className="field" style={{ marginTop: 12, marginBottom: 0 }}>
            <label htmlFor="notas">Notas internas</label>
            <textarea id="notas" value={notas} onChange={(ev) => setNotas(ev.target.value)} style={{ minHeight: 60 }} />
            <button className="btn ghost" style={{ marginTop: 8 }} onClick={() => patch({ notas }, "Notas salvas")} disabled={notas === (e.notas || "")}>
              Salvar notas
            </button>
          </div>
        </div>
      </Panel>

      {e.status_analise === "concluida" && e.requisitos.length > 0 && (
        <Panel
          titulo="Parecer de habilitação técnica"
          step="3"
          sub={`Exigências lidas no ${e.documento_analisado ? `documento: ${e.documento_analisado}` : "texto do edital"} × pastas do acervo técnico`}
        >
          <div className="parecer">
            <section>
              <h4>1. Exigência de CAT</h4>
              <ul>
                {e.requisitos.map((rq) => (
                  <li key={rq.id}>
                    <b>{categoriaLabel(rq.categoria)}</b>{" "}
                    <span className={`badge ${rq.exige_cat === true ? "blue" : rq.exige_cat === false ? "green" : "yellow"}`}>
                      {rq.exige_cat === true ? "Exige CAT" : rq.exige_cat === false ? "Não exige CAT" : "Indeterminada"}
                    </span>{" "}
                    {rq.descricao}
                    <div className="hint">{rq.evidencia_cat ? `Cláusula: “${rq.evidencia_cat}”` : "Cláusula não localizada no texto lido: conferir o edital."}</div>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h4>2. Pasta consultada</h4>
              <ul>
                {e.requisitos.map((rq) => (
                  <li key={rq.id}>
                    <b>{categoriaLabel(rq.categoria)}:</b> {PASTAS[rq.pasta_consultada || ""] || "nenhuma (exigência de CAT indeterminada)"}
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h4>3. Documentos compatíveis para anexar</h4>
              {anexos.length === 0 ? (
                <p className="muted small">Nenhum documento do acervo comprova as exigências identificadas.</p>
              ) : (
                <ul>
                  {anexos.map(({ a, usos, atende }) => (
                    <li key={a.id}>
                      <b>{a.arquivo_nome}</b> {a.numero_cat ? `· CAT ${a.numero_cat}` : "· sem CAT"}{" "}
                      <span className={`badge ${atende ? "green" : "yellow"}`}>{atende ? "ATENDE" : "PARCIAL"}</span>
                      <div className="hint">Para: {usos.map((u) => u.rq.descricao).join("; ")}</div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section>
              <h4>4. Pendências ou riscos</h4>
              <ul>
                {pendencias.map((rq) => (
                  <li key={rq.id}>
                    <b>{rq.descricao}</b>
                    {rq.quantitativo_exigido && ` (exigido: ${rq.quantitativo_exigido})`}
                    {rq.resultado !== "ATENDIDO" && ` — ${rq.resultado === "PARCIAL" ? "comprovação parcial" : "sem comprovação"}`}
                    {(rq.lacuna || rq.acao_recomendada) && <div className="hint">{[rq.lacuna, rq.acao_recomendada].filter(Boolean).join(" ")}</div>}
                  </li>
                ))}
                {outras.map((o, i) => (
                  <li key={`o${i}`}>
                    <b>Providenciar:</b> {o.descricao}
                    {o.clausula && <span className="muted"> (item {o.clausula})</span>}
                    <div className="hint">Não é comprovado pelo acervo de atestados.</div>
                  </li>
                ))}
                {e.consorcio_permitido != null && (
                  <li>
                    <b>Consórcio {e.consorcio_permitido ? "admitido" : "vedado"}.</b>
                    {e.evidencia_consorcio && <div className="hint">Cláusula: “{e.evidencia_consorcio}”</div>}
                  </li>
                )}
                {e.analise_parcial && <li>Leitura parcial do edital: confira o texto oficial antes de decidir.</li>}
                {pendencias.length === 0 && outras.length === 0 && e.consorcio_permitido == null && !e.analise_parcial && (
                  <li className="muted">Nenhuma pendência identificada nos trechos lidos.</li>
                )}
              </ul>
            </section>
          </div>
          <div className="footnote">Documentos da pasta sem CAT nunca são indicados para exigência que pede CAT ou atestado registrado no CREA.</div>
        </Panel>
      )}

      {e.status_analise === "concluida" && (
        <Panel
          titulo="Exigências de habilitação × seus atestados"
          step="4"
          sub="Cada exigência de qualificação técnica do edital e qual atestado do seu acervo comprova (com a evidência)"
        >
          {e.requisitos.length === 0 ? (
            <Empty titulo="A IA não identificou requisitos de qualificação técnica">
              {e.escopo_compativel === false
                ? "Edital fora do escopo técnico do acervo."
                : "O edital não trouxe exigência de qualificação técnica nos trechos analisados."}
            </Empty>
          ) : (
            e.requisitos.map((rq) => {
              const comprovam = rq.matriz.filter((m) => m.nivel !== "NAO");
              return (
                <div key={rq.id} className="requirement">
                  <div className="req-top">
                    <span className="req-name">
                      {rq.descricao} {!rq.obrigatorio && <span className="badge neutral">desejável</span>}
                    </span>
                    <span className={`badge ${rq.resultado === "ATENDIDO" ? "green" : rq.resultado === "PARCIAL" ? "yellow" : "red"}`}>
                      {Math.round(rq.aderencia)}% · {rq.resultado === "ATENDIDO" ? "Atendido" : rq.resultado === "PARCIAL" ? "Parcial" : "Lacuna"}
                    </span>
                  </div>
                  <div className="small" style={{ margin: "6px 0" }}>
                    <span className={`badge ${rq.exige_cat === true ? "blue" : rq.exige_cat === false ? "green" : "yellow"}`}>
                      {rq.exige_cat === true ? "CAT obrigatória" : rq.exige_cat === false ? "CAT não obrigatória" : "CAT indeterminada"}
                    </span>
                    {rq.pasta_consultada && <span className="badge neutral">Pasta: {PASTAS[rq.pasta_consultada] || rq.pasta_consultada}</span>}
                    {rq.evidencia_cat && <div className="hint">Cláusula: {rq.evidencia_cat}</div>}
                  </div>
                  <div className={`bar ${rq.aderencia >= 70 ? "" : rq.aderencia >= 50 ? "warn" : "bad"}`}>
                    <i style={{ width: `${rq.aderencia}%` }} />
                  </div>
                  <div className="evidence">
                    {rq.quantitativo_exigido && (
                      <>
                        <b>Exigido:</b> {rq.quantitativo_exigido} ·{" "}
                      </>
                    )}
                    <b>Evidência:</b> {rq.evidencia || "—"}
                    {rq.lacuna && (
                      <>
                        <br />
                        <b>Lacuna:</b> {rq.lacuna}
                      </>
                    )}
                    {rq.acao_recomendada && (
                      <>
                        <br />
                        <b>Ação recomendada:</b> {rq.acao_recomendada}
                      </>
                    )}
                  </div>
                  <div className="evidence" style={{ marginTop: 8 }}>
                    <b>Atestados do acervo que comprovam:</b>
                    {comprovam.length === 0 ? (
                      <span> nenhum atestado comprova esta exigência.</span>
                    ) : (
                      <ul style={{ margin: "4px 0 0 18px", padding: 0 }}>
                        {comprovam.map((m) => (
                          <li key={m.atestado_id} style={{ marginBottom: 3 }}>
                            <b>{nomeAt(m.atestado_id)}</b>{" "}
                            <span className={`badge ${m.nivel === "ATENDE" ? "green" : "yellow"}`}>{m.nivel === "ATENDE" ? "ATENDE" : "PARCIAL"}</span>{" "}
                            {m.evidencia || "—"}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </Panel>
      )}

      {e.status_analise === "concluida" && e.requisitos.length > 0 && (
        <Panel titulo="Matriz de comprovação técnica" step="5" sub="Requisito × atestado × resultado × ação necessária">
          <div className="table-wrap">
            <table className="matrix-table">
              <thead>
                <tr>
                  <th>Requisito do edital</th>
                  {colunasMatriz.map((a) => (
                    <th key={a.id} title={a.titulo || ""}>
                      {nomeAt(a.id)}
                    </th>
                  ))}
                  <th>Resultado</th>
                  <th>Ação necessária</th>
                </tr>
              </thead>
              <tbody>
                {e.requisitos.map((rq) => (
                  <tr key={rq.id} className={rq.resultado === "LACUNA" ? "lacuna-row" : ""}>
                    <td>{rq.descricao}</td>
                    {colunasMatriz.map((a) => {
                      const m = rq.matriz.find((x) => x.atestado_id === a.id);
                      const nivel = m?.nivel;
                      return (
                        <td key={a.id} className="center" title={m?.evidencia || ""}>
                          {nivel === "ATENDE" ? <span className="cell-atende">ATENDE</span> : nivel === "PARCIAL" ? <span className="cell-parcial">PARCIAL</span> : nivel === "NAO" ? <span className="cell-nao">NÃO</span> : "—"}
                        </td>
                      );
                    })}
                    <td>{rq.resultado === "ATENDIDO" ? "Atendido" : rq.resultado === "PARCIAL" ? "Parcial" : "Lacuna"}</td>
                    <td>{rq.acao_recomendada || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="footnote">Passe o mouse sobre ATENDE/PARCIAL para ver a evidência de cada atestado.</div>
        </Panel>
      )}

      <Panel titulo="Prazo e período de apresentação da proposta" step="6">
        <div className={`countdown priority-${r.prioridade === "high" || r.prioridade === "closed" ? "high" : r.prioridade === "mid" ? "mid" : "low"}`}>
          <div>
            <span className="small muted">Tempo restante para enviar a proposta</span>
            <strong>{r.texto}</strong>
            <span className="small">{sit.mensagem}</span>
          </div>
          <div style={{ textAlign: "right" }}>
            <span className={`badge ${sit.cor}`}>{sit.status}</span>
            <div className="small" style={{ marginTop: 4 }}>Encerra em {dataHora(e.data_encerramento_proposta)}</div>
          </div>
        </div>
        <div className="timeline">
          {marcos.map((m) => (
            <div key={m.k} className="timeline-item">
              <b>{m.label}</b>
              <small>{m.v ? dataHora(m.v) : "não informado"}</small>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}

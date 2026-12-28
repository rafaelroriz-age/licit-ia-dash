import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, json, type EditalDetalhe, type EditalResumo } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { EditalItem, Empty, ErrorBox, Loading, Modal, Panel } from "../components/ui";
import SyncPanel from "../components/SyncPanel";
import { useToast } from "../components/Toast";

const FILTROS: { id: string; label: string; dica: string }[] = [
  { id: "aderentes", label: "Aderentes", dica: "Analisadas pela IA, com score acima do mínimo e propostas abertas — o que seus atestados atendem." },
  { id: "outras_fontes", label: "Outras fontes", dica: "Avisos encontrados nos diários oficiais municipais e nas páginas cadastradas em Configurações. Anexe o PDF do edital para a análise completa." },
  { id: "analisados", label: "Analisadas", dica: "Todas as licitações abertas já analisadas pela IA, de qualquer score." },
  { id: "acompanhando", label: "Acompanhando", dica: "Marcadas por você como 'Acompanhando' ou 'Vou participar'." },
  { id: "todos", label: "Todas abertas", dica: "Tudo o que a busca trouxe do PNCP e ainda está aberto, inclusive o que ficou fora do perfil." },
  { id: "descartados", label: "Descartadas", dica: "Fora do perfil (pré-filtro), score baixo ou descartadas por você." },
  { id: "encerrados", label: "Encerradas", dica: "Prazo de propostas já encerrado." },
];

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");

export default function Editais() {
  const [params, setParams] = useSearchParams();
  const filtro = params.get("f") || "aderentes";
  const [q, setQ] = useState("");
  const [uf, setUf] = useState("");
  const [busca, setBusca] = useState({ q: "", uf: "" });
  const [modal, setModal] = useState<"importar" | "manual" | null>(null);

  const { data: lista, error, loading, reload } = useAsync(() => {
    const p = new URLSearchParams({ filtro });
    if (busca.q) p.set("q", busca.q);
    if (busca.uf) p.set("uf", busca.uf);
    return api<EditalResumo[]>(`/editais?${p}`);
  }, [filtro, busca.q, busca.uf]);

  const emAnalise = (lista || []).some((e) => e.status_analise === "analisando" || e.status_analise === "aguardando");
  useInterval(() => reload(true), emAnalise ? 6000 : null);

  const atual = FILTROS.find((f) => f.id === filtro) || FILTROS[0];

  return (
    <>
      <SyncPanel onFim={() => reload(true)} />
      <Panel
        titulo="Licitações"
        sub={atual.dica}
        acoes={
          <>
            <button className="btn ghost" onClick={() => setModal("importar")}>
              Importar link do PNCP
            </button>
            <button className="btn ghost" onClick={() => setModal("manual")}>
              Cadastrar manualmente
            </button>
          </>
        }
      >
        <div className="toolbar">
          <div className="tabs-inline" role="tablist">
            {FILTROS.map((f) => (
              <button key={f.id} className={f.id === filtro ? "on" : ""} role="tab" aria-selected={f.id === filtro} onClick={() => setParams({ f: f.id })}>
                {f.label}
              </button>
            ))}
          </div>
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              setBusca({ q, uf });
            }}
          >
            <input className="search-input" placeholder="Objeto, órgão ou município" value={q} onChange={(e) => setQ(e.target.value)} />
            <select className="search-input" style={{ minWidth: 80 }} value={uf} onChange={(e) => setUf(e.target.value)} aria-label="UF">
              <option value="">UF</option>
              {UFS.map((u) => (
                <option key={u}>{u}</option>
              ))}
            </select>
            <button className="btn ghost">Filtrar</button>
          </form>
        </div>
        {error && <ErrorBox msg={error} onRetry={() => reload()} />}
        {loading && !lista ? (
          <Loading />
        ) : lista && lista.length ? (
          <>
            <div className="small muted" style={{ marginBottom: 6 }}>
              {lista.length} licitação(ões)
            </div>
            <div className="list">
              {lista.map((e) => (
                <EditalItem key={e.id} e={e} />
              ))}
            </div>
          </>
        ) : (
          <Empty titulo="Nada por aqui">
            {filtro === "aderentes" ? "Nenhuma licitação aberta atende o acervo ainda. Rode a busca no PNCP ou veja a aba “Analisadas”." : "Nenhuma licitação neste filtro."}
          </Empty>
        )}
      </Panel>
      {modal === "importar" && <ImportarModal onClose={() => setModal(null)} />}
      {modal === "manual" && <ManualModal onClose={() => setModal(null)} />}
    </>
  );
}

function ImportarModal({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const navigate = useNavigate();
  const [ref, setRef] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    setEnviando(true);
    try {
      const e = await api<EditalDetalhe>("/editais/importar-pncp", { method: "POST", body: json({ referencia: ref }) });
      toast("Edital importado. A IA está analisando…");
      navigate(`/editais/${e.id}`);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setEnviando(false);
    }
  };
  return (
    <Modal titulo="Importar edital do PNCP" onClose={onClose}>
      <form onSubmit={enviar}>
        <div className="field">
          <label htmlFor="ref">Link do edital no PNCP ou número de controle</label>
          <input id="ref" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="https://pncp.gov.br/app/editais/00000000000000/2026/123" required />
          <div className="hint">O sistema baixa o edital/termo de referência e cruza com o acervo.</div>
        </div>
        <button className="btn primary" disabled={enviando}>
          {enviando ? "Importando…" : "Importar e analisar"}
        </button>
      </form>
    </Modal>
  );
}

function ManualModal({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const navigate = useNavigate();
  const [f, setF] = useState({ titulo: "", orgao_nome: "", uf: "", municipio: "", modalidade: "", objeto: "", texto_edital: "", data_publicacao: "", data_abertura_proposta: "", data_encerramento_proposta: "", esclarecimento_ate: "", impugnacao_ate: "", sessao_publica: "", link_pncp: "" });
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [enviando, setEnviando] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    setEnviando(true);
    try {
      const { esclarecimento_ate, impugnacao_ate, sessao_publica, ...campos } = f;
      const e = await api<EditalDetalhe>("/editais", {
        method: "POST",
        body: json({
          ...campos,
          uf: f.uf || null,
          data_publicacao: f.data_publicacao || null,
          cronograma: {
            esclarecimento_ate: esclarecimento_ate || null,
            impugnacao_ate: impugnacao_ate || null,
            sessao_publica: sessao_publica || null,
          },
          data_abertura_proposta: f.data_abertura_proposta || null,
          data_encerramento_proposta: f.data_encerramento_proposta || null,
          texto_edital: f.texto_edital || null,
          link_pncp: f.link_pncp || null,
          analisar: !arquivo,
        }),
      });
      if (arquivo) {
        const fd = new FormData();
        fd.append("arquivo", arquivo);
        await api(`/editais/${e.id}/arquivo`, { method: "POST", body: fd });
      }
      toast("Edital cadastrado. A IA está analisando…");
      navigate(`/editais/${e.id}`);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <Modal titulo="Cadastrar edital manualmente" onClose={onClose}>
      <form onSubmit={enviar}>
        <div className="field">
          <label>Título *</label>
          <input value={f.titulo} onChange={set("titulo")} required minLength={3} />
        </div>
        <div className="form-row">
          <div className="field">
            <label>Órgão</label>
            <input value={f.orgao_nome} onChange={set("orgao_nome")} />
          </div>
          <div className="field">
            <label>Modalidade</label>
            <input value={f.modalidade} onChange={set("modalidade")} placeholder="Concorrência eletrônica" />
          </div>
          <div className="field">
            <label>Município</label>
            <input value={f.municipio} onChange={set("municipio")} />
          </div>
          <div className="field">
            <label>UF</label>
            <input value={f.uf} onChange={set("uf")} maxLength={2} />
          </div>
          <div className="field">
            <label>Publicação</label>
            <input type="date" value={f.data_publicacao} onChange={set("data_publicacao")} />
          </div>
          <div className="field">
            <label>Início das propostas</label>
            <input type="datetime-local" value={f.data_abertura_proposta} onChange={set("data_abertura_proposta")} />
          </div>
          <div className="field">
            <label>Fim das propostas</label>
            <input type="datetime-local" value={f.data_encerramento_proposta} onChange={set("data_encerramento_proposta")} />
          </div>
          <div className="field">
            <label>Esclarecimentos até</label>
            <input type="datetime-local" value={f.esclarecimento_ate} onChange={set("esclarecimento_ate")} />
          </div>
          <div className="field">
            <label>Impugnação até</label>
            <input type="datetime-local" value={f.impugnacao_ate} onChange={set("impugnacao_ate")} />
          </div>
          <div className="field">
            <label>Sessão pública</label>
            <input type="datetime-local" value={f.sessao_publica} onChange={set("sessao_publica")} />
          </div>
        </div>
        <div className="field">
          <label>Objeto *</label>
          <textarea value={f.objeto} onChange={set("objeto")} required minLength={10} style={{ minHeight: 80 }} />
        </div>
        <div className="field">
          <label>PDF do edital (recomendado)</label>
          <input type="file" accept="application/pdf,.pdf" onChange={(e) => setArquivo(e.target.files?.[0] || null)} />
        </div>
        <div className="field">
          <label>…ou cole o trecho de qualificação técnica</label>
          <textarea value={f.texto_edital} onChange={set("texto_edital")} />
        </div>
        <div className="field">
          <label>Link (opcional)</label>
          <input value={f.link_pncp} onChange={set("link_pncp")} />
        </div>
        <button className="btn primary" disabled={enviando}>
          {enviando ? "Salvando…" : "Salvar e analisar"}
        </button>
      </form>
    </Modal>
  );
}

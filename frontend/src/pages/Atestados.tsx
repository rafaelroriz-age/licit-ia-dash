import { useRef, useState, type FormEvent } from "react";
import { api, json, type Atestado, type Atividade, type CategoriaAcervo } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { data, moeda } from "../lib/format";
import { Empty, ErrorBox, Loading, Modal, Panel } from "../components/ui";
import { useToast } from "../components/Toast";
import SyncPanel from "../components/SyncPanel";

const CATEGORIAS: Record<CategoriaAcervo, string> = {
  acervo_tecnico_com_cat: "Com CAT",
  acervo_tecnico_sem_cat: "Sem CAT",
  pendente: "Pendente de classificação",
};

export default function Atestados() {
  const toast = useToast();
  const { data: lista, error, loading, reload } = useAsync(() => api<Atestado[]>("/atestados"), []);
  const [enviando, setEnviando] = useState(false);
  const [sobre, setSobre] = useState(false);
  const [editando, setEditando] = useState<Atestado | null>(null);
  const [vendo, setVendo] = useState<Atestado | null>(null);
  const [busca, setBusca] = useState("");
  const [categoria, setCategoria] = useState<CategoriaAcervo | "todos">("todos");
  const inputRef = useRef<HTMLInputElement>(null);

  const processando = (lista || []).some((a) => a.status === "processando");
  useInterval(() => reload(true), processando ? 5000 : null);

  const enviar = async (files: FileList | File[] | null) => {
    const arr = Array.from(files || []).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (!arr.length) {
      toast("Selecione arquivos PDF", true);
      return;
    }
    const fd = new FormData();
    arr.forEach((f) => fd.append("arquivos", f));
    setEnviando(true);
    try {
      await api<Atestado[]>("/atestados", { method: "POST", body: fd });
      toast(
        `${arr.length} arquivo(s) enviado(s). A IA está lendo os documentos e, em seguida, vai reavaliar as licitações com o novo acervo automaticamente.`,
      );
      await reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setEnviando(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const excluir = async (a: Atestado) => {
    if (!confirm(`Excluir o atestado "${a.titulo || a.arquivo_nome}"? As análises que o usam continuarão salvas, mas sem este documento na matriz.`)) return;
    try {
      await api(`/atestados/${a.id}`, { method: "DELETE" });
      toast("Atestado excluído");
      reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    }
  };

  const reprocessar = async (a: Atestado) => {
    try {
      await api(`/atestados/${a.id}/reprocessar`, { method: "POST" });
      toast("Reprocessando com a IA…");
      reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    }
  };

  const abrirPdf = async (a: Atestado) => {
    try {
      const blob = await api<Blob>(`/atestados/${a.id}/arquivo`);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      toast((e as Error).message, true);
    }
  };

  const verTexto = async (a: Atestado) => {
    try {
      setVendo(await api<Atestado>(`/atestados/${a.id}`));
    } catch (e) {
      toast((e as Error).message, true);
    }
  };

  const filtrados = (lista || []).filter((a) => {
    if (categoria !== "todos" && (a.categoria_acervo ?? "pendente") !== categoria) return false;
    if (!busca.trim()) return true;
    const t = `${a.titulo} ${a.objeto} ${a.contratante} ${a.numero_cat} ${a.tags.join(" ")} ${a.palavras_chave.join(" ")}`.toLowerCase();
    return t.includes(busca.toLowerCase());
  });

  return (
    <>
      <SyncPanel onFim={() => reload(true)} />
      <Panel titulo="Enviar atestados / CATs" sub="PDF digital ou escaneado. A IA extrai objeto, atividades, quantitativos e as palavras-chave usadas na busca do PNCP. Ao terminar a leitura, as licitações são reavaliadas automaticamente." step="1">
        <div
          className={`dropzone ${sobre ? "over" : ""}`}
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setSobre(true);
          }}
          onDragLeave={() => setSobre(false)}
          onDrop={(e) => {
            e.preventDefault();
            setSobre(false);
            enviar(e.dataTransfer.files);
          }}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
        >
          {enviando ? (
            <span className="row" style={{ justifyContent: "center" }}>
              <span className="spinner" /> Enviando…
            </span>
          ) : (
            <>
              <strong>Arraste os PDFs aqui</strong> ou clique para selecionar (vários de uma vez, até 20 MB cada)
            </>
          )}
          <input ref={inputRef} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => enviar(e.target.files)} />
        </div>
      </Panel>

      <Panel
        titulo={`Acervo técnico (${lista?.length ?? 0})`}
        sub={processando ? "Há documentos sendo lidos pela IA — a lista atualiza sozinha." : "Clique em Editar para corrigir qualquer dado extraído."}
        step="2"
        acoes={<input className="search-input" placeholder="Buscar no acervo…" value={busca} onChange={(e) => setBusca(e.target.value)} />}
      >
        <div className="row" style={{ flexWrap: "wrap", marginBottom: 14 }}>
          <button className={`btn ${categoria === "todos" ? "primary" : "ghost"}`} onClick={() => setCategoria("todos")}>Todos ({lista?.length ?? 0})</button>
          {(Object.keys(CATEGORIAS) as CategoriaAcervo[]).map((c) => (
            <button key={c} className={`btn ${categoria === c ? "primary" : "ghost"}`} onClick={() => setCategoria(c)}>
              {CATEGORIAS[c]} ({(lista || []).filter((a) => (a.categoria_acervo ?? "pendente") === c).length})
            </button>
          ))}
        </div>
        <div className="hint" style={{ marginBottom: 12 }}>Confirme a categoria em Editar após conferir o PDF. Documentos pendentes ajudam a buscar oportunidades, mas não comprovam requisitos na matriz.</div>
        {error && <ErrorBox msg={error} onRetry={() => reload()} />}
        {loading && !lista ? (
          <Loading />
        ) : filtrados.length === 0 ? (
          <Empty titulo="Nenhum atestado neste filtro">Altere o filtro ou envie um PDF.</Empty>
        ) : (
          <div className="cert-grid">
            {filtrados.map((a) => (
              <article key={a.id} className="cert-card">
                <div className="cert-top">
                  <div className="cert-title">{a.titulo || a.arquivo_nome}</div>
                  {a.status === "pronto" && <span className="badge green">✓ Pronto</span>}
                  {a.status === "processando" && (
                    <span className="badge blue">
                      <span className="spinner" style={{ width: 11, height: 11, borderWidth: 2 }} /> Lendo
                    </span>
                  )}
                  {a.status === "erro" && <span className="badge red">Erro</span>}
                </div>
                <div><span className={`badge ${a.categoria_acervo === "acervo_tecnico_com_cat" ? "green" : a.categoria_acervo === "acervo_tecnico_sem_cat" ? "blue" : "yellow"}`}>{CATEGORIAS[a.categoria_acervo ?? "pendente"]}</span></div>
                <div className="cert-meta">
                  {a.numero_cat ? `CAT ${a.numero_cat} · ` : ""}
                  {a.contratante || "—"}
                  {a.cidade ? ` · ${a.cidade}/${a.uf ?? ""}` : ""}
                  <br />
                  {a.data_inicio || a.data_fim ? `${data(a.data_inicio)} a ${data(a.data_fim)}` : ""}
                  {a.valor ? ` · ${moeda(a.valor)}` : ""}
                  {a.paginas_ocr > 0 && <> · {a.paginas_ocr} pág. escaneada(s) lida(s) por IA</>}
                </div>
                {a.objeto && <p className="small clamp3">{a.objeto}</p>}
                {a.status === "erro" && <p className="small" style={{ color: "var(--red)" }}>{a.erro}</p>}
                <div className="tags">
                  {a.tags.map((t) => (
                    <span key={t} className="tag">
                      {t}
                    </span>
                  ))}
                </div>
                {a.palavras_chave.length > 0 && <div className="small muted">🔎 Busca no PNCP: {a.palavras_chave.join(" · ")}</div>}
                {a.atividades.length > 0 && (
                  <details className="explain">
                    <summary>{a.atividades.length} atividade(s) com quantitativos</summary>
                    <div className="explain-body">
                      <ul>
                        {a.atividades.map((at, i) => (
                          <li key={i}>
                            {at.descricao}
                            {at.quantidade != null ? ` — ${at.quantidade.toLocaleString("pt-BR")} ${at.unidade ?? ""}` : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </details>
                )}
                <div className="cert-actions">
                  <button className="btn ghost" onClick={() => setEditando(a)}>
                    Editar
                  </button>
                  <button className="btn ghost" onClick={() => abrirPdf(a)}>
                    PDF
                  </button>
                  <button className="btn ghost" onClick={() => verTexto(a)}>
                    Texto
                  </button>
                  <button className="btn ghost" onClick={() => reprocessar(a)} disabled={a.status === "processando"}>
                    Reler
                  </button>
                  <button className="btn danger-outline" onClick={() => excluir(a)}>
                    Excluir
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </Panel>

      {editando && (
        <EditarAtestado
          a={editando}
          onClose={() => setEditando(null)}
          onSalvo={() => {
            setEditando(null);
            reload(true);
          }}
        />
      )}
      {vendo && (
        <Modal titulo={`Texto extraído — ${vendo.titulo || vendo.arquivo_nome}`} onClose={() => setVendo(null)}>
          <pre className="log" style={{ maxHeight: "65vh", background: "#f8fafc", color: "#0f172a" }}>
            {vendo.texto_extraido || "(sem texto)"}
          </pre>
        </Modal>
      )}
    </>
  );
}

function numBR(s: string): number | null {
  const t = s.trim();
  if (!t) return null;
  const n = t.includes(",") ? Number(t.replace(/\./g, "").replace(",", ".")) : Number(t);
  return isNaN(n) ? null : n;
}

function atividadesParaTexto(ats: Atividade[]): string {
  return ats.map((a) => [a.descricao, a.quantidade ?? "", a.unidade ?? ""].join(" | ")).join("\n");
}

function textoParaAtividades(t: string): Atividade[] {
  return t
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const [descricao, q, unidade] = l.split("|").map((x) => x.trim());
      return { descricao, quantidade: q ? numBR(q) : null, unidade: unidade || null };
    });
}

function EditarAtestado({ a, onClose, onSalvo }: { a: Atestado; onClose: () => void; onSalvo: () => void }) {
  const toast = useToast();
  const [f, setF] = useState({
    titulo: a.titulo || "",
    numero_cat: a.numero_cat || "",
    categoria_acervo: a.categoria_acervo ?? "pendente",
    profissional: a.profissional || "",
    empresa_contratada: a.empresa_contratada || "",
    contratante: a.contratante || "",
    objeto: a.objeto || "",
    data_inicio: a.data_inicio || "",
    data_fim: a.data_fim || "",
    cidade: a.cidade || "",
    uf: a.uf || "",
    valor: a.valor?.toString() || "",
    tags: a.tags.join(", "),
    palavras_chave: a.palavras_chave.join(", "),
    atividades: atividadesParaTexto(a.atividades),
  });
  const [salvando, setSalvando] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const salvar = async (ev: FormEvent) => {
    ev.preventDefault();
    setSalvando(true);
    const lista = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
    try {
      await api(`/atestados/${a.id}`, {
        method: "PATCH",
        body: json({
          ...f,
          numero_cat: f.numero_cat.trim() || null,
          uf: f.uf ? f.uf.toUpperCase().slice(0, 2) : null,
          valor: numBR(f.valor),
          data_inicio: f.data_inicio || null,
          data_fim: f.data_fim || null,
          tags: lista(f.tags),
          palavras_chave: lista(f.palavras_chave),
          atividades: textoParaAtividades(f.atividades),
        }),
      });
      toast("Atestado salvo");
      onSalvo();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setSalvando(false);
    }
  };

  return (
    <Modal titulo="Editar atestado" onClose={onClose}>
      <form onSubmit={salvar}>
        <div className="form-row">
          <div className="field">
            <label>Título do card</label>
            <input value={f.titulo} onChange={set("titulo")} />
          </div>
          <div className="field">
            <label>Nº da CAT (se houver)</label>
            <input value={f.numero_cat} onChange={set("numero_cat")} />
          </div>
          <div className="field">
            <label>Categoria confirmada no PDF</label>
            <select value={f.categoria_acervo} onChange={set("categoria_acervo")}>
              {(Object.keys(CATEGORIAS) as CategoriaAcervo[]).map((c) => <option key={c} value={c}>{CATEGORIAS[c]}</option>)}
            </select>
            <div className="hint">Com CAT exige número e conferência do documento. Sem CAT não admite número de CAT.</div>
          </div>
          <div className="field">
            <label>Contratante</label>
            <input value={f.contratante} onChange={set("contratante")} />
          </div>
          <div className="field">
            <label>Empresa contratada</label>
            <input value={f.empresa_contratada} onChange={set("empresa_contratada")} />
          </div>
          <div className="field">
            <label>Profissional (responsável técnico)</label>
            <input value={f.profissional} onChange={set("profissional")} />
          </div>
          <div className="field">
            <label>Valor (R$)</label>
            <input value={f.valor} onChange={set("valor")} inputMode="decimal" />
          </div>
          <div className="field">
            <label>Início (AAAA-MM-DD)</label>
            <input value={f.data_inicio} onChange={set("data_inicio")} />
          </div>
          <div className="field">
            <label>Fim (AAAA-MM-DD)</label>
            <input value={f.data_fim} onChange={set("data_fim")} />
          </div>
          <div className="field">
            <label>Cidade</label>
            <input value={f.cidade} onChange={set("cidade")} />
          </div>
          <div className="field">
            <label>UF</label>
            <input value={f.uf} onChange={set("uf")} maxLength={2} />
          </div>
        </div>
        <div className="field">
          <label>Objeto</label>
          <textarea value={f.objeto} onChange={set("objeto")} style={{ minHeight: 80 }} />
        </div>
        <div className="field">
          <label>Atividades — uma por linha: descrição | quantidade | unidade</label>
          <textarea className="mono" value={f.atividades} onChange={set("atividades")} />
        </div>
        <div className="field">
          <label>Palavras-chave de busca no PNCP (separadas por vírgula)</label>
          <input value={f.palavras_chave} onChange={set("palavras_chave")} />
          <div className="hint">Estes termos alimentam a busca automática de editais.</div>
        </div>
        <div className="field">
          <label>Tags / áreas técnicas (separadas por vírgula)</label>
          <input value={f.tags} onChange={set("tags")} />
        </div>
        <div className="btns">
          <button className="btn primary" disabled={salvando}>
            {salvando ? "Salvando…" : "Salvar"}
          </button>
          <button type="button" className="btn ghost" onClick={onClose}>
            Cancelar
          </button>
        </div>
      </form>
    </Modal>
  );
}

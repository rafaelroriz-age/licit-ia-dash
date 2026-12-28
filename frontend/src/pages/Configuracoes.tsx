import { useEffect, useState, type FormEvent } from "react";
import { api, json, type FonteWeb, type Perfil } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { ErrorBox, Loading, Panel } from "../components/ui";
import { useToast } from "../components/Toast";

const lista = (s: string) => s.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);

export default function Configuracoes() {
  const toast = useToast();
  const perfil = useAsync(() => api<Perfil>("/perfil"), []);
  const termosPerfil = useAsync(() => api<{ atestados: number; termos: string[] }>("/perfil/termos"), []);
  const [f, setF] = useState<null | { ufs: string; extras: string; excluidas: string; usar: boolean; score: number; pre: number; maxPalavras: number; maxAnalises: number; diarios: boolean; fontes: FonteWeb[] }>(null);
  const [nova, setNova] = useState<FonteWeb>({ nome: "", url: "", uf: "" });
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    const p = perfil.data;
    if (p)
      setF({
        ufs: p.ufs.join(", "),
        extras: p.palavras_chave_extra.join("\n"),
        excluidas: p.palavras_excluidas.join("\n"),
        usar: p.usar_palavras_atestados,
        score: p.score_minimo,
        pre: p.pre_score_minimo,
        maxPalavras: p.max_palavras_busca,
        maxAnalises: p.max_analises_por_sync,
        diarios: p.usar_diarios,
        fontes: p.fontes_web || [],
      });
  }, [perfil.data]);

  if (perfil.error) return <ErrorBox msg={perfil.error} onRetry={() => perfil.reload()} />;
  if (!f) return <Loading />;


  const adicionarFonte = () => {
    const url = nova.url.trim();
    if (!/^https?:\/\/\S+$/.test(url) || nova.nome.trim().length < 2) {
      toast("Informe um nome e um endereço começando com http:// ou https://", true);
      return;
    }
    if (f.fontes.some((x) => x.url === url)) {
      toast("Esta página já está cadastrada", true);
      return;
    }
    setF({ ...f, fontes: [...f.fontes, { nome: nova.nome.trim(), url, uf: nova.uf?.trim().toUpperCase() || null }] });
    setNova({ nome: "", url: "", uf: "" });
  };

  const salvar = async (ev: FormEvent) => {
    ev.preventDefault();
    setSalvando(true);
    try {
      await api<Perfil>("/perfil", {
        method: "PUT",
        body: json({
          ufs: lista(f.ufs).map((u) => u.toUpperCase()),
          palavras_chave_extra: lista(f.extras),
          palavras_excluidas: lista(f.excluidas),
          usar_palavras_atestados: f.usar,
          score_minimo: Number(f.score),
          pre_score_minimo: Number(f.pre),
          max_palavras_busca: Number(f.maxPalavras),
          max_analises_por_sync: Number(f.maxAnalises),
          usar_diarios: f.diarios,
          fontes_web: f.fontes,
        }),
      });
      toast("Perfil salvo. Vale para a próxima busca.");
      perfil.reload(true);
      termosPerfil.reload(true);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setSalvando(false);
    }
  };

  return (
    <form onSubmit={salvar}>
      <Panel titulo="Onde e o que buscar" step="1">
        <div className="field">
          <label>UFs de interesse (separadas por vírgula; vazio = Brasil todo)</label>
          <input value={f.ufs} onChange={(e) => setF({ ...f, ufs: e.target.value })} placeholder="GO, TO, DF" />
        </div>
        <div className="field">
          <label>
            <input type="checkbox" checked={f.usar} onChange={(e) => setF({ ...f, usar: e.target.checked })} style={{ width: "auto", marginRight: 8 }} />
            Gerar consultas a partir dos objetos, atividades, palavras-chave e tags dos atestados
          </label>
          <div className="hint">O pré-filtro pelo acervo permanece ativo mesmo quando as consultas são apenas manuais.</div>
          {termosPerfil.data && (
            <div className="hint">
              <b>Consultas do perfil salvo ({termosPerfil.data.termos.length})</b> · {termosPerfil.data.atestados} atestados processados
              <div>{termosPerfil.data.termos.join(" · ") || "Nenhum termo disponível. Revise seu acervo e salve o perfil."}</div>
            </div>
          )}
          {termosPerfil.error && <div className="hint">Não foi possível carregar as consultas do perfil salvo.</div>}
        </div>
        <div className="form-row">
          <div className="field">
            <label>Palavras-chave extras (uma por linha)</label>
            <textarea value={f.extras} onChange={(e) => setF({ ...f, extras: e.target.value })} placeholder="supervisão de obras&#10;saneamento" />
          </div>
          <div className="field">
            <label>Ignorar editais cujo objeto contém (uma por linha)</label>
            <textarea value={f.excluidas} onChange={(e) => setF({ ...f, excluidas: e.target.value })} />
          </div>
        </div>
      </Panel>
      <Panel titulo="Outras fontes além do PNCP" step="2" sub="Os avisos encontrados aparecem em Licitações → Outras fontes. Salve o perfil depois de alterar.">
        <div className="field">
          <label>
            <input type="checkbox" checked={f.diarios} onChange={(e) => setF({ ...f, diarios: e.target.checked })} style={{ width: "auto", marginRight: 8 }} />
            Buscar avisos de licitação nos diários oficiais municipais (Querido Diário), nas UFs acima
          </label>
          <div className="hint">
            Cobre municípios que publicam no diário oficial e ainda não levam todos os avisos ao PNCP. Só os termos técnicos de busca são enviados. O aviso não traz as exigências de
            habilitação: anexe o PDF do edital para a análise completa.
          </div>
        </div>
        <div className="field">
          <label>Páginas de licitação monitoradas (prefeituras, órgãos, portais estaduais)</label>
          {f.fontes.length === 0 ? (
            <div className="hint">Nenhuma página cadastrada.</div>
          ) : (
            <div className="list">
              {f.fontes.map((x) => (
                <div key={x.url} className="list-item" style={{ alignItems: "center" }}>
                  <div className="li-main">
                    <div className="li-title">
                      {x.nome} {x.uf && <span className="badge neutral">{x.uf}</span>}
                    </div>
                    <div className="li-meta">{x.url}</div>
                  </div>
                  <button type="button" className="btn danger-outline" onClick={() => setF({ ...f, fontes: f.fontes.filter((y) => y.url !== x.url) })}>
                    Remover
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="form-row" style={{ marginTop: 10 }}>
            <div className="field">
              <label>Nome</label>
              <input value={nova.nome} onChange={(e) => setNova({ ...nova, nome: e.target.value })} placeholder="Prefeitura de Anápolis" />
            </div>
            <div className="field">
              <label>Endereço da página de licitações</label>
              <input value={nova.url} onChange={(e) => setNova({ ...nova, url: e.target.value })} placeholder="https://www.exemplo.go.gov.br/licitacoes" />
            </div>
            <div className="field">
              <label>UF (opcional)</label>
              <input value={nova.uf || ""} maxLength={2} onChange={(e) => setNova({ ...nova, uf: e.target.value })} />
            </div>
          </div>
          <button type="button" className="btn ghost" onClick={adicionarFonte}>
            Adicionar página
          </button>
          <div className="hint">
            A leitura segue o robots.txt de cada site: se o site não permitir leitura automática, a busca registra o aviso e pula a página. Quando a linha da página aponta para o PDF
            do edital, ele é baixado e analisado por completo.
          </div>
        </div>
      </Panel>
      <Panel titulo="Critérios de aderência" step="3">
        <div className="form-row">
          <div className="field">
            <label>Score mínimo para aparecer como aderente (%)</label>
            <input type="number" min={0} max={100} value={f.score} onChange={(e) => setF({ ...f, score: Number(e.target.value) })} />
            <div className="hint">Padrão 70%: alta ≥ 90%, com ressalvas 70–89%.</div>
          </div>
          <div className="field">
            <label>Pré-filtro de escopo (aderência mínima, %) antes de usar IA</label>
            <input type="number" min={0} max={100} value={f.pre} onChange={(e) => setF({ ...f, pre: Number(e.target.value) })} />
            <div className="hint">
              Só editais compatíveis com as atividades/instalações comprovadas nos atestados avançam para a IA. Mais baixo = mais
              editais analisados (mais lento); padrão 45%.
            </div>
          </div>
          <div className="field">
            <label>Máximo de consultas técnicas por busca</label>
            <input type="number" min={1} max={40} value={f.maxPalavras} onChange={(e) => setF({ ...f, maxPalavras: Number(e.target.value) })} />
          </div>
          <div className="field">
            <label>Máximo de análises de IA por busca</label>
            <input type="number" min={0} max={60} value={f.maxAnalises} onChange={(e) => setF({ ...f, maxAnalises: Number(e.target.value) })} />
            <div className="hint">Os demais candidatos ficam na fila para a próxima busca.</div>
          </div>
        </div>
        <button className="btn primary" disabled={salvando}>
          {salvando ? "Salvando…" : "Salvar perfil"}
        </button>
      </Panel>
    </form>
  );
}

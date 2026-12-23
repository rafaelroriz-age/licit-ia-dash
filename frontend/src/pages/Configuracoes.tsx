import { useEffect, useState, type FormEvent } from "react";
import { api, json, type Perfil } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { ErrorBox, Loading, Panel } from "../components/ui";
import { useToast } from "../components/Toast";

const lista = (s: string) => s.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);

export default function Configuracoes() {
  const toast = useToast();
  const perfil = useAsync(() => api<Perfil>("/perfil"), []);
  const termosPerfil = useAsync(() => api<{ atestados: number; termos: string[] }>("/perfil/termos"), []);
  const [f, setF] = useState<null | { ufs: string; extras: string; excluidas: string; usar: boolean; score: number; pre: number; maxPalavras: number; maxAnalises: number }>(null);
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
      });
  }, [perfil.data]);

  if (perfil.error) return <ErrorBox msg={perfil.error} onRetry={() => perfil.reload()} />;
  if (!f) return <Loading />;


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
        }),
      });
      toast("Perfil salvo. Vale para a próxima busca no PNCP.");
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
      <Panel titulo="Onde e o que buscar no PNCP" step="1">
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
      <Panel titulo="Critérios de aderência" step="2">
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

import { useState, type FormEvent } from "react";
import { api, json, setUsuario as salvarUsuario } from "../lib/api";

export default function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [usuario, setUsuario] = useState("admin");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      const r = await api<{ token: string; usuario: string; nome?: string | null; perfil?: string }>("/auth/login", {
        method: "POST",
        body: json({ usuario, senha }),
      });
      salvarUsuario({ usuario: r.usuario, nome: r.nome ?? null, perfil: r.perfil ?? "usuario" });
      onLogin(r.token);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={enviar}>
        <span className="brand-mark" aria-hidden="true">ML</span>
        <h1>Match Licitações IA</h1>
        <p>Licitações do PNCP filtradas pelo seu acervo técnico.</p>
        {erro && <div className="async-banner error">{erro}</div>}
        <div className="field">
          <label htmlFor="u">Usuário</label>
          <input id="u" value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" required />
        </div>
        <div className="field">
          <label htmlFor="s">Senha</label>
          <input id="s" type="password" value={senha} onChange={(e) => setSenha(e.target.value)} autoComplete="current-password" required />
        </div>
        <button className="btn primary btn-block" disabled={enviando}>
          {enviando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </div>
  );
}

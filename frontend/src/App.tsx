import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { API_URL, getToken, getUsuario, setOnUnauthorized, setToken, setUsuario } from "./lib/api";
import { ToastProvider } from "./components/Toast";
import SupabaseBanner from "./components/SupabaseBanner";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Atestados from "./pages/Atestados";
import Editais from "./pages/Editais";
import EditalDetalhe from "./pages/EditalDetalhe";
import Prazos from "./pages/Prazos";
import Configuracoes from "./pages/Configuracoes";

const NAV = [
  { to: "/", label: "Dashboard", icon: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z", end: true },
  { to: "/editais", label: "Licitações", icon: "M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" },
  { to: "/atestados", label: "Acervo técnico", icon: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" },
  { to: "/prazos", label: "Prazos", icon: "M12 8v4l3 3M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z" },
  { to: "/configuracoes", label: "Configurações", icon: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 15H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9 4.6V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 9h.1a2 2 0 1 1 0 4H21a1.7 1.7 0 0 0-1.6 2z" },
];

const TITULOS: Record<string, string> = {
  "/": "Visão geral",
  "/editais": "Licitações encontradas",
  "/atestados": "Acervo técnico (atestados / CATs)",
  "/prazos": "Prazos e cronogramas",
  "/configuracoes": "Perfil de busca",
};

function useServidorAcordado() {
  const [acordado, setAcordado] = useState<boolean | null>(null);
  useEffect(() => {
    let vivo = true;
    let tentativas = 0;
    const ping = async () => {
      try {
        const r = await fetch(`${API_URL}/api/health`);
        if (r.ok) {
          if (vivo) setAcordado(true);
          return;
        }
      } catch {
        /* dormindo */
      }
      tentativas += 1;
      if (vivo) {
        setAcordado(false);
        if (tentativas < 40) setTimeout(ping, 3000);
      }
    };
    ping();
    return () => {
      vivo = false;
    };
  }, []);
  return acordado;
}

function iniciais(nome: string): string {
  const partes = nome.replace(/[._-]+/g, " ").trim().split(/\s+/).filter(Boolean);
  if (!partes.length) return "US";
  if (partes.length === 1) return partes[0].slice(0, 2).toUpperCase();
  return (partes[0][0] + partes[partes.length - 1][0]).toUpperCase();
}

export default function App() {
  const [token, setTok] = useState(getToken());
  const [usuario, setUsuarioState] = useState(getUsuario());
  const navigate = useNavigate();
  const location = useLocation();
  const acordado = useServidorAcordado();

  useEffect(() => {
    setOnUnauthorized(() => {
      setTok(null);
      setUsuarioState(null);
      navigate("/login");
    });
  }, [navigate]);

  const sair = () => {
    setToken(null);
    setUsuario(null);
    setUsuarioState(null);
    setTok(null);
    navigate("/login");
  };

  const aoEntrar = (t: string) => {
    setToken(t);
    setTok(t);
    setUsuarioState(getUsuario());
    navigate("/");
  };

  const banner =
    acordado === false ? (
      <div className="wake-banner" role="status">
        <span className="spinner" /> Acordando o servidor gratuito… (até ~1 minuto na primeira visita)
      </div>
    ) : null;

  if (!token) {
    return (
      <ToastProvider>
        <Routes>
          <Route path="*" element={<Login onLogin={aoEntrar} />} />
        </Routes>
        {banner}
      </ToastProvider>
    );
  }

  const base = "/" + (location.pathname.split("/")[1] || "");
  const titulo = TITULOS[base] || "Match Licitações IA";

  return (
    <ToastProvider>
      <a className="skip-link" href="#main">
        Pular para o conteúdo principal
      </a>
      <div className="shell">
        <aside className="sidebar" aria-label="Navegação principal">
          <div className="sidebar-brand">
            <span className="brand-mark" aria-hidden="true">ML</span>
            <div>
              <strong>Match Licitações</strong>
              <small>IA · PNCP × Acervo</small>
            </div>
          </div>
          <nav className="sidebar-nav">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
                <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d={n.icon} />
                </svg>
                <span>{n.label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="sidebar-footer">
            <button className="btn ghost btn-block" onClick={sair}>
              Sair
            </button>
          </div>
        </aside>
        <div className="content-col">
          <header className="app-header">
            <div className="header-title">
              <span className="eyebrow">Match Licitações IA</span>
              <h1>{titulo}</h1>
            </div>
            <div className="header-actions">
              <span className="status-pill">
                <span className="dot" /> Fonte: PNCP
              </span>
              <span className="user-chip" title={usuario ? `${usuario.nome || usuario.usuario} (${usuario.usuario})` : "Usuário"}>
                {usuario ? iniciais(usuario.nome || usuario.usuario) : "US"}
              </span>
            </div>
          </header>
          <main id="main" className="page">
            <SupabaseBanner onRecovered={() => window.location.reload()} />
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/editais" element={<Editais />} />
              <Route path="/editais/:id" element={<EditalDetalhe />} />
              <Route path="/atestados" element={<Atestados />} />
              <Route path="/prazos" element={<Prazos />} />
              <Route path="/configuracoes" element={<Configuracoes />} />
              <Route path="*" element={<Navigate to="/" />} />
            </Routes>
          </main>
        </div>
      </div>
      {banner}
    </ToastProvider>
  );
}

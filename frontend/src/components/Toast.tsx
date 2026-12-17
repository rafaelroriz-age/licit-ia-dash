import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type Toast = { msg: string; erro?: boolean } | null;
const Ctx = createContext<(msg: string, erro?: boolean) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast>(null);
  const show = useCallback((msg: string, erro = false) => {
    setToast({ msg, erro });
    window.setTimeout(() => setToast(null), erro ? 7000 : 3500);
  }, []);
  return (
    <Ctx.Provider value={show}>
      {children}
      {toast && (
        <div className={`toast ${toast.erro ? "error" : ""}`} role="status" aria-live="polite">
          {toast.msg}
        </div>
      )}
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);

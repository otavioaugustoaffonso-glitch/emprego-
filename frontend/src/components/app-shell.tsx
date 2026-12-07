"use client";

import clsx from "clsx";
import {
  BarChart3,
  Bell,
  Briefcase,
  ClipboardList,
  Database,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sparkles,
  Sun,
  Timer,
  UserRound,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { get, post } from "@/lib/api";

interface User {
  id: number;
  name: string;
  email: string;
  timezone: string;
}

const NAV = [
  { href: "/", label: "Painel", icon: LayoutDashboard },
  { href: "/vagas", label: "Vagas", icon: Briefcase },
  { href: "/busca-manual", label: "Busca manual", icon: Search },
  { href: "/buscas", label: "Buscas automáticas", icon: Timer },
  { href: "/candidaturas", label: "Candidaturas", icon: ClipboardList },
  { href: "/perfil", label: "Meu perfil", icon: UserRound },
  { href: "/notificacoes", label: "Notificações", icon: Bell },
  { href: "/relatorios", label: "Relatórios", icon: BarChart3 },
  { href: "/fontes", label: "Fontes de vagas", icon: Database },
  { href: "/configuracoes", label: "Configurações", icon: Settings },
];

type Toast = { id: number; text: string; tone: "success" | "error" | "info" };
const ToastCtx = createContext<(text: string, tone?: Toast["tone"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
const UserCtx = createContext<User | null>(null);
export const useUser = () => useContext(UserCtx);

export function toggleTheme() {
  const dark = !document.documentElement.classList.contains("dark");
  document.documentElement.classList.toggle("dark", dark);
  localStorage.setItem("jf-theme", dark ? "dark" : "light");
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((text: string, tone: Toast["tone"] = "success") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);

  useEffect(() => {
    get<User>("/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  useEffect(() => {
    if (!user) return;
    const load = () => get<{ items: { read: boolean }[] }>("/notifications?unread=true").then((d) => setUnread(d.items.length)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, [user, pathname]);

  const logout = async () => {
    await post("/auth/logout");
    router.replace("/login");
  };

  if (!user) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">Carregando…</div>;
  }

  return (
    <UserCtx.Provider value={user}>
      <ToastCtx.Provider value={toast}>
        <div className="flex min-h-screen">
          <aside
            className={clsx(
              "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform dark:border-slate-800 dark:bg-slate-900 lg:translate-x-0",
              open ? "translate-x-0" : "-translate-x-full",
            )}
          >
            <div className="flex h-16 items-center gap-2 px-5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-bold leading-tight">JobFinder AI</div>
                <div className="text-[11px] text-slate-500">Recrutador pessoal</div>
              </div>
              <button className="btn-ghost ml-auto p-1 lg:hidden" onClick={() => setOpen(false)} aria-label="Fechar menu">
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
              {NAV.map(({ href, label, icon: Icon }) => {
                const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
                return (
                  <Link
                    key={href}
                    href={href}
                    onClick={() => setOpen(false)}
                    className={clsx(
                      "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
                      active ? "bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200" : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800",
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                    {href === "/notificacoes" && unread > 0 && (
                      <span className="ml-auto rounded-full bg-brand-600 px-1.5 text-[11px] font-semibold text-white">{unread > 99 ? "99+" : unread}</span>
                    )}
                  </Link>
                );
              })}
            </nav>
            <div className="border-t border-slate-200 p-3 dark:border-slate-800">
              <div className="mb-2 truncate px-2 text-xs text-slate-500">
                <div className="font-medium text-slate-700 dark:text-slate-200">{user.name}</div>
                {user.email}
              </div>
              <div className="flex gap-1">
                <button className="btn-ghost flex-1" onClick={toggleTheme} aria-label="Alternar tema">
                  <Sun className="hidden h-4 w-4 dark:block" />
                  <Moon className="h-4 w-4 dark:hidden" />
                  Tema
                </button>
                <button className="btn-ghost flex-1" onClick={logout}>
                  <LogOut className="h-4 w-4" /> Sair
                </button>
              </div>
            </div>
          </aside>
          {open && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setOpen(false)} />}
          <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
            <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/80 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80 lg:hidden">
              <button className="btn-ghost p-1.5" onClick={() => setOpen(true)} aria-label="Abrir menu">
                <Menu className="h-5 w-5" />
              </button>
              <span className="font-semibold">JobFinder AI</span>
              <Link href="/notificacoes" className="btn-ghost relative ml-auto p-1.5" aria-label="Notificações">
                <Bell className="h-5 w-5" />
                {unread > 0 && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-brand-600" />}
              </Link>
            </header>
            <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
            <footer className="px-8 pb-6 text-xs text-slate-400">
              <FileText className="mr-1 inline h-3 w-3" />
              Vagas reais coletadas de fontes públicas e APIs autorizadas. Informações não disponíveis na fonte são exibidas como “não informado”.
            </footer>
          </div>
        </div>
        <div className="fixed bottom-4 right-4 z-50 space-y-2">
          {toasts.map((t) => (
            <div
              key={t.id}
              role="status"
              className={clsx(
                "max-w-sm rounded-lg px-4 py-3 text-sm text-white shadow-lg",
                t.tone === "error" ? "bg-rose-600" : t.tone === "info" ? "bg-slate-800" : "bg-emerald-600",
              )}
            >
              {t.text}
            </div>
          ))}
        </div>
      </ToastCtx.Provider>
    </UserCtx.Provider>
  );
}

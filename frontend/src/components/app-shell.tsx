"use client";

import clsx from "clsx";
import {
  Bell,
  Briefcase,
  ChartColumn,
  ChevronsUpDown,
  AlertCircle,
  CircleCheck,
  Database,
  Info,
  SquareKanban,
  LayoutGrid,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  Timer,
  UserRound,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { get, post } from "@/lib/api";

interface User {
  id: number;
  name: string;
  email: string;
  timezone: string;
}

type NavItem = { href: string; label: string; icon: typeof Bell };
const NAV: { group?: string; items: NavItem[] }[] = [
  {
    items: [
      { href: "/", label: "Visão geral", icon: LayoutGrid },
      { href: "/vagas", label: "Vagas", icon: Briefcase },
      { href: "/candidaturas", label: "Candidaturas", icon: SquareKanban },
      { href: "/notificacoes", label: "Notificações", icon: Bell },
    ],
  },
  {
    group: "Busca",
    items: [
      { href: "/busca-manual", label: "Pesquisar", icon: Search },
      { href: "/buscas", label: "Agendamentos", icon: Timer },
      { href: "/fontes", label: "Fontes", icon: Database },
    ],
  },
  {
    group: "Conta",
    items: [
      { href: "/perfil", label: "Perfil profissional", icon: UserRound },
      { href: "/relatorios", label: "Relatórios", icon: ChartColumn },
      { href: "/configuracoes", label: "Configurações", icon: Settings },
    ],
  },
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

function initials(name: string) {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] || "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase() || "?";
}

function Mark() {
  return (
    <span className="flex h-6 w-6 items-center justify-center rounded-[5px] bg-primary text-on-primary" aria-hidden>
      <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <circle cx="7" cy="7" r="3.6" />
        <path d="M9.8 9.8 13 13" />
      </svg>
    </span>
  );
}

function UserMenu({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-hover"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-subtle text-2xs font-semibold text-ink-2 ring-1 ring-line">{initials(user.name)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-13 font-medium">{user.name}</span>
          <span className="block truncate text-2xs text-ink-3">{user.email}</span>
        </span>
        <ChevronsUpDown className="h-3.5 w-3.5 text-ink-3" />
      </button>
      {open && (
        <div role="menu" className="absolute inset-x-0 bottom-full mb-1 animate-slide-up rounded-lg border border-line bg-surface p-1 shadow-pop">
          <button role="menuitem" className="flex h-8 w-full items-center gap-2 rounded-md px-2 text-13 text-ink-2 hover:bg-hover hover:text-ink" onClick={() => { toggleTheme(); setOpen(false); }}>
            <Moon className="h-4 w-4 dark:hidden" />
            <Sun className="hidden h-4 w-4 dark:block" />
            <span className="dark:hidden">Tema escuro</span>
            <span className="hidden dark:inline">Tema claro</span>
          </button>
          <Link role="menuitem" href="/configuracoes" onClick={() => setOpen(false)} className="flex h-8 items-center gap-2 rounded-md px-2 text-13 text-ink-2 hover:bg-hover hover:text-ink">
            <Settings className="h-4 w-4" /> Configurações
          </Link>
          <div className="my-1 border-t border-line" />
          <button role="menuitem" className="flex h-8 w-full items-center gap-2 rounded-md px-2 text-13 text-ink-2 hover:bg-hover hover:text-ink" onClick={onLogout}>
            <LogOut className="h-4 w-4" /> Sair
          </button>
        </div>
      )}
    </div>
  );
}

const TOAST_ICON = { success: CircleCheck, error: AlertCircle, info: Info };

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((text: string, tone: Toast["tone"] = "success") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, text, tone }]);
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
    return (
      <div className="flex min-h-screen items-center justify-center">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-line-strong border-t-ink-2" role="status" aria-label="Carregando" />
      </div>
    );
  }

  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  const current = NAV.flatMap((g) => g.items).find((i) => isActive(i.href));

  return (
    <UserCtx.Provider value={user}>
      <ToastCtx.Provider value={toast}>
        <div className="flex min-h-screen">
          <aside
            className={clsx(
              "fixed inset-y-0 left-0 z-40 flex w-[248px] flex-col border-r border-line bg-canvas transition-transform duration-200 ease-out lg:w-[232px] lg:translate-x-0",
              open ? "translate-x-0 shadow-pop" : "-translate-x-full",
            )}
          >
            <div className="flex h-12 items-center gap-2 px-4">
              <Mark />
              <span className="text-13 font-semibold tracking-tight">JobFinder</span>
              <button className="btn-icon ml-auto h-7 w-7 lg:hidden" onClick={() => setOpen(false)} aria-label="Fechar menu">
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto px-2 pb-4 pt-1">
              {NAV.map((g, gi) => (
                <div key={gi} className={gi ? "mt-5" : ""}>
                  {g.group && <div className="mb-1 px-2 text-2xs font-medium text-ink-3">{g.group}</div>}
                  <ul className="space-y-px">
                    {g.items.map(({ href, label, icon: Icon }) => {
                      const active = isActive(href);
                      return (
                        <li key={href}>
                          <Link
                            href={href}
                            onClick={() => setOpen(false)}
                            aria-current={active ? "page" : undefined}
                            className={clsx(
                              "flex h-8 items-center gap-2.5 rounded-md px-2 text-13 transition-colors duration-100",
                              active ? "bg-hover font-medium text-ink" : "text-ink-2 hover:bg-subtle hover:text-ink",
                            )}
                          >
                            <Icon className={clsx("h-4 w-4", active ? "text-ink" : "text-ink-3")} />
                            {label}
                            {href === "/notificacoes" && unread > 0 && (
                              <span className="ml-auto min-w-5 rounded px-1 text-center text-2xs font-medium tabular-nums text-ink-2 ring-1 ring-line-strong">
                                {unread > 99 ? "99+" : unread}
                              </span>
                            )}
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </nav>
            <div className="border-t border-line p-2">
              <UserMenu user={user} onLogout={logout} />
            </div>
          </aside>
          {open && <div className="fixed inset-0 z-30 animate-fade-in bg-black/25 lg:hidden" onClick={() => setOpen(false)} />}

          <div className="flex min-w-0 flex-1 flex-col lg:pl-[232px]">
            <header className="sticky top-0 z-20 flex h-12 items-center gap-2 border-b border-line bg-canvas/90 px-3 backdrop-blur-sm lg:hidden">
              <button className="btn-icon" onClick={() => setOpen(true)} aria-label="Abrir menu">
                <Menu className="h-[18px] w-[18px]" />
              </button>
              <span className="text-13 font-medium">{current?.label || "JobFinder"}</span>
              <Link href="/notificacoes" className="btn-icon relative ml-auto" aria-label="Notificações">
                <Bell className="h-[18px] w-[18px]" />
                {unread > 0 && <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-accent" />}
              </Link>
            </header>
            <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 pb-10 pt-5 sm:px-6 lg:px-10 lg:pt-8">{children}</main>
            <footer className="mx-auto w-full max-w-[1280px] px-4 pb-6 text-2xs text-ink-3 sm:px-6 lg:px-10">
              Vagas reais de fontes públicas e APIs autorizadas. Dados ausentes na fonte aparecem como “não informado”.
            </footer>
          </div>
        </div>

        <div className="pointer-events-none fixed inset-x-3 bottom-3 z-50 flex flex-col items-end gap-2 sm:inset-x-auto sm:right-4 sm:bottom-4">
          {toasts.map((t) => {
            const Icon = TOAST_ICON[t.tone];
            return (
              <div
                key={t.id}
                role="status"
                className="pointer-events-auto flex w-full max-w-sm animate-slide-up items-start gap-2.5 rounded-lg border border-line bg-surface px-3.5 py-2.5 text-13 shadow-pop sm:w-auto sm:min-w-72"
              >
                <Icon className={clsx("mt-0.5 h-4 w-4", t.tone === "error" ? "text-danger" : t.tone === "success" ? "text-accent" : "text-ink-3")} />
                <span className="flex-1">{t.text}</span>
                <button className="-mr-1 text-ink-3 hover:text-ink" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))} aria-label="Fechar">
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      </ToastCtx.Provider>
    </UserCtx.Provider>
  );
}

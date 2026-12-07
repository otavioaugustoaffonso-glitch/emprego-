"use client";

import clsx from "clsx";
import { AlertCircle, CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { KeyboardEvent, ReactNode, useState } from "react";
import { scoreBg, scoreTone } from "@/lib/format";

/* ------------------------------------------------------------------ Layout */

export function PageHeader({ title, subtitle, actions, children }: { title: string; subtitle?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-[20px] font-semibold leading-7 tracking-[-0.015em]">{title}</h1>
        {subtitle && <p className="mt-0.5 max-w-2xl text-13 text-ink-2">{subtitle}</p>}
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** Painel com cabeçalho opcional. `flush` remove o padding (para tabelas e listas). */
export function Section({ title, description, actions, children, className, flush, bodyClassName }: {
  title?: ReactNode; description?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean; bodyClassName?: string;
}) {
  return (
    <section className={clsx("panel min-w-0", className)}>
      {(title || actions) && (
        <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line px-4 py-2">
          <div className="min-w-0">
            {title && <h2 className="text-13 font-semibold">{title}</h2>}
            {description && <p className="text-xs text-ink-3">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-1.5">{actions}</div>}
        </div>
      )}
      <div className={clsx(!flush && "p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

/** Compatibilidade com o nome antigo. */
export const Card = Section;

/** Bloco de formulário em duas colunas: rótulo/descrição à esquerda, campos à direita. */
export function FormRow({ title, description, children }: { title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <div className="grid gap-4 py-6 first:pt-0 last:pb-0 md:grid-cols-[minmax(0,240px)_1fr] md:gap-10">
      <div>
        <h3 className="text-13 font-semibold">{title}</h3>
        {description && <p className="mt-1 text-xs leading-5 text-ink-3">{description}</p>}
      </div>
      <div className="min-w-0 space-y-4">{children}</div>
    </div>
  );
}

/* ------------------------------------------------------------- Feedback */

export function Spinner({ className }: { className?: string }) {
  return (
    <svg className={clsx("animate-spin", className || "h-3.5 w-3.5")} viewBox="0 0 16 16" fill="none" aria-hidden>
      <circle cx="8" cy="8" r="6.5" stroke="currentColor" strokeOpacity="0.2" strokeWidth="2" />
      <path d="M14.5 8A6.5 6.5 0 0 0 8 1.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("animate-pulse rounded bg-subtle", className)} />;
}

export function Loading({ rows = 6 }: { rows?: number; label?: string }) {
  return (
    <div className="animate-fade-in space-y-6" aria-busy="true" aria-label="Carregando">
      <div className="space-y-2">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-4 w-80 max-w-full" />
      </div>
      <div className="panel divide-y divide-line">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="flex items-center gap-4 px-4 py-3.5">
            <Skeleton className="h-4 w-8" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="hidden h-4 w-24 sm:block" />
            <Skeleton className="hidden h-4 w-16 md:block" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function Empty({ title, children, icon, action, className }: { title: string; children?: ReactNode; icon?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={clsx("flex flex-col items-center px-6 py-12 text-center", className)}>
      {icon && <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-md border border-line bg-subtle text-ink-3">{icon}</div>}
      <p className="text-13 font-medium">{title}</p>
      {children && <div className="mt-1 max-w-sm text-13 text-ink-3">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

const ALERT = {
  info: { cls: "border-line bg-subtle text-ink-2", icon: Info },
  success: { cls: "border-accent/30 bg-accent-soft text-accent-ink", icon: CheckCircle2 },
  warn: { cls: "border-warn/30 bg-warn-soft text-warn", icon: TriangleAlert },
  error: { cls: "border-danger/30 bg-danger-soft text-danger", icon: AlertCircle },
};

export function Alert({ tone = "info", children, title }: { tone?: keyof typeof ALERT; children: ReactNode; title?: ReactNode }) {
  const { cls, icon: Icon } = ALERT[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={clsx("flex gap-2.5 rounded-md border px-3 py-2.5 text-13", cls)}>
      <Icon className="mt-0.5 h-4 w-4" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-medium">{title}</p>}
        <div className={clsx(title && "mt-0.5", "[&_a]:underline")}>{children}</div>
      </div>
    </div>
  );
}

/** Dica ao passar o mouse/focar. */
export function Tip({ label, children, side = "top" }: { label: string; children: ReactNode; side?: "top" | "bottom" }) {
  return (
    <span className="group/tip relative inline-flex">
      {children}
      <span role="tooltip"
        className={clsx(
          "pointer-events-none absolute left-1/2 z-50 -translate-x-1/2 whitespace-nowrap rounded bg-primary px-2 py-1 text-2xs font-medium text-on-primary opacity-0 transition-opacity delay-300 duration-100 group-hover/tip:opacity-100 group-focus-within/tip:opacity-100",
          side === "top" ? "bottom-full mb-1.5" : "top-full mt-1.5",
        )}>
        {label}
      </span>
    </span>
  );
}

/* ----------------------------------------------------------- Indicadores */

const BADGE_TONES = {
  gray: "border-line bg-surface text-ink-2",
  brand: "border-transparent bg-accent-soft text-accent-ink",
  green: "border-transparent bg-accent-soft text-accent-ink",
  amber: "border-transparent bg-warn-soft text-warn",
  red: "border-transparent bg-danger-soft text-danger",
  blue: "border-transparent bg-subtle text-ink",
};

export function Badge({ children, tone = "gray", className }: { children: ReactNode; tone?: keyof typeof BADGE_TONES; className?: string }) {
  return (
    <span className={clsx("inline-flex h-5 shrink-0 items-center gap-1 whitespace-nowrap rounded border px-1.5 text-2xs font-medium", BADGE_TONES[tone], className)}>
      {children}
    </span>
  );
}

/** Ponto de status + texto (para situação de fontes, vagas etc.). */
export function StatusDot({ tone, children }: { tone: "ok" | "warn" | "error" | "idle"; children: ReactNode }) {
  const dot = { ok: "bg-accent", warn: "bg-warn", error: "bg-danger", idle: "bg-line-strong" }[tone];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs text-ink-2">
      <span className={clsx("h-1.5 w-1.5 rounded-full", dot)} /> {children}
    </span>
  );
}

/** Nota de compatibilidade compacta: número + barra curta. */
export function Score({ score, className }: { score: number; className?: string }) {
  return (
    <span className={clsx("inline-flex items-center gap-2", className)} title={`Compatibilidade ${score}%`}>
      <span className={clsx("w-7 text-right text-13 font-semibold tabular-nums", scoreTone(score))}>{score}</span>
      <span className="h-1 w-8 overflow-hidden rounded-full bg-subtle">
        <span className={clsx("block h-full rounded-full", scoreBg(score))} style={{ width: `${Math.max(score, 3)}%` }} />
      </span>
    </span>
  );
}

/** Nota em destaque (detalhe da vaga). */
export function ScoreRing({ score, size = 56 }: { score: number; size?: number }) {
  return (
    <div className="flex flex-col" style={{ minWidth: size }}>
      <span className={clsx("text-[32px] font-semibold leading-none tracking-tight tabular-nums", scoreTone(score))}>
        {score}<span className="text-base font-medium text-ink-3">%</span>
      </span>
      <span className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-subtle">
        <span className={clsx("block h-full", scoreBg(score))} style={{ width: `${Math.max(score, 3)}%` }} />
      </span>
    </div>
  );
}

export function ScoreBar({ score, label, detail, weight }: { score: number | null; label: string; detail?: string; weight?: number }) {
  return (
    <div className="py-2.5">
      <div className="flex items-baseline justify-between gap-3 text-13">
        <span className="font-medium">
          {label}
          {weight != null && <span className="ml-1.5 text-2xs font-normal text-ink-3 tabular-nums">peso {weight}</span>}
        </span>
        <span className={clsx("tabular-nums", score == null ? "text-xs text-ink-3" : clsx("font-semibold", scoreTone(score)))}>
          {score == null ? "sem dados" : score}
        </span>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-subtle">
        {score != null && <div className={clsx("h-full rounded-full transition-[width] duration-500", scoreBg(score))} style={{ width: `${Math.max(score, 2)}%` }} />}
      </div>
      {detail && <p className="mt-1 text-xs text-ink-3">{detail}</p>}
    </div>
  );
}

/** Indicadores em faixa única, separados por divisórias (em vez de vários cartões). */
export function MetricStrip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={clsx("panel grid grid-cols-2 divide-line md:grid-cols-4 md:divide-x [&>*]:border-line max-md:[&>*:nth-child(n+3)]:border-t max-md:[&>*:nth-child(even)]:border-l", className)}>
      {children}
    </div>
  );
}

export function Metric({ label, value, hint, emphasis }: { label: string; value: ReactNode; hint?: ReactNode; emphasis?: boolean }) {
  return (
    <div className="min-w-0 px-4 py-3.5">
      <div className="text-xs text-ink-3">{label}</div>
      <div className={clsx("mt-1 text-2xl font-semibold leading-8 tracking-tight tabular-nums", emphasis && "text-accent-ink")}>{value}</div>
      {hint && <div className="mt-0.5 truncate text-xs text-ink-3">{hint}</div>}
    </div>
  );
}

/** Compatibilidade com o nome antigo. */
export const Stat = ({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode }) => (
  <div className="panel"><Metric label={label} value={value} hint={hint} /></div>
);

/* ------------------------------------------------------------- Formulário */

export function Field({ label, children, hint, className }: { label: string; children: ReactNode; hint?: ReactNode; className?: string }) {
  return (
    <label className={clsx("block min-w-0", className)}>
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-xs leading-5 text-ink-3">{hint}</span>}
    </label>
  );
}

/** Campo de tags: Enter ou vírgula adiciona; Backspace remove a última. */
export function TagInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string; tone?: keyof typeof BADGE_TONES }) {
  const [text, setText] = useState("");
  const add = (raw: string) => {
    const items = raw.split(/[,;\n]/).map((s) => s.trim()).filter(Boolean);
    if (!items.length) return;
    onChange(Array.from(new Set([...value, ...items])));
    setText("");
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      add(text);
    } else if (e.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  };
  return (
    <div className="input flex h-auto min-h-8 flex-wrap items-center gap-1 py-1 focus-within:border-accent focus-within:shadow-[0_0_0_3px_var(--focus)]">
      {value.map((v) => (
        <span key={v} className="inline-flex h-6 items-center gap-1 rounded border border-line bg-subtle pl-2 pr-1 text-xs text-ink">
          {v}
          <button type="button" aria-label={`Remover ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}
            className="rounded p-0.5 text-ink-3 transition-colors hover:bg-hover hover:text-ink">
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
      <input value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKey} onBlur={() => add(text)}
        placeholder={value.length ? "" : placeholder} className="h-6 min-w-[120px] flex-1 bg-transparent text-13 outline-none placeholder:text-ink-3" />
    </div>
  );
}

export function Toggle({ checked, onChange, label, description }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode; description?: ReactNode }) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-13">
      <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={clsx("relative mt-0.5 h-[18px] w-8 shrink-0 rounded-full transition-colors duration-150", checked ? "bg-accent" : "bg-line-strong")}>
        <span className={clsx("absolute top-[2px] h-3.5 w-3.5 rounded-full bg-white shadow-sm transition-[left] duration-150", checked ? "left-[16px]" : "left-[2px]")} />
      </button>
      <span>
        <span className="text-ink">{label}</span>
        {description && <span className="block text-xs text-ink-3">{description}</span>}
      </span>
    </label>
  );
}

/** Controle segmentado (filtros rápidos / modos). */
export function Segmented<T extends string>({ options, value, onChange, className }: { options: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void; className?: string }) {
  return (
    <div role="tablist" className={clsx("inline-flex h-8 items-center rounded-md border border-line bg-subtle p-0.5", className)}>
      {options.map((o) => (
        <button type="button" key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={clsx("inline-flex h-full items-center gap-1.5 whitespace-nowrap rounded-[5px] px-2.5 text-xs font-medium transition-colors duration-150",
            value === o.value ? "bg-surface text-ink shadow-[0_1px_2px_rgb(0_0_0/0.08)] dark:shadow-none dark:ring-1 dark:ring-line-strong" : "text-ink-2 hover:text-ink")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Lista de definição (rótulo/valor) para metadados. */
export function Meta({ items, className }: { items: [ReactNode, ReactNode][]; className?: string }) {
  return (
    <dl className={clsx("grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-13", className)}>
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-ink-3">{k}</dt>
          <dd className="min-w-0 text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

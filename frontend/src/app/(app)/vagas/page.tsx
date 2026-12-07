"use client";

import clsx from "clsx";
import { CheckCheck, ChevronLeft, ChevronRight, Download, GitCompare, Search, SlidersHorizontal, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { JobTable } from "@/components/job-card";
import { Empty, Loading, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { get, post } from "@/lib/api";
import { STATUS_LABEL } from "@/lib/format";
import type { JobItem } from "@/lib/types";

const DEFAULTS = {
  q: "", min_score: "0", work_mode: "", source: "", company: "", location: "", match_status: "", job_status: "active",
  only_new: false, posted_within_days: "", salary_min: "", with_salary: false, include_excluded: false, sort: "score",
};
type Filters = typeof DEFAULTS;

/** Filtros além dos sempre visíveis — usados para o contador "Mais filtros". */
const ADVANCED: (keyof Filters)[] = ["source", "company", "location", "match_status", "posted_within_days", "salary_min", "with_salary", "include_excluded", "job_status"];

export default function JobsPage() {
  const [filters, setFilters] = useState<Filters>(DEFAULTS);
  const [applied, setApplied] = useState<Filters>(DEFAULTS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ total: number; items: JobItem[] } | null>(null);
  const [sources, setSources] = useState<{ key: string; name: string; count: number }[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const [more, setMore] = useState(false);
  const pageSize = 25;

  const load = useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    Object.entries(applied).forEach(([k, v]) => {
      if (v !== "" && v !== false && !(k === "min_score" && v === "0")) params.set(k, String(v));
    });
    return get<{ total: number; items: JobItem[] }>(`/jobs?${params}`).then(setData);
  }, [applied, page]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    get<typeof sources>("/jobs/sources").then(setSources);
  }, []);

  const set = (k: keyof Filters, v: string | boolean) => setFilters((f) => ({ ...f, [k]: v }));
  /** Filtros de seleção aplicam na hora; texto aplica no Enter/botão. */
  const setNow = (k: keyof Filters, v: string | boolean) => {
    const next = { ...filters, [k]: v };
    setFilters(next);
    setApplied(next);
    setPage(1);
  };
  const apply = () => {
    setPage(1);
    setApplied(filters);
  };
  const reset = () => {
    setFilters(DEFAULTS);
    setApplied(DEFAULTS);
    setPage(1);
  };
  const toggle = (id: number) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length >= 5 ? s : [...s, id]));
  const exportUrl = (fmt: string) => `/api/jobs/export?format=${fmt}${selected.length ? `&ids=${selected.join(",")}` : ""}`;

  const advancedCount = ADVANCED.filter((k) => applied[k] !== DEFAULTS[k]).length;
  const dirty = JSON.stringify(applied) !== JSON.stringify(DEFAULTS);
  const pages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;

  return (
    <>
      <PageHeader
        title="Vagas"
        subtitle={data ? `${data.total.toLocaleString("pt-BR")} vaga(s) com os filtros atuais` : <Skeleton className="mt-1 h-4 w-40" />}
        actions={
          <>
            <button className="btn-ghost" onClick={() => post("/jobs/mark-all-seen").then(load)} title="Remove o marcador de nova de todas as vagas">
              <CheckCheck className="h-4 w-4" /> Marcar como vistas
            </button>
            <a className="btn-secondary" href={exportUrl("xlsx")}>
              <Download className="h-4 w-4" /> Excel
            </a>
            <a className="btn-secondary" href={exportUrl("csv")}>CSV</a>
          </>
        }
      />

      {/* Barra de filtros */}
      <form
        className="mb-3 flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          apply();
        }}
      >
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-4 w-4 text-ink-3" />
          <input className="input pl-8" placeholder="Cargo, empresa ou termo" value={filters.q} onChange={(e) => set("q", e.target.value)} onBlur={apply} aria-label="Buscar" />
        </div>
        <Segmented
          value={filters.work_mode}
          onChange={(v) => setNow("work_mode", v)}
          options={[
            { value: "", label: "Todas" },
            { value: "remote", label: "Remoto" },
            { value: "hybrid", label: "Híbrido" },
            { value: "onsite", label: "Presencial" },
          ]}
        />
        <select className="input w-auto" value={filters.min_score} onChange={(e) => setNow("min_score", e.target.value)} aria-label="Compatibilidade mínima">
          <option value="0">Qualquer nota</option>
          <option value="60">Nota ≥ 60</option>
          <option value="70">Nota ≥ 70</option>
          <option value="80">Nota ≥ 80</option>
          <option value="90">Nota ≥ 90</option>
        </select>
        <label className="flex h-8 cursor-pointer items-center gap-2 rounded-md px-2 text-13 text-ink-2 hover:bg-hover">
          <input type="checkbox" className="h-3.5 w-3.5 accent-[var(--accent)]" checked={filters.only_new} onChange={(e) => setNow("only_new", e.target.checked)} /> Só novas
        </label>
        <button type="button" className={clsx("btn-ghost", (more || advancedCount > 0) && "bg-hover text-ink")} onClick={() => setMore((m) => !m)} aria-expanded={more}>
          <SlidersHorizontal className="h-4 w-4" /> Mais filtros
          {advancedCount > 0 && <span className="rounded bg-primary px-1 text-2xs leading-4 text-on-primary tabular-nums">{advancedCount}</span>}
        </button>
        {dirty && (
          <button type="button" className="btn-ghost text-ink-3" onClick={reset}>
            <X className="h-3.5 w-3.5" /> Limpar
          </button>
        )}
        <div className="ml-auto flex items-center gap-2">
          <span className="hidden text-xs text-ink-3 md:inline">Ordenar por</span>
          <select className="input w-auto" value={filters.sort} onChange={(e) => setNow("sort", e.target.value)} aria-label="Ordenar">
            <option value="score">Compatibilidade</option>
            <option value="recent">Publicação</option>
            <option value="discovered">Descoberta</option>
            <option value="salary">Salário</option>
            <option value="company">Empresa</option>
            <option value="location">Localização</option>
          </select>
        </div>

        {more && (
          <div className="mt-1 grid w-full animate-slide-up grid-cols-1 gap-3 rounded-lg border border-line bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
            <label>
              <span className="label">Fonte</span>
              <select className="input" value={filters.source} onChange={(e) => set("source", e.target.value)}>
                <option value="">Todas as fontes</option>
                {sources.map((s) => (
                  <option key={s.key} value={s.key}>{s.name} ({s.count})</option>
                ))}
              </select>
            </label>
            <label>
              <span className="label">Empresa</span>
              <input className="input" value={filters.company} onChange={(e) => set("company", e.target.value)} />
            </label>
            <label>
              <span className="label">Localização</span>
              <input className="input" value={filters.location} onChange={(e) => set("location", e.target.value)} />
            </label>
            <label>
              <span className="label">Publicação</span>
              <select className="input" value={filters.posted_within_days} onChange={(e) => set("posted_within_days", e.target.value)}>
                <option value="">Qualquer data</option>
                <option value="1">Últimas 24 horas</option>
                <option value="3">Últimos 3 dias</option>
                <option value="7">Última semana</option>
                <option value="30">Último mês</option>
              </select>
            </label>
            <label>
              <span className="label">Salário mínimo (mês)</span>
              <input className="input" type="number" min={0} inputMode="numeric" value={filters.salary_min} onChange={(e) => set("salary_min", e.target.value)} />
            </label>
            <label>
              <span className="label">Etapa</span>
              <select className="input" value={filters.match_status} onChange={(e) => set("match_status", e.target.value)}>
                <option value="">Todas as etapas</option>
                {Object.entries(STATUS_LABEL).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              <span className="label">Situação</span>
              <select className="input" value={filters.job_status} onChange={(e) => set("job_status", e.target.value)}>
                <option value="active">Somente ativas</option>
                <option value="expired">Encerradas</option>
                <option value="unknown">Possivelmente expiradas</option>
                <option value="all">Todas</option>
              </select>
            </label>
            <div className="flex flex-col justify-end gap-1.5 text-13 text-ink-2">
              <label className="flex items-center gap-2">
                <input type="checkbox" className="h-3.5 w-3.5 accent-[var(--accent)]" checked={filters.with_salary} onChange={(e) => set("with_salary", e.target.checked)} /> Com salário informado
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" className="h-3.5 w-3.5 accent-[var(--accent)]" checked={filters.include_excluded} onChange={(e) => set("include_excluded", e.target.checked)} /> Incluir excluídas pelas regras
              </label>
            </div>
            <div className="flex justify-end gap-2 border-t border-line pt-3 sm:col-span-2 lg:col-span-4">
              <button type="button" className="btn-ghost" onClick={() => setMore(false)}>Fechar</button>
              <button className="btn-primary">Aplicar</button>
            </div>
          </div>
        )}
      </form>

      {/* Barra de seleção */}
      {selected.length > 0 && (
        <div className="mb-3 flex animate-fade-in flex-wrap items-center gap-2 rounded-lg border border-line bg-subtle px-3 py-1.5 text-13">
          <span className="font-medium tabular-nums">{selected.length} selecionada(s)</span>
          <span className="text-xs text-ink-3">até 5</span>
          <div className="ml-auto flex gap-1.5">
            {selected.length >= 2 && (
              <Link href={`/comparar?ids=${selected.join(",")}`} className="btn-primary btn-sm">
                <GitCompare className="h-3.5 w-3.5" /> Comparar
              </Link>
            )}
            <a className="btn-secondary btn-sm" href={exportUrl("xlsx")}>
              <Download className="h-3.5 w-3.5" /> Exportar seleção
            </a>
            <button className="btn-ghost btn-sm" onClick={() => setSelected([])}>Limpar</button>
          </div>
        </div>
      )}

      {!data ? (
        <Loading />
      ) : (
        <div className="panel">
          {data.items.length === 0 ? (
            <Empty
              icon={<Search className="h-4 w-4" />}
              title="Nenhuma vaga com esses filtros"
              action={dirty ? <button className="btn-secondary" onClick={reset}>Limpar filtros</button> : <Link href="/busca-manual" className="btn-secondary">Pesquisar vagas</Link>}
            >
              Ajuste os filtros ou rode uma nova pesquisa.
            </Empty>
          ) : (
            <>
              <JobTable jobs={data.items} selected={selected} onSelect={toggle} />
              <div className="flex items-center justify-between gap-3 border-t border-line px-3 py-2 text-xs text-ink-3">
                <span className="tabular-nums">
                  {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, data.total)} de {data.total.toLocaleString("pt-BR")}
                </span>
                <div className="flex items-center gap-1">
                  <span className="mr-2 tabular-nums">Página {page} de {pages}</span>
                  <button className="btn-icon h-7 w-7" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Página anterior">
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <button className="btn-icon h-7 w-7" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Próxima página">
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

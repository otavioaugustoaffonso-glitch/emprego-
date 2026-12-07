"use client";

import { Download, GitCompare, RotateCcw, Search } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { JobCard } from "@/components/job-card";
import { Empty, Loading, PageHeader } from "@/components/ui";
import { get, post } from "@/lib/api";
import { STATUS_LABEL } from "@/lib/format";
import type { JobItem } from "@/lib/types";

const DEFAULTS = {
  q: "", min_score: "0", work_mode: "", source: "", company: "", location: "", match_status: "", job_status: "active",
  only_new: false, posted_within_days: "", salary_min: "", with_salary: false, include_excluded: false, sort: "score",
};
type Filters = typeof DEFAULTS;

export default function JobsPage() {
  const [filters, setFilters] = useState<Filters>(DEFAULTS);
  const [applied, setApplied] = useState<Filters>(DEFAULTS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ total: number; items: JobItem[] } | null>(null);
  const [sources, setSources] = useState<{ key: string; name: string; count: number }[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const pageSize = 20;

  const load = useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    Object.entries(applied).forEach(([k, v]) => {
      if (v !== "" && v !== false && !(k === "min_score" && v === "0")) params.set(k, String(v));
    });
    return get<typeof data>(`/jobs?${params}`).then(setData);
  }, [applied, page]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    get<typeof sources>("/jobs/sources").then(setSources);
  }, []);

  const set = (k: keyof Filters, v: string | boolean) => setFilters((f) => ({ ...f, [k]: v }));
  const apply = () => {
    setPage(1);
    setApplied(filters);
  };
  const toggle = (id: number) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length >= 5 ? s : [...s, id]));
  const exportUrl = (fmt: string) => `/api/jobs/export?format=${fmt}${selected.length ? `&ids=${selected.join(",")}` : ""}`;

  return (
    <>
      <PageHeader
        title="Vagas encontradas"
        subtitle={data ? `${data.total} oportunidade(s) com os filtros atuais` : undefined}
        actions={
          <>
            {selected.length >= 2 && (
              <Link href={`/comparar?ids=${selected.join(",")}`} className="btn-primary">
                <GitCompare className="h-4 w-4" /> Comparar ({selected.length})
              </Link>
            )}
            <a className="btn-secondary" href={exportUrl("xlsx")}>
              <Download className="h-4 w-4" /> Excel{selected.length ? ` (${selected.length})` : ""}
            </a>
            <a className="btn-secondary" href={exportUrl("csv")}>
              <Download className="h-4 w-4" /> CSV
            </a>
            <button className="btn-ghost" onClick={() => post("/jobs/mark-all-seen").then(load)}>
              Marcar todas como vistas
            </button>
          </>
        }
      />

      <form
        className="card mb-6 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6"
        onSubmit={(e) => {
          e.preventDefault();
          apply();
        }}
      >
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Buscar por cargo, empresa ou termo" value={filters.q} onChange={(e) => set("q", e.target.value)} />
        </div>
        <select className="input" value={filters.sort} onChange={(e) => set("sort", e.target.value)} aria-label="Ordenar">
          <option value="score">Maior compatibilidade</option>
          <option value="recent">Publicação mais recente</option>
          <option value="discovered">Descoberta mais recente</option>
          <option value="salary">Maior salário</option>
          <option value="company">Empresa (A-Z)</option>
          <option value="location">Localização (A-Z)</option>
        </select>
        <select className="input" value={filters.min_score} onChange={(e) => set("min_score", e.target.value)} aria-label="Compatibilidade mínima">
          <option value="0">Qualquer compatibilidade</option>
          <option value="60">≥ 60%</option>
          <option value="70">≥ 70%</option>
          <option value="80">≥ 80%</option>
          <option value="90">≥ 90%</option>
        </select>
        <select className="input" value={filters.work_mode} onChange={(e) => set("work_mode", e.target.value)} aria-label="Modalidade">
          <option value="">Todas as modalidades</option>
          <option value="remote">Remoto</option>
          <option value="hybrid">Híbrido</option>
          <option value="onsite">Presencial</option>
          <option value="unknown">Não informada</option>
        </select>
        <select className="input" value={filters.source} onChange={(e) => set("source", e.target.value)} aria-label="Fonte">
          <option value="">Todas as fontes</option>
          {sources.map((s) => (
            <option key={s.key} value={s.key}>
              {s.name} ({s.count})
            </option>
          ))}
        </select>
        <input className="input" placeholder="Empresa" value={filters.company} onChange={(e) => set("company", e.target.value)} />
        <input className="input" placeholder="Localização" value={filters.location} onChange={(e) => set("location", e.target.value)} />
        <select className="input" value={filters.posted_within_days} onChange={(e) => set("posted_within_days", e.target.value)} aria-label="Publicação">
          <option value="">Qualquer data</option>
          <option value="1">Últimas 24 horas</option>
          <option value="3">Últimos 3 dias</option>
          <option value="7">Última semana</option>
          <option value="30">Último mês</option>
        </select>
        <input className="input" type="number" min={0} placeholder="Salário mínimo/mês" value={filters.salary_min} onChange={(e) => set("salary_min", e.target.value)} />
        <select className="input" value={filters.match_status} onChange={(e) => set("match_status", e.target.value)} aria-label="Etapa">
          <option value="">Todas as etapas</option>
          {Object.entries(STATUS_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select className="input" value={filters.job_status} onChange={(e) => set("job_status", e.target.value)} aria-label="Situação">
          <option value="active">Somente ativas</option>
          <option value="expired">Encerradas</option>
          <option value="unknown">Possivelmente expiradas</option>
          <option value="all">Todas</option>
        </select>
        <div className="flex flex-wrap items-center gap-4 text-sm sm:col-span-2 lg:col-span-4">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={filters.only_new} onChange={(e) => set("only_new", e.target.checked)} /> Só novas
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={filters.with_salary} onChange={(e) => set("with_salary", e.target.checked)} /> Com salário informado
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={filters.include_excluded} onChange={(e) => set("include_excluded", e.target.checked)} /> Incluir excluídas pelas minhas regras
          </label>
        </div>
        <div className="flex gap-2 lg:col-span-2 lg:justify-end">
          <button type="button" className="btn-ghost" onClick={() => { setFilters(DEFAULTS); setApplied(DEFAULTS); setPage(1); }}>
            <RotateCcw className="h-4 w-4" /> Limpar
          </button>
          <button className="btn-primary flex-1 lg:flex-none">Aplicar filtros</button>
        </div>
      </form>

      {!data ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <Empty title="Nenhuma vaga com esses filtros">Ajuste os filtros ou rode uma nova pesquisa em Busca manual.</Empty>
      ) : (
        <>
          <div className="space-y-3">
            {data.items.map((j) => (
              <JobCard key={j.id} job={j} selected={selected.includes(j.id)} onSelect={toggle} />
            ))}
          </div>
          <div className="mt-6 flex items-center justify-center gap-3 text-sm">
            <button className="btn-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Anterior
            </button>
            <span>
              Página {page} de {Math.max(1, Math.ceil(data.total / pageSize))}
            </span>
            <button className="btn-secondary" disabled={page * pageSize >= data.total} onClick={() => setPage(page + 1)}>
              Próxima
            </button>
          </div>
        </>
      )}
    </>
  );
}

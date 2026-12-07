"use client";

import clsx from "clsx";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { Badge, Score } from "@/components/ui";
import { fmtDate, MODE_LABEL, relative, salaryLabel, scoreBg, scoreTone, STATUS_LABEL } from "@/lib/format";
import type { JobItem } from "@/lib/types";

function shortDate(iso: string | null) {
  if (!iso) return null;
  const d = new Date(iso);
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" }).replace(".", "");
}

export function JobFlags({ job }: { job: JobItem }) {
  return (
    <>
      {job.status === "expired" && <Badge tone="red">Encerrada</Badge>}
      {job.status === "unknown" && <Badge tone="amber">Talvez expirada</Badge>}
      {job.is_republished && <Badge tone="amber">Republicada</Badge>}
      {job.match_status !== "encontrada" && <Badge tone="blue">{STATUS_LABEL[job.match_status] || job.match_status}</Badge>}
    </>
  );
}

/**
 * Lista de vagas: tabela no desktop, linhas compactas no celular.
 * `onSelect` habilita a seleção (comparar / exportar).
 */
export function JobTable({ jobs, selected = [], onSelect, compact }: { jobs: JobItem[]; selected?: number[]; onSelect?: (id: number) => void; compact?: boolean }) {
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="table-base">
          <thead>
            <tr>
              {onSelect && <th className="w-8 pr-0"><span className="sr-only">Selecionar</span></th>}
              <th className="w-[92px]">Compat.</th>
              <th>Vaga</th>
              {!compact && <th className="w-[120px]">Modalidade</th>}
              {!compact && <th className="hidden w-[170px] xl:table-cell">Salário</th>}
              <th className="w-[92px]">Publicada</th>
              <th className="hidden w-[140px] lg:table-cell">Fonte</th>
              <th className="w-10"><span className="sr-only">Abrir original</span></th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((j) => {
              const salary = salaryLabel(j);
              const sel = selected.includes(j.id);
              return (
                <tr key={j.id} className={clsx("group", sel && "bg-accent-soft/50")}>
                  {onSelect && (
                    <td className="pr-0">
                      <input type="checkbox" aria-label={`Selecionar ${j.title}`} checked={sel} onChange={() => onSelect(j.id)} className="h-3.5 w-3.5 accent-[var(--accent)]" />
                    </td>
                  )}
                  <td><Score score={j.score} /></td>
                  <td className="max-w-0">
                    <div className="flex min-w-0 items-center gap-2">
                      {j.is_new && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" title="Nova (ainda não vista)" />}
                      <Link href={`/vagas/${j.id}`} className={clsx("truncate font-medium hover:underline", j.status === "expired" && "text-ink-3 line-through")}>
                        {j.title}
                      </Link>
                      <span className="flex shrink-0 gap-1"><JobFlags job={j} /></span>
                    </div>
                    <div className="mt-0.5 truncate text-xs text-ink-3">
                      {j.company || "Empresa não informada"}
                      {j.location && <> · {j.location}</>}
                    </div>
                  </td>
                  {!compact && <td className="text-ink-2">{j.work_mode ? MODE_LABEL[j.work_mode] : <span className="text-ink-3">—</span>}</td>}
                  {!compact && <td className="hidden truncate text-ink-2 xl:table-cell">{salary || <span className="text-ink-3">Não informado</span>}</td>}
                  <td className="whitespace-nowrap text-ink-2 tabular-nums" title={`Publicada: ${fmtDate(j.posted_at)} · Encontrada: ${fmtDate(j.discovered_at)}`}>
                    {shortDate(j.posted_at) || <span className="text-ink-3">—</span>}
                    {j.posted_at_precision === "aproximada" && <span className="text-ink-3">*</span>}
                  </td>
                  <td className="hidden truncate text-ink-2 lg:table-cell">{j.via && j.via !== j.source ? j.via : j.source}</td>
                  <td className="text-right">
                    <a href={j.url} target="_blank" rel="noopener noreferrer" aria-label="Abrir vaga original" title="Abrir vaga original"
                      className="btn-icon h-7 w-7 opacity-60 group-hover:opacity-100">
                      <ArrowUpRight className="h-4 w-4" />
                    </a>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <ul className="divide-y divide-line md:hidden">
        {jobs.map((j) => (
          <li key={j.id} className="flex gap-3 px-4 py-3 active:bg-subtle">
            {onSelect && (
              <input type="checkbox" aria-label={`Selecionar ${j.title}`} checked={selected.includes(j.id)} onChange={() => onSelect(j.id)} className="mt-1 h-4 w-4 accent-[var(--accent)]" />
            )}
            <Link href={`/vagas/${j.id}`} className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-3">
                <span className="flex min-w-0 items-center gap-1.5 font-medium leading-5">
                  {j.is_new && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />}
                  <span className="line-clamp-2">{j.title}</span>
                </span>
                <Score score={j.score} className="shrink-0" />
              </div>
              <div className="mt-0.5 truncate text-xs text-ink-3">{j.company || "Empresa não informada"}{j.location && ` · ${j.location}`}</div>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-3">
                {j.work_mode && <Badge>{MODE_LABEL[j.work_mode]}</Badge>}
                <JobFlags job={j} />
                <span>{j.posted_at ? `publicada ${relative(j.posted_at)}` : `encontrada ${relative(j.discovered_at)}`}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Grade de vagas em destaque (painel): nota grande, título e contexto essencial. */
export function JobTiles({ jobs }: { jobs: JobItem[] }) {
  return (
    <ul className="grid grid-cols-1 gap-px overflow-hidden rounded-b-lg bg-line sm:grid-cols-2">
      {jobs.map((j) => (
        <li key={j.id} className="bg-surface">
          <Link href={`/vagas/${j.id}`} className="group flex h-full flex-col gap-3 p-4 transition-colors duration-100 hover:bg-subtle">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 truncate text-xs text-ink-3">
                  {j.is_new && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent" title="Nova" />}
                  <span className="truncate">{j.company || "Empresa não informada"}</span>
                </div>
                <h3 className="mt-1 line-clamp-2 text-sm font-medium leading-5 group-hover:underline">{j.title}</h3>
              </div>
              <div className="shrink-0 text-right">
                <div className={clsx("text-2xl font-semibold leading-none tracking-tight tabular-nums", scoreTone(j.score))}>{j.score}</div>
                <div className="mt-1.5 h-1 w-10 overflow-hidden rounded-full bg-subtle group-hover:bg-hover">
                  <div className={clsx("h-full rounded-full", scoreBg(j.score))} style={{ width: `${Math.max(j.score, 3)}%` }} />
                </div>
              </div>
            </div>
            <div className="mt-auto flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-2">
              {j.work_mode && <span>{MODE_LABEL[j.work_mode]}</span>}
              {j.work_mode && <span className="text-line-strong">·</span>}
              <span className="max-w-[60%] truncate">{j.location || "Local não informado"}</span>
              <span className="text-line-strong">·</span>
              <span className="text-ink-3">{j.posted_at ? relative(j.posted_at) : `encontrada ${relative(j.discovered_at)}`}</span>
              <span className="ml-auto flex gap-1"><JobFlags job={j} /></span>
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

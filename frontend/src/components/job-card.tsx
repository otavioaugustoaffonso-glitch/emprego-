"use client";

import { Building2, CalendarDays, ExternalLink, MapPin, Radar, Repeat, Wallet } from "lucide-react";
import Link from "next/link";
import { Badge, ScoreRing } from "@/components/ui";
import { fmtDate, MODE_LABEL, salaryLabel, STATUS_LABEL } from "@/lib/format";
import type { JobItem } from "@/lib/types";

export function JobCard({ job, selected, onSelect }: { job: JobItem; selected?: boolean; onSelect?: (id: number) => void }) {
  const salary = salaryLabel(job);
  return (
    <article className="card group flex gap-4 p-4 transition hover:border-brand-300 dark:hover:border-brand-700">
      <div className="flex flex-col items-center gap-2">
        <ScoreRing score={job.score} />
        {onSelect && (
          <label className="flex items-center gap-1 text-[11px] text-slate-500" title="Selecionar para comparar/exportar">
            <input type="checkbox" checked={!!selected} onChange={() => onSelect(job.id)} /> comparar
          </label>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <Link href={`/vagas/${job.id}`} className="text-base font-semibold hover:text-brand-600">
            {job.title}
          </Link>
          {job.is_new && <Badge tone="brand">Nova</Badge>}
          {job.status === "expired" && <Badge tone="red">Encerrada</Badge>}
          {job.status === "unknown" && <Badge tone="amber">Possivelmente expirada</Badge>}
          {job.is_republished && (
            <Badge tone="amber">
              <Repeat className="h-3 w-3" /> Republicada
            </Badge>
          )}
          {job.match_status !== "encontrada" && <Badge tone="blue">{STATUS_LABEL[job.match_status] || job.match_status}</Badge>}
        </div>
        <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600 dark:text-slate-400">
          <span className="inline-flex items-center gap-1">
            <Building2 className="h-3.5 w-3.5" /> {job.company || <i className="text-slate-400">Empresa não informada</i>}
          </span>
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5" /> {job.location || <i className="text-slate-400">Local não informado</i>}
            {job.work_mode && <Badge className="ml-1">{MODE_LABEL[job.work_mode]}</Badge>}
          </span>
          <span className="inline-flex items-center gap-1">
            <Wallet className="h-3.5 w-3.5" /> {salary || <i className="text-slate-400">Salário não informado</i>}
          </span>
        </div>
        {job.summary && <p className="mt-2 line-clamp-2 text-sm text-slate-500 dark:text-slate-400">{job.summary}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1" title="Data de publicação informada pela fonte">
            <CalendarDays className="h-3.5 w-3.5" /> Publicada: {fmtDate(job.posted_at)}
            {job.posted_at_precision === "aproximada" && " (aprox.)"}
          </span>
          <span title="Quando o JobFinder encontrou a vaga">Descoberta: {fmtDate(job.discovered_at)}</span>
          <span className="inline-flex items-center gap-1">
            <Radar className="h-3.5 w-3.5" /> {job.source}
            {job.via && job.via !== job.source && ` · ${job.via}`}
          </span>
          {job.data_quality === "partial" && <span title="Somente o resumo do buscador está disponível">dados parciais</span>}
          <a href={job.url} target="_blank" rel="noopener noreferrer" className="ml-auto inline-flex items-center gap-1 font-medium text-brand-600 hover:underline">
            Vaga original <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>
    </article>
  );
}

"use client";

import { Download, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { HorizontalBars } from "@/components/charts";
import { Card, Empty, Loading, PageHeader, Stat } from "@/components/ui";
import { get } from "@/lib/api";
import { fmtDate, scoreTone, STATUS_LABEL } from "@/lib/format";

interface Weekly {
  period_start: string; period_end: string; new_jobs: number; above_80: number; above_70: number; searches: number; searches_failed: number;
  top_jobs: { id: number; title: string; company: string | null; score: number; url: string; source: string }[];
  top_companies: { name: string; value: number }[];
  by_source: { name: string; value: number }[];
  applications_updated: { job_id: number; status: string }[];
}

export default function ReportsPage() {
  const [r, setR] = useState<Weekly | null>(null);
  useEffect(() => {
    get<Weekly>("/reports/weekly").then(setR);
  }, []);
  if (!r) return <Loading />;
  const statusCount = Object.entries(
    r.applications_updated.reduce<Record<string, number>>((acc, a) => ({ ...acc, [a.status]: (acc[a.status] || 0) + 1 }), {}),
  ).map(([k, v]) => ({ name: STATUS_LABEL[k] || k, value: v }));

  return (
    <>
      <PageHeader title="Relatório semanal" subtitle={`${fmtDate(r.period_start)} a ${fmtDate(r.period_end)}. Também enviado por e-mail toda segunda-feira, se ativado em Notificações.`}
        actions={<a className="btn-secondary" href="/api/jobs/export?format=xlsx"><Download className="h-4 w-4" /> Exportar vagas (Excel)</a>} />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Vagas novas" value={r.new_jobs} />
        <Stat label="Acima de 80%" value={r.above_80} hint={`${r.above_70} acima de 70%`} />
        <Stat label="Pesquisas realizadas" value={r.searches} hint={r.searches_failed ? `${r.searches_failed} com falha` : "nenhuma falha"} />
        <Stat label="Candidaturas movimentadas" value={r.applications_updated.length} />
      </div>
      {r.new_jobs === 0 ? <Empty title="Nenhuma vaga nova nos últimos 7 dias">Rode uma pesquisa no painel ou ajuste os perfis de busca.</Empty> : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card title="Melhores vagas da semana" className="lg:col-span-2">
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {r.top_jobs.map((j) => (
                <li key={j.id} className="flex items-center gap-3 py-2 text-sm">
                  <span className={`w-12 shrink-0 text-right font-semibold tabular-nums ${scoreTone(j.score)}`}>{j.score}%</span>
                  <Link href={`/vagas/${j.id}`} className="min-w-0 flex-1 truncate hover:text-brand-600">{j.title} <span className="text-slate-500">— {j.company || "empresa não informada"}</span></Link>
                  <span className="hidden text-xs text-slate-400 sm:inline">{j.source}</span>
                  <a href={j.url} target="_blank" rel="noopener noreferrer" aria-label="Abrir vaga original" className="text-slate-400 hover:text-brand-600"><ExternalLink className="h-4 w-4" /></a>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Vagas novas por fonte"><HorizontalBars data={r.by_source} label="Vagas" /></Card>
          <Card title="Empresas com mais vagas">{r.top_companies.length ? <HorizontalBars data={r.top_companies} label="Vagas" /> : <p className="text-sm text-slate-500">Sem empresas identificadas.</p>}</Card>
          {statusCount.length > 0 && <Card title="Candidaturas movimentadas por etapa"><HorizontalBars data={statusCount} label="Candidaturas" /></Card>}
        </div>
      )}
    </>
  );
}

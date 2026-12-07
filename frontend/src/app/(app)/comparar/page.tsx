"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Empty, Loading, PageHeader, ScoreRing } from "@/components/ui";
import { get } from "@/lib/api";
import { fmtDate, MODE_LABEL, salaryLabel } from "@/lib/format";
import type { JobDetail } from "@/lib/types";

function CompareTable() {
  const params = useSearchParams();
  const ids = params.get("ids") || "";
  const [jobs, setJobs] = useState<JobDetail[] | null>(null);
  useEffect(() => {
    if (ids) get<JobDetail[]>(`/jobs/compare?ids=${ids}`).then(setJobs);
  }, [ids]);
  if (!ids) return <Empty title="Selecione vagas para comparar">Na lista de vagas, marque “comparar” em 2 a 5 vagas.</Empty>;
  if (!jobs) return <Loading />;
  const dimKeys = Object.keys(jobs[0]?.breakdown || {});
  const rows: [string, (j: JobDetail) => React.ReactNode][] = [
    ["Empresa", (j) => j.company || "Não informada"],
    ["Local", (j) => j.location || "Não informado"],
    ["Modalidade", (j) => (j.work_mode ? MODE_LABEL[j.work_mode] : "Não informada")],
    ["Salário", (j) => salaryLabel(j) || "Não informado"],
    ["Publicada", (j) => fmtDate(j.posted_at)],
    ["Fonte", (j) => j.source],
    ...dimKeys.map((k) => [jobs[0].breakdown[k].label, (j: JobDetail) => (j.breakdown[k]?.score == null ? "—" : `${j.breakdown[k].score}%`)] as [string, (j: JobDetail) => React.ReactNode]),
    ["Competências que faltam", (j) => j.analysis?.missing_skills?.map((m) => m.skill).join(", ") || "Nenhuma"],
    ["Dificuldades", (j) => j.analysis?.difficulties?.length || 0],
  ];
  return (
    <div className="card overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-800">
            <th className="w-48 p-3 text-left text-xs font-medium text-slate-500">Critério</th>
            {jobs.map((j) => (
              <th key={j.id} className="p-3 text-left align-top">
                <div className="flex items-center gap-3">
                  <ScoreRing score={j.score} size={48} />
                  <div>
                    <Link href={`/vagas/${j.id}`} className="font-semibold hover:text-brand-600">{j.title}</Link>
                    <a href={j.url} target="_blank" rel="noopener noreferrer" className="mt-1 flex items-center gap-1 text-xs font-normal text-brand-600">
                      Original <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, fn]) => (
            <tr key={label} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
              <td className="p-3 text-xs font-medium text-slate-500">{label}</td>
              {jobs.map((j) => <td key={j.id} className="p-3">{fn(j)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ComparePage() {
  return (
    <>
      <PageHeader title="Comparar vagas" subtitle="Compatibilidade lado a lado, critério por critério." />
      <Suspense fallback={<Loading />}>
        <CompareTable />
      </Suspense>
    </>
  );
}

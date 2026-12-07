"use client";

import { ArrowUpRight, GitCompare } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ReactNode, Suspense, useEffect, useState } from "react";
import { Empty, Loading, PageHeader, Score } from "@/components/ui";
import { get } from "@/lib/api";
import { fmtDate, MODE_LABEL, salaryLabel } from "@/lib/format";
import type { JobDetail } from "@/lib/types";

type Row = [string, (j: JobDetail) => ReactNode] | { group: string };

function CompareTable() {
  const params = useSearchParams();
  const ids = params.get("ids") || "";
  const [jobs, setJobs] = useState<JobDetail[] | null>(null);
  useEffect(() => {
    if (ids) get<JobDetail[]>(`/jobs/compare?ids=${ids}`).then(setJobs);
  }, [ids]);
  if (!ids)
    return (
      <div className="panel">
        <Empty icon={<GitCompare className="h-4 w-4" />} title="Nenhuma vaga selecionada" action={<Link href="/vagas" className="btn-secondary">Ir para vagas</Link>}>
          Na lista de vagas, marque de 2 a 5 vagas e clique em Comparar.
        </Empty>
      </div>
    );
  if (!jobs) return <Loading rows={8} />;
  const dimKeys = Object.keys(jobs[0]?.breakdown || {});
  const na = (s: string) => <span className="text-ink-3">{s}</span>;
  const rows: Row[] = [
    { group: "Vaga" },
    ["Empresa", (j) => j.company || na("Não informada")],
    ["Local", (j) => j.location || na("Não informado")],
    ["Modalidade", (j) => (j.work_mode ? MODE_LABEL[j.work_mode] : na("Não informada"))],
    ["Salário", (j) => salaryLabel(j) || na("Não informado")],
    ["Publicada", (j) => fmtDate(j.posted_at)],
    ["Fonte", (j) => j.source],
    { group: "Compatibilidade por critério" },
    ...dimKeys.map((k) => [jobs[0].breakdown[k].label, (j: JobDetail) => (j.breakdown[k]?.score == null ? na("sem dados") : <Score score={j.breakdown[k].score!} />)] as Row),
    { group: "Lacunas" },
    ["Competências que faltam", (j) => j.analysis?.missing_skills?.map((m) => m.skill).join(", ") || na("Nenhuma")],
    ["Dificuldades", (j) => <span className="tabular-nums">{j.analysis?.difficulties?.length || 0}</span>],
  ];
  return (
    <div className="panel overflow-x-auto">
      <table className="table-base min-w-[640px] [&_tbody_tr:hover]:bg-transparent">
        <thead>
          <tr>
            <th className="w-48"><span className="sr-only">Critério</span></th>
            {jobs.map((j) => (
              <th key={j.id} className="h-auto py-3 align-top font-normal">
                <Score score={j.score} />
                <Link href={`/vagas/${j.id}`} className="mt-1.5 block text-13 font-semibold text-ink hover:underline">{j.title}</Link>
                <a href={j.url} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-0.5 text-xs text-ink-3 hover:text-ink">
                  Original <ArrowUpRight className="h-3 w-3" />
                </a>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) =>
            "group" in r ? (
              <tr key={i}>
                <td colSpan={jobs.length + 1} className="bg-subtle py-1.5 text-2xs font-medium text-ink-3">{r.group}</td>
              </tr>
            ) : (
              <tr key={i}>
                <td className="text-xs text-ink-3">{r[0]}</td>
                {jobs.map((j) => <td key={j.id}>{r[1](j)}</td>)}
              </tr>
            ),
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function ComparePage() {
  return (
    <>
      <PageHeader title="Comparar vagas" subtitle="Lado a lado, critério por critério." />
      <Suspense fallback={<Loading />}>
        <CompareTable />
      </Suspense>
    </>
  );
}

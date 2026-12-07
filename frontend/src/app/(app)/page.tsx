"use client";

import { Briefcase, Building2, Clock, Globe2, Home, Laptop, Play, Sparkles, Target, TrendingUp } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { HorizontalBars, VerticalBars } from "@/components/charts";
import { JobCard } from "@/components/job-card";
import { Alert, Card, Empty, Loading, PageHeader, Spinner, Stat } from "@/components/ui";
import { get, post } from "@/lib/api";
import { fmtDate, relative } from "@/lib/format";
import type { JobItem, SearchProfile } from "@/lib/types";

interface Dashboard {
  total_jobs: number;
  new_jobs: number;
  new_this_week: number;
  compatible_jobs: number;
  above_80: number;
  companies: number;
  remote: number;
  onsite: number;
  hybrid: number;
  mode_unknown: number;
  last_update: string | null;
  last_status: string | null;
  next_run: string | null;
  by_source: { name: string; value: number }[];
  score_distribution: { range: string; value: number }[];
  per_day: { date: string; value: number }[];
  top_matches: JobItem[];
  has_profile: boolean;
  unread_notifications: number;
}

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [running, setRunning] = useState(false);
  const toast = useToast();

  const load = useCallback(() => get<Dashboard>("/dashboard").then(setData), []);
  useEffect(() => {
    load();
  }, [load]);

  const runNow = async () => {
    setRunning(true);
    try {
      const profiles = await get<SearchProfile[]>("/search-profiles");
      const sp = profiles.find((p) => p.is_active) || profiles[0];
      if (!sp) throw new Error("Crie um perfil de busca em Buscas automáticas.");
      await post(`/search-profiles/${sp.id}/run`);
      toast("Pesquisa iniciada. Os resultados aparecem em instantes.", "info");
      const started = Date.now();
      const poll = setInterval(async () => {
        const runs = await get<{ status: string; started_at: string; total_new: number }[]>("/searches?limit=1");
        const r = runs[0];
        if (r && new Date(r.started_at).getTime() >= started - 5000 && r.status !== "running") {
          clearInterval(poll);
          setRunning(false);
          toast(`Pesquisa concluída: ${r.total_new} vaga(s) nova(s).`);
          load();
        }
        if (Date.now() - started > 10 * 60000) {
          clearInterval(poll);
          setRunning(false);
        }
      }, 4000);
    } catch (e) {
      toast((e as Error).message, "error");
      setRunning(false);
    }
  };

  if (!data) return <Loading />;

  return (
    <>
      <PageHeader
        title="Painel de oportunidades"
        subtitle={`Última atualização: ${data.last_update ? `${fmtDate(data.last_update, true)} (${relative(data.last_update)})` : "nenhuma pesquisa ainda"} · Próxima pesquisa automática: ${data.next_run ? `${fmtDate(data.next_run, true)} (${relative(data.next_run)})` : "não agendada"}`}
        actions={
          <>
            <Link href="/vagas" className="btn-secondary">
              Ver todas as vagas
            </Link>
            <button className="btn-primary" onClick={runNow} disabled={running}>
              {running ? <Spinner /> : <Play className="h-4 w-4" />} Pesquisar agora
            </button>
          </>
        }
      />

      {!data.has_profile && (
        <div className="mb-6">
          <Alert tone="info">
            Comece cadastrando seu <Link href="/perfil" className="font-semibold underline">perfil profissional</Link> (ou importe seu currículo). Depois configure
            as <Link href="/fontes" className="font-semibold underline">fontes</Link> e rode a primeira pesquisa.
          </Alert>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-5">
        <Stat label="Vagas encontradas" value={data.total_jobs} icon={<Briefcase className="h-4 w-4" />} hint={`${data.new_this_week} nos últimos 7 dias`} />
        <Stat label="Vagas novas" value={data.new_jobs} icon={<Sparkles className="h-4 w-4" />} hint="ainda não visualizadas" />
        <Stat label="Compatíveis (≥ 60%)" value={data.compatible_jobs} icon={<Target className="h-4 w-4" />} />
        <Stat label="Acima de 80%" value={data.above_80} icon={<TrendingUp className="h-4 w-4" />} />
        <Stat label="Empresas" value={data.companies} icon={<Building2 className="h-4 w-4" />} />
        <Stat label="Remotas" value={data.remote} icon={<Globe2 className="h-4 w-4" />} />
        <Stat label="Híbridas" value={data.hybrid} icon={<Laptop className="h-4 w-4" />} />
        <Stat label="Presenciais" value={data.onsite} icon={<Home className="h-4 w-4" />} hint={data.mode_unknown ? `${data.mode_unknown} sem modalidade informada` : undefined} />
        <Stat label="Última pesquisa" value={<span className="text-base">{data.last_update ? relative(data.last_update) : "—"}</span>} icon={<Clock className="h-4 w-4" />}
          hint={data.last_status ? { success: "concluída", partial: "concluída com avisos", failed: "falhou", running: "em andamento" }[data.last_status] : undefined} />
        <Stat label="Próxima automática" value={<span className="text-base">{data.next_run ? relative(data.next_run) : "—"}</span>} icon={<Clock className="h-4 w-4" />} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Vagas descobertas por dia (14 dias)" className="lg:col-span-2">
          {data.per_day.length ? <VerticalBars data={data.per_day.map((d) => ({ ...d, dia: d.date.slice(8, 10) + "/" + d.date.slice(5, 7) }))} x="dia" y="value" label="Vagas" /> : <Empty title="Sem dados ainda" />}
        </Card>
        <Card title="Distribuição de compatibilidade">
          <VerticalBars data={data.score_distribution} x="range" y="value" label="Vagas" />
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Melhores oportunidades" className="lg:col-span-2" actions={<Link href="/vagas" className="text-sm font-medium text-brand-600">Ver todas</Link>}>
          {data.top_matches.length ? (
            <div className="space-y-3">
              {data.top_matches.map((j) => (
                <JobCard key={j.id} job={j} />
              ))}
            </div>
          ) : (
            <Empty title="Nenhuma vaga ainda">Rode uma pesquisa para começar a encontrar oportunidades.</Empty>
          )}
        </Card>
        <Card title="Vagas por fonte">
          {data.by_source.length ? <HorizontalBars data={data.by_source} label="Vagas" /> : <Empty title="Sem dados ainda" />}
        </Card>
      </div>
    </>
  );
}

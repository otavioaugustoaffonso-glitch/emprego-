"use client";

import { ArrowRight, Play } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { RankList, VerticalBars } from "@/components/charts";
import { JobTiles } from "@/components/job-card";
import { Alert, Empty, Loading, Metric, MetricStrip, PageHeader, Section, Spinner, StatusDot } from "@/components/ui";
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
  applications?: Record<string, number>;
  top_matches: JobItem[];
  has_profile: boolean;
  unread_notifications: number;
}

const RUN_STATUS: Record<string, { label: string; tone: "ok" | "warn" | "error" | "idle" }> = {
  success: { label: "Concluída", tone: "ok" },
  partial: { label: "Concluída com avisos", tone: "warn" },
  failed: { label: "Falhou", tone: "error" },
  running: { label: "Em andamento", tone: "idle" },
};

const ACTIVE_STAGES = ["quero_candidatar", "candidatura_realizada", "entrevista"];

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
      if (!sp) throw new Error("Crie um agendamento de busca antes de pesquisar.");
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

  const inProgress = ACTIVE_STAGES.reduce((n, k) => n + (data.applications?.[k] || 0), 0);
  const modeTotal = data.remote + data.hybrid + data.onsite + data.mode_unknown;
  const status = data.last_status ? RUN_STATUS[data.last_status] : null;

  return (
    <>
      <PageHeader
        title="Visão geral"
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {status ? <StatusDot tone={status.tone}>Última pesquisa {relative(data.last_update!)} · {status.label.toLowerCase()}</StatusDot> : <span>Nenhuma pesquisa realizada ainda</span>}
            <span className="text-ink-3">Próxima: {data.next_run ? `${fmtDate(data.next_run, true)}` : "não agendada"}</span>
          </span>
        }
        actions={
          <>
            <Link href="/vagas" className="btn-secondary">Ver vagas</Link>
            <button className="btn-primary" onClick={runNow} disabled={running}>
              {running ? <Spinner /> : <Play className="h-3.5 w-3.5" />} {running ? "Pesquisando…" : "Pesquisar agora"}
            </button>
          </>
        }
      />

      {!data.has_profile && (
        <div className="mb-6">
          <Alert tone="info" title="Configure seu perfil para começar">
            Cadastre seu <Link href="/perfil">perfil profissional</Link> ou importe o currículo. Depois revise as <Link href="/fontes">fontes</Link> e rode a primeira pesquisa.
          </Alert>
        </div>
      )}

      <MetricStrip>
        <Metric label="Novas nos últimos 7 dias" value={data.new_this_week} hint={`${data.new_jobs} ainda não vistas · ${data.total_jobs} no total`} />
        <Metric label="Compatibilidade ≥ 80%" value={data.above_80} emphasis={data.above_80 > 0} hint={`${data.compatible_jobs} acima de 60%`} />
        <Metric label="Candidaturas em andamento" value={inProgress} hint={<Link href="/candidaturas" className="hover:text-ink">Abrir quadro</Link>} />
        <Metric label="Empresas" value={data.companies} hint={`${data.remote} vagas remotas`} />
      </MetricStrip>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-6">
        <Section
          title="Maiores compatibilidades"
          description="Vagas ativas ordenadas pela nota do seu perfil"
          flush
          actions={
            <Link href="/vagas" className="btn-ghost btn-sm">
              Todas <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          {data.top_matches.length ? (
            <JobTiles jobs={data.top_matches} />
          ) : (
            <Empty title="Nenhuma vaga encontrada ainda">Rode uma pesquisa para começar a receber vagas compatíveis.</Empty>
          )}
        </Section>
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <Section title="Por fonte">
              {data.by_source.length ? <RankList data={data.by_source.slice(0, 6)} total={data.total_jobs} /> : <p className="py-6 text-center text-13 text-ink-3">Sem dados ainda</p>}
            </Section>

            {modeTotal > 0 && (
              <Section title="Modalidade">
                <RankList
                  total={modeTotal}
                  data={[
                    { name: "Remoto", value: data.remote },
                    { name: "Híbrido", value: data.hybrid },
                    { name: "Presencial", value: data.onsite },
                    { name: "Não informado", value: data.mode_unknown },
                  ].filter((d) => d.value > 0)}
                />
              </Section>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-1 xl:content-start">
          <Section title="Descobertas por dia" description="Últimos 14 dias">
            {data.per_day.length ? (
              <VerticalBars data={data.per_day.map((d) => ({ ...d, dia: d.date.slice(8, 10) + "/" + d.date.slice(5, 7) }))} x="dia" y="value" label="Vagas" height={150} />
            ) : (
              <p className="py-8 text-center text-13 text-ink-3">Sem dados ainda</p>
            )}
          </Section>

          <Section title="Distribuição da compatibilidade">
            <VerticalBars data={data.score_distribution} x="range" y="value" label="Vagas" height={130} />
          </Section>

        </div>
      </div>
    </>
  );
}

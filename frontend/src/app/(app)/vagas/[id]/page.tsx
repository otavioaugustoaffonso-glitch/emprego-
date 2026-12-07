"use client";

import clsx from "clsx";
import { ArrowUpRight, Check, ChevronRight, CircleDashed, FileSearch, Link2, Minus, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Empty, Loading, Meta, ScoreBar, ScoreRing, Section, Spinner } from "@/components/ui";
import { get, post, put } from "@/lib/api";
import { CONTRACT_LABEL, fmtDate, MODE_LABEL, salaryLabel, SENIORITY_LABEL, STATUS_LABEL } from "@/lib/format";
import type { JobDetail, Requirement } from "@/lib/types";

const REQ = {
  met: { icon: Check, cls: "text-accent", label: "Atendido" },
  partial: { icon: Minus, cls: "text-warn", label: "Parcialmente atendido" },
  unmet: { icon: X, cls: "text-danger", label: "Não atendido" },
  unknown: { icon: CircleDashed, cls: "text-ink-3", label: "Não avaliado" },
};

interface ResumeAnalysis {
  job_keywords: string[];
  found_in_resume: string[];
  missing_in_resume: string[];
  keyword_coverage: number | null;
  suggestions: { keyword: string; action: string }[];
  ai: null | { aderencia?: number; pontos_fortes?: string[]; lacunas?: string[]; palavras_chave_sugeridas?: string[]; ajustes_recomendados?: string[] };
  ai_error?: string;
}

function RequirementList({ items }: { items: Requirement[] }) {
  const groups = [
    { key: "obrig", title: "Obrigatórios" },
    { key: "desej", title: "Desejáveis" },
    { key: "não c", title: "Não classificados" },
  ];
  return (
    <div className="space-y-5">
      {groups.map((g) => {
        const list = items.filter((i) => (i.type || "").startsWith(g.key));
        if (!list.length) return null;
        const met = list.filter((r) => r.status === "met").length;
        return (
          <div key={g.key}>
            <h3 className="mb-2 flex items-baseline justify-between text-xs font-medium text-ink-3">
              {g.title}
              <span className="tabular-nums">{met} de {list.length} atendidos</span>
            </h3>
            <ul className="divide-y divide-line rounded-md border border-line">
              {list.map((r, i) => {
                const s = REQ[r.status] || REQ.unknown;
                return (
                  <li key={i} className="flex gap-2.5 px-3 py-2 text-13" title={s.label}>
                    <s.icon className={clsx("mt-0.5 h-4 w-4", s.cls)} aria-label={s.label} />
                    <span className="min-w-0">
                      {r.text}
                      {r.evidence && <span className="mt-0.5 block text-xs text-ink-3">{r.evidence}</span>}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

function Bullets({ items, empty }: { items: string[]; empty: string }) {
  if (!items.length) return <p className="text-13 text-ink-3">{empty}</p>;
  return (
    <ul className="space-y-1.5 text-13">
      {items.map((p, i) => (
        <li key={i} className="flex gap-2">
          <span className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-ink-3" />
          {p}
        </li>
      ))}
    </ul>
  );
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [resume, setResume] = useState<ResumeAnalysis | null>(null);
  const toast = useToast();

  const load = useCallback(() => get<JobDetail>(`/jobs/${id}`).then(setJob).catch((e) => setError(e.message)), [id]);
  useEffect(() => {
    load();
  }, [load]);

  const run = async (key: string, fn: () => Promise<unknown>, ok?: string) => {
    setBusy(key);
    try {
      await fn();
      if (ok) toast(ok);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  };

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!job) return <Loading />;
  const a = job.analysis || ({} as JobDetail["analysis"]);
  const dims = Object.entries(job.breakdown || {}).sort((x, y) => y[1].weight - x[1].weight);
  const salary = salaryLabel(job);
  const positives = [...(a.positives || []), ...(a.ai?.positives || [])];
  const difficulties = [...(a.difficulties || []), ...(a.ai?.difficulties || [])];

  return (
    <>
      <nav className="mb-4 flex items-center gap-1 text-xs text-ink-3" aria-label="Navegação">
        <Link href="/vagas" className="hover:text-ink">Vagas</Link>
        <ChevronRight className="h-3 w-3" />
        <span className="truncate">{job.company || "Empresa não informada"}</span>
      </nav>

      <header className="mb-6 flex flex-col gap-4 border-b border-line pb-6 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <h1 className={clsx("text-[22px] font-semibold leading-8 tracking-[-0.015em]", job.status === "expired" && "text-ink-2")}>{job.title}</h1>
          <p className="mt-1 text-13 text-ink-2">
            {job.company || "Empresa não informada"} · {job.location || "Local não informado"}
          </p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {job.work_mode && <Badge>{MODE_LABEL[job.work_mode]}</Badge>}
            {job.contract_type && <Badge>{CONTRACT_LABEL[job.contract_type] || job.contract_type}</Badge>}
            {job.seniority && <Badge>{SENIORITY_LABEL[job.seniority] || job.seniority}</Badge>}
            {job.status === "expired" && <Badge tone="red">Vaga encerrada</Badge>}
            {job.status === "unknown" && <Badge tone="amber">Talvez expirada</Badge>}
            {job.is_republished && <Badge tone="amber">Republicada</Badge>}
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button className="btn-secondary" disabled={!!busy} onClick={() => run("link", async () => { const r = await post<{ status: string }>(`/jobs/${job.id}/check-link`); await load(); toast(`Situação da vaga: ${r.status === "expired" ? "encerrada" : "ativa"}`, "info"); })}>
            {busy === "link" ? <Spinner /> : <Link2 className="h-4 w-4" />} Verificar link
          </button>
          <a href={job.url} target="_blank" rel="noopener noreferrer" className="btn-primary">
            Abrir vaga original <ArrowUpRight className="h-4 w-4" />
          </a>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-8 lg:order-1">
          <section>
            <h2 className="mb-2 text-13 font-semibold">Por que combina com você</h2>
            {job.excluded && <div className="mb-3"><Alert tone="warn">{job.excluded_reason}</Alert></div>}
            <p className="text-sm leading-6 text-ink">{job.explanation}</p>
            {job.ai_score != null && (
              <p className="mt-2 text-xs text-ink-3">Nota final = 60% regras ({job.rule_score}) + 40% IA ({job.ai_score}).</p>
            )}
            <div className="mt-5 grid grid-cols-1 gap-6 sm:grid-cols-2">
              <div>
                <h3 className="mb-2 text-xs font-medium text-ink-3">Pontos a favor</h3>
                <Bullets items={positives} empty="Nenhum identificado com os dados disponíveis." />
              </div>
              <div>
                <h3 className="mb-2 text-xs font-medium text-ink-3">Possíveis dificuldades</h3>
                <Bullets items={difficulties} empty="Nenhuma identificada." />
              </div>
            </div>
          </section>

          <section>
            <h2 className="mb-3 text-13 font-semibold">Requisitos × seu perfil</h2>
            {a.requirements?.length ? (
              <RequirementList items={a.ai?.requirements?.length ? a.ai.requirements : a.requirements} />
            ) : (
              <p className="text-13 text-ink-3">A fonte não forneceu a descrição completa. Consulte os requisitos na vaga original.</p>
            )}
            {a.missing_skills?.length > 0 && (
              <div className="mt-5">
                <h3 className="mb-2 text-xs font-medium text-ink-3">Competências que faltam</h3>
                <div className="flex flex-wrap gap-1.5">
                  {a.missing_skills.map((m) => (
                    <Badge key={m.skill} tone={m.type === "obrigatória" ? "red" : "gray"}>{m.skill} · {m.type}</Badge>
                  ))}
                </div>
              </div>
            )}
          </section>

          <Section
            title="Currículo × vaga"
            description="Compara o texto do currículo importado com o que a vaga pede"
            actions={
              <button className="btn-secondary btn-sm" disabled={!!busy} onClick={() => run("resume", async () => setResume(await post<ResumeAnalysis>(`/jobs/${job.id}/resume-analysis`)))}>
                {busy === "resume" ? <Spinner /> : <FileSearch className="h-3.5 w-3.5" />} Analisar
              </button>
            }
          >
            {!resume ? (
              <p className="text-13 text-ink-3">Gera sugestões de palavras-chave para ajustar o currículo a esta vaga. Nada é alterado automaticamente.</p>
            ) : (
              <div className="animate-fade-in space-y-4 text-13">
                {resume.keyword_coverage != null && (
                  <p>
                    O currículo cita <span className="font-semibold tabular-nums">{resume.keyword_coverage}%</span> das competências pedidas.
                  </p>
                )}
                {resume.missing_in_resume.length > 0 && (
                  <div>
                    <h3 className="mb-1.5 text-xs font-medium text-ink-3">Ausentes no currículo</h3>
                    <div className="flex flex-wrap gap-1">{resume.missing_in_resume.map((k) => <Badge key={k}>{k}</Badge>)}</div>
                  </div>
                )}
                {resume.suggestions.length > 0 && (
                  <ul className="divide-y divide-line rounded-md border border-line">
                    {resume.suggestions.map((s) => (
                      <li key={s.keyword} className="px-3 py-2"><span className="font-medium">{s.keyword}</span><span className="block text-xs text-ink-2">{s.action}</span></li>
                    ))}
                  </ul>
                )}
                {resume.ai && (
                  <div className="rounded-md bg-subtle p-3">
                    <p className="mb-1.5 flex items-center gap-1.5 font-medium"><Sparkles className="h-3.5 w-3.5 text-ink-3" /> Análise da IA {resume.ai.aderencia != null && <span className="font-normal text-ink-3">· aderência {resume.ai.aderencia}%</span>}</p>
                    {resume.ai.ajustes_recomendados?.length ? <Bullets items={resume.ai.ajustes_recomendados} empty="" /> : null}
                    {resume.ai.palavras_chave_sugeridas?.length ? <p className="mt-2 text-ink-2">Palavras-chave: {resume.ai.palavras_chave_sugeridas.join(", ")}</p> : null}
                  </div>
                )}
                {resume.ai_error && <Alert tone="warn">IA indisponível: {resume.ai_error}</Alert>}
              </div>
            )}
          </Section>

          <section>
            <h2 className="mb-3 text-13 font-semibold">Descrição</h2>
            {job.description ? (
              <div className="max-h-[560px] max-w-[72ch] overflow-y-auto whitespace-pre-line pr-2 text-sm leading-6 text-ink-2">{job.description}</div>
            ) : (
              <Empty className="rounded-lg border border-dashed border-line py-8" title="Descrição não disponível">
                Vaga descoberta por buscador; a fonte não disponibiliza o texto. Consulte o link original.
              </Empty>
            )}
          </section>
        </div>

        {/* Coluna lateral */}
        <aside className="space-y-6 lg:sticky lg:top-6 lg:order-2 lg:self-start">
          <div className="panel">
            <div className="flex items-end justify-between gap-4 border-b border-line p-4">
              <div>
                <div className="mb-2 text-xs text-ink-3">Compatibilidade</div>
                <ScoreRing score={job.score} />
              </div>
              {a.confidence && <span className="text-right text-xs text-ink-3">Confiança<br /><span className="font-medium text-ink-2">{a.confidence}</span></span>}
            </div>
            <div className="divide-y divide-line px-4">
              {dims.map(([k, d]) => <ScoreBar key={k} label={d.label} score={d.score} detail={d.detail} weight={d.weight} />)}
            </div>
            <div className="flex items-center justify-between gap-2 border-t border-line px-4 py-2.5">
              <span className="text-xs text-ink-3">Pesos em <Link href="/configuracoes" className="link">Configurações</Link></span>
              <button className="btn-ghost btn-sm" disabled={!!busy} onClick={() => run("ai", async () => { setJob(await post<JobDetail>(`/jobs/${job.id}/ai-analyze`)); }, "Análise de IA concluída")}>
                {busy === "ai" ? <Spinner /> : <Sparkles className="h-3.5 w-3.5" />} Analisar com IA
              </button>
            </div>
          </div>

          <div className="panel p-4">
            <label className="label" htmlFor="stage">Etapa</label>
            <select
              id="stage"
              className="input"
              value={job.match_status}
              onChange={(e) => run("status", async () => { await put(`/applications/by-job/${job.id}`, { status: e.target.value }); await load(); }, "Etapa atualizada")}
            >
              {Object.entries(STATUS_LABEL).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <p className="mt-2 text-xs leading-5 text-ink-3">A candidatura é feita por você no site original. O JobFinder nunca se candidata sozinho.</p>
          </div>

          <div className="panel p-4">
            <Meta
              className="text-xs"
              items={[
                ["Salário", salary || <span className="text-ink-3">Não informado</span>],
                ["Publicada", <>{fmtDate(job.posted_at)}{job.posted_at_precision === "aproximada" && <span className="text-ink-3"> (aprox.)</span>}</>],
                ["Descoberta", fmtDate(job.discovered_at, true)],
                ["Fonte", <>{job.source}{job.via && job.via !== job.source && <span className="text-ink-3"> via {job.via}</span>}</>],
                ["Link verificado", job.last_checked_at ? fmtDate(job.last_checked_at, true) : <span className="text-ink-3">ainda não</span>],
                ...(job.also_found_in?.length ? [["Também em", job.also_found_in.map((f) => f.source).join(", ")] as [string, string]] : []),
                ...(job.previous_posting ? [["Publicação anterior", `${fmtDate(job.previous_posting.discovered_at)} (${job.previous_posting.status})`] as [string, string]] : []),
              ]}
            />
          </div>

          {a.resume_keywords?.length > 0 && (
            <Section title="Palavras-chave para o currículo" flush>
              <ul className="divide-y divide-line">
                {a.resume_keywords.map((r) => (
                  <li key={r.keyword} className="px-4 py-2 text-13"><span className="font-medium">{r.keyword}</span><span className="block text-xs text-ink-3">{r.action}</span></li>
                ))}
              </ul>
            </Section>
          )}

          {job.score_history?.length > 0 && (
            <Section title="Histórico da nota" flush>
              <ul className="divide-y divide-line">
                {job.score_history.slice().reverse().map((h, i) => (
                  <li key={i} className="flex justify-between gap-3 px-4 py-2 text-xs">
                    <span className="text-ink-3">{fmtDate(h.at, true)} · {h.reason}</span>
                    <span className="font-medium tabular-nums">{h.score}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </aside>
      </div>
    </>
  );
}

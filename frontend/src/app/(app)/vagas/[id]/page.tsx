"use client";

import { AlertTriangle, ArrowLeft, Bot, CheckCircle2, CircleDashed, CircleMinus, ExternalLink, FileSearch, Link2, ThumbsUp, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Card, Empty, Loading, ScoreBar, ScoreRing, Spinner } from "@/components/ui";
import { get, post, put } from "@/lib/api";
import { CONTRACT_LABEL, fmtDate, MODE_LABEL, salaryLabel, SENIORITY_LABEL, STATUS_LABEL } from "@/lib/format";
import type { JobDetail, Requirement } from "@/lib/types";

const REQ_ICON = {
  met: <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />,
  partial: <CircleMinus className="h-4 w-4 shrink-0 text-amber-500" />,
  unmet: <XCircle className="h-4 w-4 shrink-0 text-rose-500" />,
  unknown: <CircleDashed className="h-4 w-4 shrink-0 text-slate-400" />,
};
const REQ_LABEL = { met: "Atendido", partial: "Parcialmente atendido", unmet: "Não atendido", unknown: "Não avaliado" };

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
  const groups = ["obrigatório", "desejável", "não classificado"];
  return (
    <div className="space-y-4">
      {groups.map((g) => {
        const list = items.filter((i) => (i.type || "").startsWith(g.slice(0, 5)));
        if (!list.length) return null;
        return (
          <div key={g}>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Requisitos {g === "não classificado" ? "não classificados" : g + "s"}</h3>
            <ul className="space-y-1.5">
              {list.map((r, i) => (
                <li key={i} className="flex gap-2 text-sm" title={REQ_LABEL[r.status]}>
                  {REQ_ICON[r.status] || REQ_ICON.unknown}
                  <span>
                    {r.text}
                    {r.evidence && <span className="block text-xs text-slate-500">{r.evidence}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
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

  return (
    <>
      <Link href="/vagas" className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-brand-600">
        <ArrowLeft className="h-4 w-4" /> Voltar para vagas
      </Link>
      <div className="card mb-6 flex flex-wrap items-start gap-5 p-6">
        <ScoreRing score={job.score} size={84} />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold">{job.title}</h1>
          <p className="mt-1 text-slate-600 dark:text-slate-300">
            {job.company || "Empresa não informada"} · {job.location || "Local não informado"}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {job.work_mode && <Badge tone="brand">{MODE_LABEL[job.work_mode]}</Badge>}
            {job.contract_type && <Badge>{CONTRACT_LABEL[job.contract_type] || job.contract_type}</Badge>}
            {job.seniority && <Badge>{SENIORITY_LABEL[job.seniority] || job.seniority}</Badge>}
            <Badge tone={salaryLabel(job) ? "green" : "gray"}>{salaryLabel(job) || "Salário não informado"}</Badge>
            {job.status === "expired" && <Badge tone="red">Vaga encerrada</Badge>}
            {job.is_republished && <Badge tone="amber">Republicada</Badge>}
            {a.confidence && <Badge tone={a.confidence === "alta" ? "green" : a.confidence === "média" ? "amber" : "gray"}>Confiança da análise: {a.confidence}</Badge>}
          </div>
          <div className="mt-3 grid gap-x-6 gap-y-1 text-xs text-slate-500 sm:grid-cols-2">
            <span>Publicada em: {fmtDate(job.posted_at)}{job.posted_at_precision === "aproximada" ? " (aproximada, informada como relativa pela fonte)" : ""}</span>
            <span>Descoberta em: {fmtDate(job.discovered_at, true)}</span>
            <span>Fonte: {job.source}{job.via && job.via !== job.source ? ` (plataforma: ${job.via})` : ""}</span>
            <span>Link verificado: {job.last_checked_at ? fmtDate(job.last_checked_at, true) : "ainda não"}</span>
            {job.also_found_in?.length > 0 && <span className="sm:col-span-2">Também encontrada em: {job.also_found_in.map((f) => f.source).join(", ")}</span>}
            {job.previous_posting && <span className="sm:col-span-2">Publicação anterior descoberta em {fmtDate(job.previous_posting.discovered_at)} (situação: {job.previous_posting.status}).</span>}
          </div>
        </div>
        <div className="flex w-full flex-col gap-2 sm:w-auto">
          <a href={job.url} target="_blank" rel="noopener noreferrer" className="btn-primary">
            Abrir vaga original <ExternalLink className="h-4 w-4" />
          </a>
          <select
            className="input"
            value={job.match_status}
            aria-label="Etapa da candidatura"
            onChange={(e) => run("status", async () => { await put(`/applications/by-job/${job.id}`, { status: e.target.value }); await load(); }, "Etapa atualizada")}
          >
            {Object.entries(STATUS_LABEL).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
          <button className="btn-secondary" disabled={!!busy} onClick={() => run("link", async () => { const r = await post<{ status: string }>(`/jobs/${job.id}/check-link`); await load(); toast(`Situação da vaga: ${r.status === "expired" ? "encerrada" : "ativa"}`, "info"); })}>
            {busy === "link" ? <Spinner /> : <Link2 className="h-4 w-4" />} Verificar link
          </button>
          <p className="max-w-[220px] text-[11px] text-slate-400">A candidatura é sempre feita por você no site original. O JobFinder nunca se candidata automaticamente.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Por que esta vaga combina com você">
            <p className="text-sm leading-relaxed">{job.explanation}</p>
            {job.ai_score != null && (
              <p className="mt-2 text-xs text-slate-500">Nota final = 60% regras ({job.rule_score}%) + 40% IA ({job.ai_score}%).</p>
            )}
            {job.excluded && <Alert tone="warn">{job.excluded_reason}</Alert>}
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="mb-2 flex items-center gap-1 text-sm font-semibold"><ThumbsUp className="h-4 w-4 text-emerald-500" /> Pontos positivos</h3>
                <ul className="list-disc space-y-1 pl-5 text-sm">{[...(a.positives || []), ...(a.ai?.positives || [])].map((p, i) => <li key={i}>{p}</li>)}</ul>
                {!(a.positives?.length || a.ai?.positives?.length) && <p className="text-sm text-slate-500">Nenhum identificado com os dados disponíveis.</p>}
              </div>
              <div>
                <h3 className="mb-2 flex items-center gap-1 text-sm font-semibold"><AlertTriangle className="h-4 w-4 text-amber-500" /> Possíveis dificuldades</h3>
                <ul className="list-disc space-y-1 pl-5 text-sm">{[...(a.difficulties || []), ...(a.ai?.difficulties || [])].map((p, i) => <li key={i}>{p}</li>)}</ul>
                {!(a.difficulties?.length || a.ai?.difficulties?.length) && <p className="text-sm text-slate-500">Nenhuma identificada.</p>}
              </div>
            </div>
          </Card>

          <Card title="Requisitos da vaga × seu perfil">
            {a.requirements?.length ? <RequirementList items={a.ai?.requirements?.length ? a.ai.requirements : a.requirements} /> : <Empty title="Requisitos não disponíveis">A fonte não forneceu a descrição completa. Abra a vaga original para ver os requisitos.</Empty>}
            {a.missing_skills?.length > 0 && (
              <div className="mt-5">
                <h3 className="mb-2 text-sm font-semibold">Competências que faltam</h3>
                <div className="flex flex-wrap gap-1.5">
                  {a.missing_skills.map((m) => (
                    <Badge key={m.skill} tone={m.type === "obrigatória" ? "red" : "amber"}>{m.skill} · {m.type}</Badge>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <Card
            title="Análise do currículo × vaga"
            actions={
              <button className="btn-secondary" disabled={!!busy} onClick={() => run("resume", async () => setResume(await post<ResumeAnalysis>(`/jobs/${job.id}/resume-analysis`)))}>
                {busy === "resume" ? <Spinner /> : <FileSearch className="h-4 w-4" />} Analisar meu currículo
              </button>
            }
          >
            {!resume ? (
              <p className="text-sm text-slate-500">Compare o texto do seu currículo importado com esta vaga e receba sugestões de palavras-chave.</p>
            ) : (
              <div className="space-y-3 text-sm">
                {resume.keyword_coverage != null && <p>Seu currículo cita <b>{resume.keyword_coverage}%</b> das competências pedidas.</p>}
                {resume.missing_in_resume.length > 0 && (
                  <div>
                    <span className="font-medium">Ausentes no currículo: </span>
                    {resume.missing_in_resume.map((k) => <Badge key={k} tone="amber" className="mr-1">{k}</Badge>)}
                  </div>
                )}
                <ul className="list-disc space-y-1 pl-5">
                  {resume.suggestions.map((s) => <li key={s.keyword}><b>{s.keyword}</b>: {s.action}</li>)}
                </ul>
                {resume.ai && (
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/50">
                    <p className="mb-1 flex items-center gap-1 font-medium"><Bot className="h-4 w-4" /> Análise da IA {resume.ai.aderencia != null && `(aderência ${resume.ai.aderencia}%)`}</p>
                    {resume.ai.ajustes_recomendados?.length ? <ul className="list-disc pl-5">{resume.ai.ajustes_recomendados.map((x, i) => <li key={i}>{x}</li>)}</ul> : null}
                    {resume.ai.palavras_chave_sugeridas?.length ? <p className="mt-2">Palavras-chave: {resume.ai.palavras_chave_sugeridas.join(", ")}</p> : null}
                  </div>
                )}
                {resume.ai_error && <Alert tone="warn">IA indisponível: {resume.ai_error}</Alert>}
              </div>
            )}
          </Card>

          <Card title="Descrição completa">
            {job.description ? (
              <div className="max-h-[600px] overflow-y-auto whitespace-pre-line text-sm leading-relaxed text-slate-700 dark:text-slate-300">{job.description}</div>
            ) : (
              <Empty title="Descrição não disponível">Esta vaga foi descoberta por um buscador e a fonte não disponibiliza a descrição. Consulte o link original.</Empty>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card
            title="Compatibilidade por critério"
            actions={
              <button className="btn-ghost text-xs" disabled={!!busy} onClick={() => run("ai", async () => { setJob(await post<JobDetail>(`/jobs/${job.id}/ai-analyze`)); }, "Análise de IA concluída")}>
                {busy === "ai" ? <Spinner /> : <Bot className="h-4 w-4" />} Analisar com IA
              </button>
            }
          >
            <div className="space-y-4">
              {dims.map(([k, d]) => <ScoreBar key={k} label={d.label} score={d.score} detail={d.detail} weight={d.weight} />)}
            </div>
            <p className="mt-4 text-xs text-slate-500">Critérios “não avaliados” não entram na média. Ajuste os pesos em Configurações.</p>
          </Card>
          {a.resume_keywords?.length > 0 && (
            <Card title="Sugestões de palavras-chave para o currículo">
              <ul className="space-y-2 text-sm">
                {a.resume_keywords.map((r) => <li key={r.keyword}><b>{r.keyword}</b><span className="block text-xs text-slate-500">{r.action}</span></li>)}
              </ul>
            </Card>
          )}
          {job.score_history?.length > 0 && (
            <Card title="Histórico de compatibilidade">
              <ul className="space-y-1 text-sm">
                {job.score_history.slice().reverse().map((h, i) => (
                  <li key={i} className="flex justify-between gap-2"><span className="text-slate-500">{fmtDate(h.at, true)} · {h.reason}</span><b>{h.score}%</b></li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

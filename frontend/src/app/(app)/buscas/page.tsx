"use client";

import { ChevronDown, ChevronRight, Eye, Play, Plus, Save, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Card, Empty, Field, Loading, PageHeader, Spinner, TagInput, Toggle } from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { fmtDate, relative } from "@/lib/format";
import type { SearchProfile, SearchRun, Source } from "@/lib/types";

const INTERVALS = [
  [30, "A cada 30 minutos"], [60, "A cada hora"], [180, "A cada 3 horas"], [360, "A cada 6 horas"], [720, "A cada 12 horas"], [1440, "Uma vez por dia"],
] as const;
const RUN_STATUS: Record<string, { label: string; tone: "green" | "amber" | "red" | "blue" }> = {
  success: { label: "Concluída", tone: "green" }, partial: { label: "Concluída com avisos", tone: "amber" },
  failed: { label: "Falhou", tone: "red" }, running: { label: "Em andamento", tone: "blue" },
};

function ProfileEditor({ sp, sources, onSaved, onDelete }: { sp: SearchProfile; sources: Source[]; onSaved: () => void; onDelete: () => void }) {
  const [f, setF] = useState(sp);
  const [busy, setBusy] = useState("");
  const [preview, setPreview] = useState<{ combinations: string[]; example_google: string[] } | null>(null);
  const toast = useToast();
  const set = <K extends keyof SearchProfile>(k: K, v: SearchProfile[K]) => setF({ ...f, [k]: v });

  const save = async () => {
    setBusy("save");
    try {
      await put(`/search-profiles/${sp.id}`, f);
      toast("Perfil de busca salvo.");
      onSaved();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  };
  const run = async () => {
    setBusy("run");
    try {
      await put(`/search-profiles/${sp.id}`, f);
      await post(`/search-profiles/${sp.id}/run`);
      toast("Pesquisa iniciada em segundo plano. Acompanhe no histórico.", "info");
      setTimeout(onSaved, 2000);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  };

  return (
    <Card
      title={<input className="input w-64 font-semibold" value={f.name} onChange={(e) => set("name", e.target.value)} aria-label="Nome do perfil" />}
      actions={<Toggle checked={f.is_active} onChange={(v) => set("is_active", v)} label={f.is_active ? "Ativo" : "Pausado"} />}
    >
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Cargos" hint="Vazio = usa os cargos desejados do perfil profissional"><TagInput value={f.titles} onChange={(v) => set("titles", v)} /></Field>
        <Field label="Palavras-chave adicionais"><TagInput value={f.keywords} onChange={(v) => set("keywords", v)} /></Field>
        <Field label="Localizações" hint="Vazio = sua cidade do perfil"><TagInput value={f.locations} onChange={(v) => set("locations", v)} tone="gray" /></Field>
        <Field label="Empresas específicas" hint="Nome ou identificador da página de carreiras (ex.: stone)"><TagInput value={f.companies} onChange={(v) => set("companies", v)} tone="gray" /></Field>
        <div className="flex flex-wrap gap-6 md:col-span-2">
          <Toggle checked={f.remote_only} onChange={(v) => set("remote_only", v)} label="Somente vagas remotas" />
          <Toggle checked={f.international} onChange={(v) => set("international", v)} label="Incluir vagas internacionais" />
        </div>
        <Field label="Frequência">
          <select className="input" value={f.schedule_type === "interval" ? String(f.interval_minutes) : f.schedule_type}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "times" || v === "manual") setF({ ...f, schedule_type: v });
              else setF({ ...f, schedule_type: "interval", interval_minutes: Number(v) });
            }}>
            {INTERVALS.map(([m, l]) => <option key={m} value={m}>{l}</option>)}
            <option value="times">Horários personalizados</option>
            <option value="manual">Somente manual</option>
          </select>
        </Field>
        {f.schedule_type === "times" ? (
          <Field label="Horários (HH:MM)" hint="Ex.: 08:00, 12:30, 18:00 — fuso America/Sao_Paulo"><TagInput value={f.schedule_times} onChange={(v) => set("schedule_times", v)} tone="gray" /></Field>
        ) : (
          <Field label="Consultas por fonte em cada execução" hint="Menos consultas = menos uso das cotas pagas">
            <input className="input" type="number" min={1} max={15} value={f.max_queries_per_source} onChange={(e) => set("max_queries_per_source", Number(e.target.value))} />
          </Field>
        )}
        <div className="md:col-span-2">
          <span className="label">Fontes (nenhuma marcada = todas as fontes ativas)</span>
          <div className="flex flex-wrap gap-x-4 gap-y-1.5 pt-1 text-sm">
            {sources.filter((s) => !s.provider_only).map((s) => (
              <label key={s.key} className="flex items-center gap-1.5">
                <input type="checkbox" checked={f.source_keys.includes(s.key)} onChange={() => set("source_keys", f.source_keys.includes(s.key) ? f.source_keys.filter((k) => k !== s.key) : [...f.source_keys, s.key])} />
                {s.name}{!s.configured && <span className="text-xs text-amber-600">(sem credencial)</span>}
              </label>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4 dark:border-slate-800">
        <span className="mr-auto text-xs text-slate-500">
          Última execução: {sp.last_run_at ? `${fmtDate(sp.last_run_at, true)}` : "nunca"} · Próxima: {sp.next_run_at ? `${fmtDate(sp.next_run_at, true)} (${relative(sp.next_run_at)})` : "não agendada"}
        </span>
        <button className="btn-ghost" onClick={async () => setPreview(await get(`/search-profiles/${sp.id}/preview`))}><Eye className="h-4 w-4" /> Ver consultas geradas</button>
        <button className="btn-ghost text-rose-600" onClick={onDelete}><Trash2 className="h-4 w-4" /> Excluir</button>
        <button className="btn-secondary" onClick={save} disabled={!!busy}>{busy === "save" ? <Spinner /> : <Save className="h-4 w-4" />} Salvar</button>
        <button className="btn-primary" onClick={run} disabled={!!busy}>{busy === "run" ? <Spinner /> : <Play className="h-4 w-4" />} Executar agora</button>
      </div>
      {preview && (
        <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/50">
          <p className="mb-1 font-medium">Combinações de palavras-chave:</p>
          <ul className="list-disc pl-5">{preview.combinations.map((c) => <li key={c}><code>{c}</code></li>)}</ul>
          <p className="mb-1 mt-2 font-medium">Exemplos de pesquisa Google:</p>
          <ul className="list-disc pl-5">{preview.example_google.map((c) => <li key={c}><code>{c}</code></li>)}</ul>
        </div>
      )}
    </Card>
  );
}

function RunRow({ run }: { run: SearchRun }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<{ queries: { source: string; query: string; results: number; status: string; error: string | null; duration_ms: number }[] } | null>(null);
  const st = RUN_STATUS[run.status] || RUN_STATUS.running;
  return (
    <>
      <tr className="cursor-pointer border-b border-slate-100 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/40"
        onClick={async () => { setOpen(!open); if (!detail) setDetail(await get(`/searches/${run.id}`)); }}>
        <td className="p-2">{open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</td>
        <td className="p-2">{fmtDate(run.started_at, true)}</td>
        <td className="p-2">{run.trigger === "scheduled" ? "Agendada" : "Manual"}</td>
        <td className="p-2"><Badge tone={st.tone}>{st.label}</Badge></td>
        <td className="p-2 text-right tabular-nums">{run.total_fetched}</td>
        <td className="p-2 text-right tabular-nums font-semibold">{run.total_new}</td>
        <td className="p-2 text-right tabular-nums">{run.total_duplicates}</td>
        <td className="p-2 text-right tabular-nums">{run.errors.length}</td>
      </tr>
      {open && (
        <tr>
          <td colSpan={8} className="bg-slate-50 p-3 text-xs dark:bg-slate-900/60">
            {run.errors.map((e, i) => <Alert key={i} tone="warn"><b>{e.source}</b>: {e.message}</Alert>)}
            {!detail ? <Loading /> : (
              <table className="mt-2 w-full">
                <thead><tr className="text-left text-slate-500"><th className="p-1">Fonte</th><th className="p-1">Consulta</th><th className="p-1 text-right">Resultados</th><th className="p-1">Situação</th><th className="p-1 text-right">Tempo</th></tr></thead>
                <tbody>
                  {detail.queries.map((q, i) => (
                    <tr key={i} className="border-t border-slate-200 dark:border-slate-800">
                      <td className="p-1">{q.source}</td><td className="p-1"><code>{q.query}</code></td><td className="p-1 text-right">{q.results}</td>
                      <td className="p-1">{q.status === "ok" ? "ok" : <span className="text-rose-600">{q.error}</span>}</td><td className="p-1 text-right">{(q.duration_ms / 1000).toFixed(1)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

export default function SearchesPage() {
  const [profiles, setProfiles] = useState<SearchProfile[] | null>(null);
  const [runs, setRuns] = useState<SearchRun[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const toast = useToast();
  const load = useCallback(
    () => Promise.all([get<SearchProfile[]>("/search-profiles"), get<SearchRun[]>("/searches?limit=40")]).then(([p, r]) => {
      setProfiles(p);
      setRuns(r);
    }),
    [],
  );
  useEffect(() => {
    load();
    get<Source[]>("/sources").then(setSources);
    const t = setInterval(() => get<SearchRun[]>("/searches?limit=40").then(setRuns), 10000);
    return () => clearInterval(t);
  }, [load]);

  const create = async () => {
    await post("/search-profiles", { name: `Nova busca ${(profiles?.length || 0) + 1}`, schedule_type: "interval", interval_minutes: 360 });
    load();
  };

  if (!profiles) return <Loading />;
  return (
    <>
      <PageHeader title="Buscas automáticas" subtitle="Perfis de busca executados automaticamente pelo agendador. Você pode ter vários perfis." actions={<button className="btn-primary" onClick={create}><Plus className="h-4 w-4" /> Novo perfil de busca</button>} />
      <div className="space-y-6">
        {profiles.length === 0 && <Empty title="Nenhum perfil de busca" />}
        {profiles.map((sp) => (
          <ProfileEditor key={sp.id + (sp.next_run_at || "")} sp={sp} sources={sources} onSaved={load}
            onDelete={async () => { if (confirm("Excluir este perfil de busca?")) { await del(`/search-profiles/${sp.id}`); toast("Perfil excluído."); load(); } }} />
        ))}
        <Card title="Histórico de pesquisas e registro de erros">
          {runs.length === 0 ? <Empty title="Nenhuma pesquisa executada ainda" /> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead><tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-slate-800">
                  <th className="w-6 p-2" /><th className="p-2">Início</th><th className="p-2">Tipo</th><th className="p-2">Situação</th>
                  <th className="p-2 text-right">Coletadas</th><th className="p-2 text-right">Novas</th><th className="p-2 text-right">Duplicadas</th><th className="p-2 text-right">Erros</th>
                </tr></thead>
                <tbody>{runs.map((r) => <RunRow key={r.id} run={r} />)}</tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

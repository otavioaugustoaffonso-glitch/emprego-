"use client";

import clsx from "clsx";
import { ChevronRight, Code2, Play, Plus, Trash2 } from "lucide-react";
import { Fragment, useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Empty, Field, Loading, PageHeader, Section, Spinner, StatusDot, TagInput, Toggle } from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { fmtDate, relative } from "@/lib/format";
import type { SearchProfile, SearchRun, Source } from "@/lib/types";

const INTERVALS = [
  [30, "A cada 30 minutos"], [60, "A cada hora"], [180, "A cada 3 horas"], [360, "A cada 6 horas"], [720, "A cada 12 horas"], [1440, "Uma vez por dia"],
] as const;
const RUN_STATUS: Record<string, { label: string; tone: "ok" | "warn" | "error" | "idle" }> = {
  success: { label: "Concluída", tone: "ok" }, partial: { label: "Com avisos", tone: "warn" },
  failed: { label: "Falhou", tone: "error" }, running: { label: "Em andamento", tone: "idle" },
};

function ProfileEditor({ sp, sources, onSaved, onDelete }: { sp: SearchProfile; sources: Source[]; onSaved: () => void; onDelete: () => void }) {
  const [f, setF] = useState(sp);
  const [busy, setBusy] = useState("");
  const [preview, setPreview] = useState<{ combinations: string[]; example_google: string[] } | null>(null);
  const toast = useToast();
  const set = <K extends keyof SearchProfile>(k: K, v: SearchProfile[K]) => setF({ ...f, [k]: v });
  const dirty = JSON.stringify(f) !== JSON.stringify(sp);

  const save = async () => {
    setBusy("save");
    try {
      await put(`/search-profiles/${sp.id}`, f);
      toast("Agendamento salvo.");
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
    <section className="panel">
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-2.5">
        <input
          className="-ml-1.5 h-8 min-w-0 flex-1 rounded-md bg-transparent px-1.5 text-sm font-semibold outline-none transition-colors hover:bg-subtle focus:bg-subtle sm:max-w-xs"
          value={f.name}
          onChange={(e) => set("name", e.target.value)}
          aria-label="Nome do agendamento"
        />
        <span className="text-xs text-ink-3">
          {f.is_active && sp.next_run_at ? `Próxima ${relative(sp.next_run_at)}` : f.is_active ? "Sem próxima execução" : "Pausado"}
          {sp.last_run_at && ` · última ${relative(sp.last_run_at)}`}
        </span>
        <div className="ml-auto">
          <Toggle checked={f.is_active} onChange={(v) => set("is_active", v)} label={f.is_active ? "Ativo" : "Pausado"} />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-2">
        <Field label="Cargos" hint="Vazio usa os cargos desejados do perfil profissional."><TagInput value={f.titles} onChange={(v) => set("titles", v)} /></Field>
        <Field label="Palavras-chave adicionais"><TagInput value={f.keywords} onChange={(v) => set("keywords", v)} /></Field>
        <Field label="Localizações" hint="Vazio usa a cidade do perfil."><TagInput value={f.locations} onChange={(v) => set("locations", v)} /></Field>
        <Field label="Empresas específicas" hint="Nome ou identificador da página de carreiras (ex.: stone)."><TagInput value={f.companies} onChange={(v) => set("companies", v)} /></Field>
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
          <Field label="Horários (HH:MM)" hint="Ex.: 08:00, 12:30, 18:00 · fuso America/Sao_Paulo."><TagInput value={f.schedule_times} onChange={(v) => set("schedule_times", v)} /></Field>
        ) : (
          <Field label="Consultas por fonte em cada execução" hint="Menos consultas consomem menos cota das APIs pagas.">
            <input className="input" type="number" min={1} max={15} value={f.max_queries_per_source} onChange={(e) => set("max_queries_per_source", Number(e.target.value))} />
          </Field>
        )}
        <div className="flex flex-wrap gap-x-8 gap-y-3 md:col-span-2">
          <Toggle checked={f.remote_only} onChange={(v) => set("remote_only", v)} label="Somente vagas remotas" />
          <Toggle checked={f.international} onChange={(v) => set("international", v)} label="Incluir vagas internacionais" />
        </div>
        <fieldset className="md:col-span-2">
          <legend className="label">Fontes <span className="font-normal text-ink-3">· nenhuma marcada usa todas as ativas</span></legend>
          <div className="flex flex-wrap gap-1.5">
            {sources.filter((s) => !s.provider_only).map((s) => {
              const on = f.source_keys.includes(s.key);
              return (
                <label key={s.key} title={!s.configured ? "Sem credencial configurada" : undefined}
                  className={clsx("inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md border px-2 text-xs transition-colors", on ? "border-ink-3 bg-subtle text-ink" : "border-line text-ink-2 hover:border-line-strong", !s.configured && "opacity-60")}>
                  <input type="checkbox" className="h-3 w-3 accent-[var(--accent)]" checked={on} onChange={() => set("source_keys", on ? f.source_keys.filter((k) => k !== s.key) : [...f.source_keys, s.key])} />
                  {s.name}
                </label>
              );
            })}
          </div>
        </fieldset>
      </div>

      {preview && (
        <div className="mx-4 mb-4 animate-fade-in rounded-md border border-line bg-subtle p-3 text-xs">
          <p className="mb-1 font-medium text-ink-2">Combinações de palavras-chave</p>
          <ul className="space-y-0.5 font-mono text-ink-2">{preview.combinations.map((c) => <li key={c}>{c}</li>)}</ul>
          <p className="mb-1 mt-3 font-medium text-ink-2">Exemplos de pesquisa no Google</p>
          <ul className="space-y-0.5 font-mono text-ink-2">{preview.example_google.map((c) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5 border-t border-line px-4 py-2.5">
        <button className="btn-ghost btn-sm" onClick={async () => setPreview(preview ? null : await get(`/search-profiles/${sp.id}/preview`))}>
          <Code2 className="h-3.5 w-3.5" /> {preview ? "Ocultar consultas" : "Ver consultas"}
        </button>
        <button className="btn-ghost btn-sm hover:text-danger" onClick={onDelete}><Trash2 className="h-3.5 w-3.5" /> Excluir</button>
        <div className="ml-auto flex gap-1.5">
          <button className="btn-secondary btn-sm" onClick={save} disabled={!!busy || !dirty}>{busy === "save" && <Spinner />} Salvar</button>
          <button className="btn-primary btn-sm" onClick={run} disabled={!!busy}>{busy === "run" ? <Spinner /> : <Play className="h-3.5 w-3.5" />} Executar agora</button>
        </div>
      </div>
    </section>
  );
}

function RunRow({ run }: { run: SearchRun }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<{ queries: { source: string; query: string; results: number; status: string; error: string | null; duration_ms: number }[] } | null>(null);
  const st = RUN_STATUS[run.status] || RUN_STATUS.running;
  return (
    <Fragment>
      <tr className="cursor-pointer" aria-expanded={open}
        onClick={async () => { setOpen(!open); if (!detail) setDetail(await get(`/searches/${run.id}`)); }}>
        <td className="w-8 pr-0"><ChevronRight className={clsx("h-3.5 w-3.5 text-ink-3 transition-transform duration-150", open && "rotate-90")} /></td>
        <td className="whitespace-nowrap tabular-nums">{fmtDate(run.started_at, true)}</td>
        <td className="text-ink-2">{run.trigger === "scheduled" ? "Agendada" : "Manual"}</td>
        <td><StatusDot tone={st.tone}>{st.label}</StatusDot></td>
        <td className="text-right tabular-nums text-ink-2">{run.total_fetched}</td>
        <td className="text-right font-medium tabular-nums">{run.total_new}</td>
        <td className="text-right tabular-nums text-ink-2">{run.total_duplicates}</td>
        <td className={clsx("text-right tabular-nums", run.errors.length ? "text-danger" : "text-ink-3")}>{run.errors.length}</td>
      </tr>
      {open && (
        <tr className="hover:bg-transparent">
          <td colSpan={8} className="bg-subtle px-4 py-3">
            {run.errors.length > 0 && (
              <div className="mb-3 space-y-1.5">{run.errors.map((e, i) => <Alert key={i} tone="warn"><b>{e.source}</b>: {e.message}</Alert>)}</div>
            )}
            {!detail ? <Spinner /> : (
              <table className="w-full text-xs">
                <thead><tr className="text-left text-ink-3"><th className="py-1 pr-3 font-medium">Fonte</th><th className="py-1 pr-3 font-medium">Consulta</th><th className="py-1 pr-3 text-right font-medium">Resultados</th><th className="py-1 pr-3 font-medium">Situação</th><th className="py-1 text-right font-medium">Tempo</th></tr></thead>
                <tbody>
                  {detail.queries.map((q, i) => (
                    <tr key={i} className="border-t border-line hover:bg-transparent">
                      <td className="py-1.5 pr-3">{q.source}</td>
                      <td className="max-w-[360px] truncate py-1.5 pr-3 font-mono text-ink-2">{q.query}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{q.results}</td>
                      <td className="py-1.5 pr-3">{q.status === "ok" ? <span className="text-ink-3">ok</span> : <span className="text-danger">{q.error}</span>}</td>
                      <td className="py-1.5 text-right tabular-nums text-ink-3">{(q.duration_ms / 1000).toFixed(1)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </td>
        </tr>
      )}
    </Fragment>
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
      <PageHeader
        title="Agendamentos"
        subtitle="Buscas executadas automaticamente. Você pode manter vários, com critérios e frequências diferentes."
        actions={<button className="btn-primary" onClick={create}><Plus className="h-4 w-4" /> Novo agendamento</button>}
      />
      <div className="space-y-6">
        {profiles.length === 0 && (
          <div className="panel">
            <Empty title="Nenhum agendamento" action={<button className="btn-secondary" onClick={create}><Plus className="h-4 w-4" /> Criar o primeiro</button>}>
              Crie um agendamento para que o JobFinder pesquise sozinho na frequência escolhida.
            </Empty>
          </div>
        )}
        {profiles.map((sp) => (
          <ProfileEditor key={sp.id + (sp.next_run_at || "")} sp={sp} sources={sources} onSaved={load}
            onDelete={async () => { if (confirm("Excluir este agendamento?")) { await del(`/search-profiles/${sp.id}`); toast("Agendamento excluído."); load(); } }} />
        ))}

        <Section title="Histórico de execuções" description="Clique numa linha para ver cada consulta e os erros por fonte" flush>
          {runs.length === 0 ? <Empty title="Nenhuma pesquisa executada ainda" /> : (
            <div className="overflow-x-auto">
              <table className="table-base min-w-[640px]">
                <thead><tr>
                  <th className="w-8 pr-0"><span className="sr-only">Expandir</span></th><th>Início</th><th>Tipo</th><th>Situação</th>
                  <th className="text-right">Coletadas</th><th className="text-right">Novas</th><th className="text-right">Duplicadas</th><th className="text-right">Erros</th>
                </tr></thead>
                <tbody>{runs.map((r) => <RunRow key={r.id} run={r} />)}</tbody>
              </table>
            </div>
          )}
        </Section>
      </div>
    </>
  );
}

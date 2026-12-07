"use client";

import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { JobTable } from "@/components/job-card";
import { Alert, Empty, Field, PageHeader, Section, Segmented, Spinner, TagInput, Toggle } from "@/components/ui";
import { get, post } from "@/lib/api";
import type { JobItem, SearchRun, Source } from "@/lib/types";

const PRESETS = [
  { value: "keywords", label: "Palavras-chave" },
  { value: "company", label: "Empresa" },
  { value: "region", label: "Cargo e região" },
  { value: "international", label: "Internacionais" },
  { value: "remote", label: "Remotas" },
] as const;
type Mode = (typeof PRESETS)[number]["value"];

export default function ManualSearchPage() {
  const [mode, setMode] = useState<Mode>("keywords");
  const [titles, setTitles] = useState<string[]>([]);
  const [keywords, setKeywords] = useState<string[]>([]);
  const [locations, setLocations] = useState<string[]>([]);
  const [companies, setCompanies] = useState<string[]>([]);
  const [remote, setRemote] = useState(false);
  const [international, setInternational] = useState(false);
  const [sources, setSources] = useState<Source[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SearchRun | null>(null);
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const toast = useToast();

  useEffect(() => {
    get<Source[]>("/sources").then(setSources);
  }, []);
  const selectMode = (m: Mode) => {
    setMode(m);
    setRemote(m === "remote");
    if (m === "international" || m === "remote") setInternational(true);
  };

  const run = async () => {
    setBusy(true);
    setResult(null);
    try {
      const body = { titles, keywords, locations, companies, remote_only: remote, international, sources: chosen, max_queries: 3 };
      const r = await post<SearchRun>("/searches/run?wait=true", body);
      setResult(r);
      const list = await get<{ items: JobItem[] }>("/jobs?sort=discovered&page_size=30&job_status=all");
      setJobs(list.items.filter((j) => new Date(j.discovered_at).getTime() >= new Date(r.started_at).getTime() - 1000 || j.is_new));
      toast(`Pesquisa concluída: ${r.total_new} nova(s), ${r.total_duplicates} duplicada(s).`);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const usable = sources.filter((s) => !s.provider_only && s.configured);

  return (
    <>
      <PageHeader title="Pesquisar" subtitle="Rode uma pesquisa agora, sem esperar o agendamento. O resultado também fica salvo em Vagas." />

      <Section
        title={<Segmented options={[...PRESETS]} value={mode} onChange={selectMode} className="max-w-full overflow-x-auto" />}
        bodyClassName="space-y-5"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Cargos" hint="Vazio usa os cargos desejados do seu perfil.">
            <TagInput value={titles} onChange={setTitles} placeholder="Ex.: Analista de Dados" />
          </Field>
          <Field label="Palavras-chave">
            <TagInput value={keywords} onChange={setKeywords} placeholder="Ex.: Power BI" />
          </Field>
          {(mode === "region" || mode === "keywords") && (
            <Field label="Regiões">
              <TagInput value={locations} onChange={setLocations} placeholder="Ex.: Campinas, SP" />
            </Field>
          )}
          {mode === "company" && (
            <Field label="Empresas" hint="Nome da empresa ou identificador da página de carreiras (Greenhouse, Lever, Ashby), ex.: stone, nubank.">
              <TagInput value={companies} onChange={setCompanies} />
            </Field>
          )}
        </div>
        <div className="flex flex-wrap gap-x-8 gap-y-3">
          <Toggle checked={remote} onChange={setRemote} label="Somente remotas" />
          <Toggle checked={international} onChange={setInternational} label="Incluir vagas internacionais" />
        </div>
        <fieldset>
          <legend className="label">Fontes <span className="font-normal text-ink-3">· nenhuma marcada usa todas as ativas</span></legend>
          <div className="flex flex-wrap gap-1.5">
            {usable.map((s) => {
              const on = chosen.includes(s.key);
              return (
                <label key={s.key} className={`inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md border px-2 text-xs transition-colors ${on ? "border-ink-3 bg-subtle text-ink" : "border-line text-ink-2 hover:border-line-strong"}`}>
                  <input type="checkbox" className="h-3 w-3 accent-[var(--accent)]" checked={on} onChange={() => setChosen(on ? chosen.filter((k) => k !== s.key) : [...chosen, s.key])} />
                  {s.name}
                </label>
              );
            })}
          </div>
        </fieldset>
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <button className="btn-primary" onClick={run} disabled={busy}>
            {busy ? <Spinner /> : <Search className="h-4 w-4" />} {busy ? "Pesquisando…" : "Pesquisar"}
          </button>
          {busy && <span className="text-xs text-ink-3">Consultando as fontes dentro dos limites de cada uma. Pode levar de 1 a 3 minutos.</span>}
        </div>
      </Section>

      {result && (
        <div className="mt-6 animate-slide-up space-y-3">
          <Alert tone={result.status === "failed" ? "error" : result.errors.length ? "warn" : "success"} title={`${result.total_new} vaga(s) nova(s)`}>
            {result.total_fetched} coletadas · {result.total_duplicates} duplicadas removidas
            {result.errors.length > 0 && (
              <ul className="mt-1.5 space-y-0.5 text-xs">
                {result.errors.map((e, i) => <li key={i}><span className="font-medium">{e.source}:</span> {e.message}</li>)}
              </ul>
            )}
          </Alert>
          <div className="panel">
            {jobs.length ? <JobTable jobs={jobs} /> : <Empty title="Nenhuma vaga nova nesta pesquisa">As vagas já conhecidas continuam na lista de vagas.</Empty>}
          </div>
        </div>
      )}
    </>
  );
}

"use client";

import { Building2, Globe2, Laptop, MapPin, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { JobCard } from "@/components/job-card";
import { Alert, Card, Empty, Field, PageHeader, Spinner, TagInput, Toggle } from "@/components/ui";
import { get, post } from "@/lib/api";
import type { JobItem, SearchRun, Source } from "@/lib/types";

const PRESETS = [
  { key: "keywords", label: "Palavras-chave", icon: Search },
  { key: "company", label: "Empresa específica", icon: Building2 },
  { key: "region", label: "Cargo e região", icon: MapPin },
  { key: "international", label: "Internacionais", icon: Globe2 },
  { key: "remote", label: "Somente remotas", icon: Laptop },
] as const;

export default function ManualSearchPage() {
  const [mode, setMode] = useState<(typeof PRESETS)[number]["key"]>("keywords");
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
  const selectMode = (m: typeof mode) => {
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
      <PageHeader title="Busca manual" subtitle="Pesquise agora, sem esperar o agendamento. Os resultados também ficam salvos na lista de vagas." />
      <div className="mb-4 flex flex-wrap gap-2">
        {PRESETS.map(({ key, label, icon: Icon }) => (
          <button key={key} onClick={() => selectMode(key)} className={mode === key ? "btn-primary" : "btn-secondary"}>
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>
      <Card>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label="Cargos" hint="Vazio = cargos desejados do seu perfil"><TagInput value={titles} onChange={setTitles} placeholder="Ex.: Analista de Dados" /></Field>
          <Field label="Palavras-chave"><TagInput value={keywords} onChange={setKeywords} placeholder="Ex.: Power BI" /></Field>
          {(mode === "region" || mode === "keywords") && <Field label="Regiões"><TagInput value={locations} onChange={setLocations} placeholder="Ex.: Campinas, SP" tone="gray" /></Field>}
          {mode === "company" && (
            <Field label="Empresas" hint="Nome da empresa ou identificador da página de carreiras (Greenhouse/Lever/Ashby), ex.: stone, nubank">
              <TagInput value={companies} onChange={setCompanies} tone="gray" />
            </Field>
          )}
          <div className="flex flex-wrap items-center gap-6 md:col-span-2">
            <Toggle checked={remote} onChange={setRemote} label="Somente remotas" />
            <Toggle checked={international} onChange={setInternational} label="Incluir vagas internacionais" />
          </div>
          <div className="md:col-span-2">
            <span className="label">Fontes (nenhuma marcada = todas as ativas e configuradas)</span>
            <div className="flex flex-wrap gap-x-4 gap-y-1.5 pt-1 text-sm">
              {usable.map((s) => (
                <label key={s.key} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={chosen.includes(s.key)} onChange={() => setChosen(chosen.includes(s.key) ? chosen.filter((k) => k !== s.key) : [...chosen, s.key])} /> {s.name}
                </label>
              ))}
            </div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <button className="btn-primary" onClick={run} disabled={busy}>{busy ? <Spinner /> : <Search className="h-4 w-4" />} Pesquisar agora</button>
          {busy && <span className="text-sm text-slate-500">Consultando as fontes respeitando os limites de cada uma… pode levar 1–3 minutos.</span>}
        </div>
      </Card>

      {result && (
        <div className="mt-6 space-y-3">
          <Alert tone={result.status === "failed" ? "error" : result.errors.length ? "warn" : "success"}>
            {result.total_fetched} vagas coletadas · {result.total_new} novas · {result.total_duplicates} duplicadas removidas
            {result.errors.map((e, i) => <div key={i} className="text-xs">⚠ {e.source}: {e.message}</div>)}
          </Alert>
          {jobs.length ? jobs.map((j) => <JobCard key={j.id} job={j} />) : <Empty title="Nenhuma vaga nova nesta pesquisa">As vagas já conhecidas continuam na lista de vagas.</Empty>}
        </div>
      )}
    </>
  );
}

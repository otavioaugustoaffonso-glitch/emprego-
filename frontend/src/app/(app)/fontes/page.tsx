"use client";

import { ChevronDown, ChevronUp, FlaskConical, KeyRound, Save } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Field, Loading, PageHeader, Spinner, TagInput, Toggle } from "@/components/ui";
import { get, post, put } from "@/lib/api";
import { fmtDate, relative } from "@/lib/format";
import type { Source } from "@/lib/types";

const KIND_LABEL: Record<string, string> = {
  api: "API pública", feed: "Feed RSS", ats: "Páginas de carreira (ATS)", search_engine: "Provedor de busca", search_site: "Via buscador (Google)",
};
const STATUS_TONE: Record<string, "green" | "red" | "amber" | "gray"> = { ok: "green", error: "red", quota: "amber", not_configured: "gray", unknown: "gray" };
const STATUS_TEXT: Record<string, string> = { ok: "Funcionando", error: "Com erro", quota: "Cota atingida", not_configured: "Não configurada", unknown: "Ainda não usada" };

interface HistoryRow { query: string; results: number; status: string; error: string | null; created_at: string; duration_ms: number | null }

function SourceCard({ s, onChange }: { s: Source; onChange: () => void }) {
  const [open, setOpen] = useState(false);
  const [companies, setCompanies] = useState<string[]>((s.config.companies as string[]) || []);
  const [useDefaults, setUseDefaults] = useState(s.config.use_defaults !== false);
  const [quota, setQuota] = useState<string>(s.user_daily_quota ? String(s.user_daily_quota) : "");
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<{ ok: boolean; message: string; sample?: { title: string; company?: string; url: string }[] } | null>(null);
  const [history, setHistory] = useState<HistoryRow[] | null>(null);
  const toast = useToast();
  const isAts = s.kind === "ats";

  const toggle = async (enabled: boolean) => {
    await put(`/sources/${s.key}`, { enabled });
    onChange();
  };
  const save = async () => {
    try {
      await put(`/sources/${s.key}`, { config: isAts ? { ...s.config, companies, use_defaults: useDefaults } : s.config, daily_quota: quota ? Number(quota) : 0 });
      toast("Fonte atualizada.");
      onChange();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const runTest = async () => {
    setTesting(true);
    setTest(null);
    try {
      setTest(await post(`/sources/${s.key}/test`));
    } catch (e) {
      setTest({ ok: false, message: (e as Error).message });
    } finally {
      setTesting(false);
      onChange();
    }
  };
  const expand = async () => {
    setOpen(!open);
    if (!history) setHistory(await get<HistoryRow[]>(`/sources/${s.key}/history`));
  };

  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{s.name}</span>
            <Badge tone={STATUS_TONE[s.status] || "gray"}>{STATUS_TEXT[s.status] || s.status}</Badge>
            <Badge>{KIND_LABEL[s.kind] || s.kind}</Badge>
            {s.paid && <Badge tone="amber">{s.paid}</Badge>}
          </div>
          <p className="mt-1 text-sm text-slate-500">{s.description}</p>
          {!s.configured && s.config_message && (
            <p className="mt-1 flex items-center gap-1 text-xs text-amber-700 dark:text-amber-400">
              <KeyRound className="h-3.5 w-3.5" /> {s.config_message} <Link className="underline" href="/configuracoes">Configurar</Link>
            </p>
          )}
          <p className="mt-1 text-xs text-slate-400">
            {s.provider_only ? "Usado pelas fontes “via buscador”. " : ""}
            Consultas nas últimas 24 h: {s.queries_24h}{s.daily_quota ? ` / ${s.user_daily_quota || s.daily_quota}` : ""}
            {s.errors_24h ? ` · ${s.errors_24h} com erro` : ""}
            {s.last_run_at ? ` · última execução ${relative(s.last_run_at)}` : ""}
          </p>
          {s.last_error && s.status === "error" && <p className="mt-1 break-words text-xs text-rose-600">Último erro: {s.last_error}</p>}
        </div>
        <div className="flex items-center gap-2">
          {!s.provider_only && <Toggle checked={s.enabled} onChange={toggle} label={s.enabled ? "Ativa" : "Inativa"} />}
          <button className="btn-secondary" onClick={runTest} disabled={testing || !s.configured} title="Executa uma consulta real">
            {testing ? <Spinner /> : <FlaskConical className="h-4 w-4" />} Testar
          </button>
          <button className="btn-ghost p-1.5" onClick={expand} aria-label="Detalhes">{open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}</button>
        </div>
      </div>
      {test && (
        <div className="mt-3">
          <Alert tone={test.ok ? "success" : "error"}>
            {test.message}
            {test.sample?.map((x, i) => (
              <div key={i} className="truncate text-xs"><a href={x.url} target="_blank" rel="noopener noreferrer" className="underline">{x.title}</a>{x.company ? ` — ${x.company}` : ""}</div>
            ))}
          </Alert>
        </div>
      )}
      {open && (
        <div className="mt-4 space-y-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <p className="text-xs text-slate-500"><strong>Termos e limites:</strong> {s.terms_note}</p>
          {isAts && (
            <>
              <Field label="Empresas monitoradas (identificador da página de carreiras)" hint={`Ex.: para boards.greenhouse.io/nubank use “nubank”. Padrão: ${s.default_companies.join(", ") || "nenhuma"}. Empresas encontradas via Google também são adicionadas automaticamente.`}>
                <TagInput value={companies} onChange={setCompanies} tone="gray" />
              </Field>
              {s.default_companies.length > 0 && <Toggle checked={useDefaults} onChange={setUseDefaults} label="Incluir a lista padrão de empresas" />}
            </>
          )}
          <Field label="Limite diário de consultas (opcional)" hint={s.daily_quota ? `Limite padrão: ${s.daily_quota}/dia.` : "Sem limite padrão; a fonte já respeita o ritmo máximo por minuto."}>
            <input className="input max-w-[160px]" type="number" min={0} value={quota} onChange={(e) => setQuota(e.target.value)} />
          </Field>
          <button className="btn-primary" onClick={save}><Save className="h-4 w-4" /> Salvar</button>
          <div>
            <span className="label">Histórico de consultas</span>
            {!history ? <Spinner /> : history.length === 0 ? <p className="text-sm text-slate-500">Nenhuma consulta registrada.</p> : (
              <div className="max-h-64 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-500"><tr><th className="py-1 pr-2">Quando</th><th className="pr-2">Consulta</th><th className="pr-2">Resultados</th><th>Situação</th></tr></thead>
                  <tbody>
                    {history.map((h, i) => (
                      <tr key={i} className="border-t border-slate-100 align-top dark:border-slate-800">
                        <td className="whitespace-nowrap py-1 pr-2">{fmtDate(h.created_at, true)}</td>
                        <td className="pr-2">{h.query}</td>
                        <td className="pr-2">{h.results}</td>
                        <td className={h.status === "error" ? "text-rose-600" : ""}>{h.status === "error" ? h.error : h.status}{h.duration_ms != null ? ` · ${(h.duration_ms / 1000).toFixed(1)} s` : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function SourcesPage() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const load = useCallback(() => get<Source[]>("/sources").then(setSources), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!sources) return <Loading />;
  const groups: [string, Source[]][] = [
    ["Provedores de busca (chave necessária)", sources.filter((s) => s.provider_only)],
    ["Fontes que funcionam sem chave", sources.filter((s) => !s.provider_only && !s.requires_credentials)],
    ["Fontes que precisam de credenciais", sources.filter((s) => !s.provider_only && s.requires_credentials)],
  ];
  const active = sources.filter((s) => s.enabled && s.configured && !s.provider_only).length;
  return (
    <>
      <PageHeader title="Fontes de vagas" subtitle={`${active} fontes ativas e prontas. O JobFinder usa apenas APIs oficiais, feeds públicos e buscadores — nunca contorna login, CAPTCHA ou bloqueios.`} />
      <div className="space-y-8">
        {groups.map(([title, list]) => list.length > 0 && (
          <section key={title}>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h2>
            <div className="space-y-3">{list.map((s) => <SourceCard key={s.key} s={s} onChange={load} />)}</div>
          </section>
        ))}
      </div>
    </>
  );
}

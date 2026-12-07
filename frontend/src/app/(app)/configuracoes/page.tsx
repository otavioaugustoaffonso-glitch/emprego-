"use client";

import { Download, ExternalLink, FlaskConical, KeyRound, RotateCcw, Save, ShieldCheck, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Card, Field, Loading, PageHeader, Spinner, TagInput } from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { fmtDate } from "@/lib/format";

interface Integration {
  provider: string; label: string; fields: string[]; paid: string; url: string; values: Record<string, string | null>;
  configured: boolean; status: string; last_checked_at: string | null; last_error: string | null; from_env: boolean;
}
interface Prefs {
  match_weights: Record<string, number>; default_weights: Record<string, number>; weight_labels: Record<string, string>;
  favorite_companies: string[]; blocked_companies: string[];
}

const FIELD_LABEL: Record<string, string> = {
  api_key: "Chave de API", cx: "ID do mecanismo (cx)", app_id: "App ID", app_key: "App Key", provider: "Provedor", model: "Modelo",
  base_url: "URL base (somente compatível com OpenAI)", bot_token: "Token do bot", host: "Servidor SMTP", port: "Porta", user: "Usuário",
  password: "Senha", from_email: "Remetente", tls: "STARTTLS (true/false)",
};
const SECRET = new Set(["api_key", "app_key", "bot_token", "password"]);
const USED_FOR: Record<string, string> = {
  serpapi: "Habilita Google, Google Vagas, LinkedIn (páginas públicas indexadas), Indeed, Glassdoor, Catho, InfoJobs, Gupy e demais sites brasileiros.",
  google_cse: "Alternativa ao SerpAPI para as buscas “via buscador”.",
  adzuna: "Vagas do Brasil e de outros países via API oficial da Adzuna.",
  jooble: "Vagas agregadas via API oficial da Jooble.",
  ai: "Leitura de currículo com IA e análise de compatibilidade aprofundada.",
  telegram: "Alertas de novas vagas no Telegram.",
  smtp: "Alertas e relatório semanal por e-mail.",
};

function IntegrationCard({ it, onChange }: { it: Integration; onChange: () => void }) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(it.fields.map((f) => [f, it.values[f] ?? ""])));
  const [busy, setBusy] = useState<"save" | "test" | null>(null);
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null);
  const toast = useToast();
  const save = async () => {
    setBusy("save");
    try {
      await put(`/settings/integrations/${it.provider}`, { values });
      toast(`${it.label}: salvo com criptografia.`);
      onChange();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };
  const test = async () => {
    setBusy("test");
    setResult(null);
    try {
      setResult(await post(`/settings/integrations/${it.provider}/test`));
    } catch (e) {
      setResult({ ok: false, message: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };
  const remove = async () => {
    if (!confirm(`Remover as credenciais de ${it.label}?`)) return;
    await del(`/settings/integrations/${it.provider}`);
    onChange();
    setValues(Object.fromEntries(it.fields.map((f) => [f, ""])));
  };
  return (
    <div className="card p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <KeyRound className="h-4 w-4 text-slate-400" />
        <span className="font-semibold">{it.label}</span>
        {it.configured ? <Badge tone="green">{it.from_env ? "configurada no servidor (.env)" : "configurada"}</Badge> : <Badge>não configurada</Badge>}
        {it.status === "error" && <Badge tone="red">último teste falhou</Badge>}
        <Badge tone="amber">{it.paid}</Badge>
        {it.url && <a href={it.url} target="_blank" rel="noopener noreferrer" className="ml-auto inline-flex items-center gap-1 text-xs text-brand-600">Obter credencial <ExternalLink className="h-3 w-3" /></a>}
      </div>
      <p className="mb-3 text-xs text-slate-500">{USED_FOR[it.provider]}</p>
      <div className="grid gap-3 md:grid-cols-2">
        {it.fields.map((f) => (
          <Field key={f} label={FIELD_LABEL[f] || f}>
            {it.provider === "ai" && f === "provider" ? (
              <select className="input" value={values[f] || ""} onChange={(e) => setValues({ ...values, [f]: e.target.value })}>
                <option value="">—</option><option value="anthropic">Anthropic (Claude)</option><option value="openai">OpenAI</option><option value="openai_compatible">Compatível com OpenAI</option>
              </select>
            ) : (
              <input className="input" type={SECRET.has(f) ? "password" : "text"} autoComplete="off" value={values[f] || ""}
                placeholder={f === "model" ? "Opcional (usa o padrão do provedor)" : undefined}
                onFocus={(e) => SECRET.has(f) && e.target.value.includes("••••") && setValues({ ...values, [f]: "" })}
                onChange={(e) => setValues({ ...values, [f]: e.target.value })} />
            )}
          </Field>
        ))}
      </div>
      {it.provider === "telegram" && <p className="mt-2 text-xs text-slate-500">Informe também o Chat ID em Notificações.</p>}
      {result && <div className="mt-3"><Alert tone={result.ok ? "success" : "error"}>{result.message}</Alert></div>}
      {!result && it.last_error && <p className="mt-2 break-words text-xs text-rose-600">Último erro ({fmtDate(it.last_checked_at, true)}): {it.last_error}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <button className="btn-primary" onClick={save} disabled={!!busy}>{busy === "save" ? <Spinner /> : <Save className="h-4 w-4" />} Salvar</button>
        <button className="btn-secondary" onClick={test} disabled={!!busy || !it.configured}>{busy === "test" ? <Spinner /> : <FlaskConical className="h-4 w-4" />} Testar conexão</button>
        {it.configured && !it.from_env && <button className="btn-ghost text-rose-600" onClick={remove}><Trash2 className="h-4 w-4" /> Remover</button>}
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const [integrations, setIntegrations] = useState<Integration[] | null>(null);
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [delPw, setDelPw] = useState("");
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const router = useRouter();
  const loadIntegrations = useCallback(() => get<Integration[]>("/settings/integrations").then(setIntegrations), []);
  useEffect(() => {
    loadIntegrations();
    get<Prefs>("/settings/preferences").then(setPrefs);
  }, [loadIntegrations]);
  if (!integrations || !prefs) return <Loading />;

  const total = Object.values(prefs.match_weights).reduce((a, b) => a + b, 0) || 1;
  const savePrefs = async () => {
    setSaving(true);
    try {
      setPrefs(await put<Prefs>("/settings/preferences", {
        match_weights: prefs.match_weights, favorite_companies: prefs.favorite_companies, blocked_companies: prefs.blocked_companies,
      }));
      toast("Preferências salvas. As vagas estão sendo reavaliadas com os novos pesos.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  const changePassword = async () => {
    try {
      await post("/auth/change-password", pw);
      setPw({ current_password: "", new_password: "" });
      toast("Senha alterada.");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const deleteAccount = async () => {
    if (!confirm("Excluir definitivamente sua conta e todos os dados (perfil, currículos, vagas, candidaturas)? Esta ação não pode ser desfeita.")) return;
    try {
      await del("/privacy/account", { password: delPw });
      router.replace("/login");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <>
      <PageHeader title="Configurações" subtitle="Credenciais das integrações, pesos da compatibilidade, empresas e privacidade." />
      <div className="space-y-8">
        <section>
          <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-500">Integrações e chaves de API</h2>
          <p className="mb-3 text-sm text-slate-500">As chaves ficam criptografadas no banco de dados e nunca são exibidas por completo. Chaves definidas no arquivo <code>.env</code> do servidor aparecem como “configurada no servidor”.</p>
          <div className="grid gap-4 xl:grid-cols-2">{integrations.map((it) => <IntegrationCard key={it.provider} it={it} onChange={loadIntegrations} />)}</div>
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card title="Pesos da compatibilidade" actions={<button className="btn-ghost text-xs" onClick={() => setPrefs({ ...prefs, match_weights: { ...prefs.default_weights } })}><RotateCcw className="h-3.5 w-3.5" /> Padrão</button>}>
            <p className="mb-3 text-xs text-slate-500">Quanto cada critério pesa na nota final. Critérios sem informação na vaga são ignorados (não contam como zero).</p>
            <div className="space-y-2.5">
              {Object.entries(prefs.match_weights).map(([k, v]) => (
                <div key={k} className="grid grid-cols-[1fr_120px_44px] items-center gap-3 text-sm">
                  <label htmlFor={`w-${k}`}>{prefs.weight_labels[k] || k}</label>
                  <input id={`w-${k}`} type="range" min={0} max={40} value={v} onChange={(e) => setPrefs({ ...prefs, match_weights: { ...prefs.match_weights, [k]: Number(e.target.value) } })} className="accent-brand-600" />
                  <span className="text-right tabular-nums text-slate-500">{Math.round((v / total) * 100)}%</span>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Empresas">
            <div className="space-y-4">
              <Field label="Empresas favoritas" hint="Recebem destaque e sempre geram alerta."><TagInput value={prefs.favorite_companies} onChange={(v) => setPrefs({ ...prefs, favorite_companies: v })} tone="green" /></Field>
              <Field label="Empresas bloqueadas" hint="Vagas dessas empresas são ocultadas e não geram alertas."><TagInput value={prefs.blocked_companies} onChange={(v) => setPrefs({ ...prefs, blocked_companies: v })} tone="red" /></Field>
            </div>
          </Card>
        </div>
        <button className="btn-primary" onClick={savePrefs} disabled={saving}>{saving ? <Spinner /> : <Save className="h-4 w-4" />} Salvar pesos e empresas</button>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card title="Alterar senha">
            <div className="space-y-3">
              <Field label="Senha atual"><input className="input" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
              <Field label="Nova senha" hint="Mínimo de 8 caracteres, com letras e números."><input className="input" type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
              <button className="btn-secondary" onClick={changePassword} disabled={!pw.current_password || pw.new_password.length < 8}>Alterar senha</button>
            </div>
          </Card>
          <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" /> Privacidade (LGPD)</span>}>
            <div className="space-y-4 text-sm">
              <p className="text-slate-500">Seus dados são usados apenas para buscar e avaliar vagas para você. Nenhuma candidatura é enviada sem sua ação.</p>
              <a className="btn-secondary" href="/api/privacy/export"><Download className="h-4 w-4" /> Baixar todos os meus dados (JSON)</a>
              <div className="rounded-lg border border-rose-200 p-3 dark:border-rose-900/60">
                <p className="mb-2 font-medium text-rose-700 dark:text-rose-400">Excluir conta e todos os dados</p>
                <div className="flex flex-wrap gap-2">
                  <input className="input max-w-[220px]" type="password" placeholder="Confirme sua senha" value={delPw} onChange={(e) => setDelPw(e.target.value)} />
                  <button className="btn-danger" onClick={deleteAccount} disabled={!delPw}><Trash2 className="h-4 w-4" /> Excluir</button>
                </div>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

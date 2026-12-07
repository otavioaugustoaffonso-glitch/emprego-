"use client";

import { CheckCheck, Save } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Badge, Card, Empty, Field, Loading, PageHeader, Spinner, TagInput, Toggle } from "@/components/ui";
import { get, post, put } from "@/lib/api";
import { fmtDate } from "@/lib/format";

interface Notif { id: number; job_id: number | null; kind: string; title: string; body: string; read: boolean; created_at: string }
interface Log { id: number; channel: string; title: string; status: string; error: string | null; created_at: string }
interface Rules { channels: string[]; min_score: number; all_jobs: boolean; companies: string[]; remote_only: boolean }
interface Prefs { notification_rules: Rules; telegram_chat_id: string | null; notification_email: string | null; weekly_report_enabled: boolean; favorite_companies: string[] }

export default function NotificationsPage() {
  const [data, setData] = useState<{ items: Notif[]; delivery_log: Log[] } | null>(null);
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const load = useCallback(() => get<{ items: Notif[]; delivery_log: Log[] }>("/notifications").then(setData), []);
  useEffect(() => {
    load();
    get<Prefs>("/settings/preferences").then(setPrefs);
  }, [load]);

  if (!data || !prefs) return <Loading />;
  const r = prefs.notification_rules;
  const setRule = <K extends keyof Rules>(k: K, v: Rules[K]) => setPrefs({ ...prefs, notification_rules: { ...r, [k]: v } });
  const threshold = r.all_jobs ? "all" : String(r.min_score);

  const save = async () => {
    setSaving(true);
    try {
      await put("/settings/preferences", {
        notification_rules: r, telegram_chat_id: prefs.telegram_chat_id || null, notification_email: prefs.notification_email || null,
        weekly_report_enabled: prefs.weekly_report_enabled,
      });
      toast("Regras de alerta salvas.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader title="Notificações" subtitle="Alertas de novas vagas no sistema, por e-mail e Telegram — sem repetir a mesma vaga."
        actions={<button className="btn-secondary" onClick={() => post("/notifications/read-all").then(load)}><CheckCheck className="h-4 w-4" /> Marcar todas como lidas</button>} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="panel divide-y divide-line self-start lg:col-span-2">
          {data.items.length === 0 ? <Empty title="Nenhuma notificação ainda" /> : data.items.map((n) => (
            <div key={n.id} className={`flex gap-3 px-4 py-3.5 transition-colors hover:bg-subtle ${n.read ? "text-ink-2" : ""}`}>
              <span className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-accent"}`} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  {n.job_id ? <Link href={`/vagas/${n.job_id}`} className="font-medium hover:underline" onClick={() => post(`/notifications/${n.id}/read`)}>{n.title}</Link> : <span className="font-medium">{n.title}</span>}
                  {!n.read && <Badge tone="brand">nova</Badge>}
                  {n.kind === "reminder" && <Badge tone="amber">lembrete</Badge>}
                  {n.kind === "weekly_report" && <Badge tone="blue">relatório</Badge>}
                </div>
                <p className="mt-1 whitespace-pre-line break-words text-13 text-ink-3">{n.body}</p>
                <p className="mt-1 text-xs text-ink-3">{fmtDate(n.created_at, true)}</p>
              </div>
            </div>
          ))}
        </div>
        <div className="space-y-6">
          <Card title="Regras de alerta">
            <div className="space-y-4">
              <div>
                <span className="label">Canais</span>
                <div className="space-y-2 pt-1">
                  {[["in_app", "No sistema"], ["email", "E-mail"], ["telegram", "Telegram"]].map(([k, l]) => (
                    <Toggle key={k} checked={r.channels.includes(k)} onChange={(v) => setRule("channels", v ? [...r.channels, k] : r.channels.filter((c) => c !== k))} label={l} />
                  ))}
                </div>
              </div>
              <Field label="Avisar sobre">
                <select className="input" value={threshold} onChange={(e) => e.target.value === "all" ? setPrefs({ ...prefs, notification_rules: { ...r, all_jobs: true } }) : setPrefs({ ...prefs, notification_rules: { ...r, all_jobs: false, min_score: Number(e.target.value) } })}>
                  <option value="all">Todas as vagas encontradas</option>
                  <option value="70">Vagas acima de 70%</option>
                  <option value="80">Vagas acima de 80%</option>
                  <option value="90">Vagas acima de 90%</option>
                </select>
              </Field>
              <Toggle checked={r.remote_only} onChange={(v) => setRule("remote_only", v)} label="Somente vagas remotas" />
              <Field label="Sempre avisar vagas destas empresas" hint="Suas empresas favoritas (Configurações) também contam."><TagInput value={r.companies} onChange={(v) => setRule("companies", v)} tone="gray" /></Field>
              <Field label="E-mail para alertas" hint="Vazio = e-mail da conta. Requer SMTP em Configurações.">
                <input className="input" type="email" value={prefs.notification_email || ""} onChange={(e) => setPrefs({ ...prefs, notification_email: e.target.value })} />
              </Field>
              <Field label="Chat ID do Telegram" hint="Envie uma mensagem ao seu bot e obtenha o chat_id (ex.: via @userinfobot).">
                <input className="input" value={prefs.telegram_chat_id || ""} onChange={(e) => setPrefs({ ...prefs, telegram_chat_id: e.target.value })} />
              </Field>
              <Toggle checked={prefs.weekly_report_enabled} onChange={(v) => setPrefs({ ...prefs, weekly_report_enabled: v })} label="Receber relatório semanal (segunda-feira)" />
              <button className="btn-primary w-full" onClick={save} disabled={saving}>{saving ? <Spinner /> : <Save className="h-4 w-4" />} Salvar regras</button>
            </div>
          </Card>
          <Card title="Entregas por e-mail/Telegram">
            {data.delivery_log.length === 0 ? <p className="text-13 text-ink-3">Nenhum envio ainda.</p> : (
              <ul className="space-y-2 text-xs">
                {data.delivery_log.map((l) => (
                  <li key={l.id}>
                    <Badge tone={l.status === "sent" ? "green" : "red"}>{l.channel} · {l.status === "sent" ? "enviado" : "falhou"}</Badge> {l.title}
                    {l.error && <Alert tone="error">{l.error}</Alert>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

"use client";

import { Bell, CheckCircle2, ExternalLink, Flag, Plus, StickyNote, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Badge, Empty, Field, Loading, PageHeader } from "@/components/ui";
import { del, get, patch, post, put } from "@/lib/api";
import { fmtDate, STATUS_LABEL } from "@/lib/format";

interface AppItem {
  id: number;
  job_id: number;
  status: string;
  notes: string | null;
  applied_at: string | null;
  contacts: { name?: string; role?: string; email?: string; phone?: string }[];
  updated_at: string;
  score: number | null;
  job: { title: string; company: string | null; location: string | null; url: string; source: string; status: string } | null;
  events?: { id: number; kind: string; title: string; details: string | null; due_at: string | null; done: boolean; created_at: string }[];
}

const COLUMNS = Object.keys(STATUS_LABEL);
const EVENT_ICON: Record<string, React.ReactNode> = {
  status: <Flag className="h-3.5 w-3.5" />, stage: <CheckCircle2 className="h-3.5 w-3.5" />, note: <StickyNote className="h-3.5 w-3.5" />, reminder: <Bell className="h-3.5 w-3.5" />,
};

function Drawer({ id, onClose, onChange }: { id: number; onClose: () => void; onChange: () => void }) {
  const [a, setA] = useState<AppItem | null>(null);
  const [notes, setNotes] = useState("");
  const [ev, setEv] = useState({ kind: "stage", title: "", details: "", due_at: "" });
  const [contact, setContact] = useState({ name: "", role: "", email: "", phone: "" });
  const toast = useToast();
  useEffect(() => {
    get<AppItem>(`/applications/${id}`).then((d) => { setA(d); setNotes(d.notes || ""); });
  }, [id]);
  if (!a) return null;
  const update = async (body: Record<string, unknown>) => {
    const d = await put<AppItem>(`/applications/by-job/${a.job_id}`, { status: a.status, ...body });
    setA(d);
    onChange();
  };
  const addEvent = async () => {
    if (!ev.title) return;
    try {
      const d = await post<AppItem>(`/applications/${a.id}/events`, { ...ev, due_at: ev.due_at ? new Date(ev.due_at).toISOString() : null });
      setA(d);
      setEv({ kind: "stage", title: "", details: "", due_at: "" });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30" onClick={onClose}>
      <div className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-xl dark:bg-slate-900" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-2">
          <div>
            <Link href={`/vagas/${a.job_id}`} className="text-lg font-semibold hover:text-brand-600">{a.job?.title}</Link>
            <p className="text-sm text-slate-500">{a.job?.company || "Empresa não informada"}</p>
            {a.job && <a href={a.job.url} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs text-brand-600">Vaga original <ExternalLink className="h-3 w-3" /></a>}
          </div>
          <button className="btn-ghost p-1" onClick={onClose} aria-label="Fechar"><X className="h-5 w-5" /></button>
        </div>
        <div className="space-y-5">
          <Field label="Etapa">
            <select className="input" value={a.status} onChange={(e) => update({ status: e.target.value })}>
              {COLUMNS.map((c) => <option key={c} value={c}>{STATUS_LABEL[c]}</option>)}
            </select>
          </Field>
          <Field label="Data da candidatura" hint="Registro manual: o JobFinder nunca se candidata por você.">
            <input className="input" type="date" value={a.applied_at ? a.applied_at.slice(0, 10) : ""} onChange={(e) => update({ applied_at: e.target.value ? new Date(e.target.value + "T12:00:00").toISOString() : null })} />
          </Field>
          <Field label="Observações">
            <textarea className="input min-h-[90px]" value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => notes !== (a.notes || "") && update({ notes })} />
          </Field>
          <div>
            <span className="label">Contatos</span>
            <ul className="mb-2 space-y-1 text-sm">
              {a.contacts.map((c, i) => (
                <li key={i} className="flex items-center justify-between rounded bg-slate-50 px-2 py-1 dark:bg-slate-800/50">
                  <span>{c.name} {c.role && `· ${c.role}`} {c.email && `· ${c.email}`} {c.phone && `· ${c.phone}`}</span>
                  <button className="text-slate-400 hover:text-rose-600" onClick={() => update({ contacts: a.contacts.filter((_, j) => j !== i) })} aria-label="Remover contato"><Trash2 className="h-3.5 w-3.5" /></button>
                </li>
              ))}
            </ul>
            <div className="grid grid-cols-2 gap-2">
              <input className="input" placeholder="Nome" value={contact.name} onChange={(e) => setContact({ ...contact, name: e.target.value })} />
              <input className="input" placeholder="Cargo" value={contact.role} onChange={(e) => setContact({ ...contact, role: e.target.value })} />
              <input className="input" placeholder="E-mail" value={contact.email} onChange={(e) => setContact({ ...contact, email: e.target.value })} />
              <input className="input" placeholder="Telefone" value={contact.phone} onChange={(e) => setContact({ ...contact, phone: e.target.value })} />
            </div>
            <button className="btn-ghost mt-1 text-xs" disabled={!contact.name} onClick={() => { update({ contacts: [...a.contacts, contact] }); setContact({ name: "", role: "", email: "", phone: "" }); }}><Plus className="h-3 w-3" /> Adicionar contato</button>
          </div>
          <div>
            <span className="label">Etapas, observações e lembretes</span>
            <div className="grid grid-cols-3 gap-2">
              <select className="input" value={ev.kind} onChange={(e) => setEv({ ...ev, kind: e.target.value })}>
                <option value="stage">Etapa do processo</option><option value="note">Observação</option><option value="reminder">Lembrete</option>
              </select>
              <input className="input col-span-2" placeholder="Título (ex.: Entrevista técnica)" value={ev.title} onChange={(e) => setEv({ ...ev, title: e.target.value })} />
              <input className="input col-span-2" placeholder="Detalhes" value={ev.details} onChange={(e) => setEv({ ...ev, details: e.target.value })} />
              <input className="input" type="datetime-local" value={ev.due_at} onChange={(e) => setEv({ ...ev, due_at: e.target.value })} aria-label="Data" />
            </div>
            <button className="btn-secondary mt-2" onClick={addEvent}><Plus className="h-4 w-4" /> Registrar</button>
            <ol className="mt-4 space-y-2 border-l border-slate-200 pl-4 dark:border-slate-700">
              {a.events?.map((e) => (
                <li key={e.id} className="text-sm">
                  <div className="flex items-center gap-2">
                    {EVENT_ICON[e.kind]}
                    <span className={e.done ? "line-through opacity-60" : "font-medium"}>{e.title}</span>
                    {e.kind === "reminder" && !e.done && (
                      <button className="text-xs text-brand-600" onClick={async () => setA(await patch(`/applications/${a.id}/events/${e.id}`, { done: true }))}>concluir</button>
                    )}
                    {e.kind !== "status" && <button className="ml-auto text-slate-400 hover:text-rose-600" onClick={async () => setA(await del(`/applications/${a.id}/events/${e.id}`))} aria-label="Excluir"><Trash2 className="h-3.5 w-3.5" /></button>}
                  </div>
                  {e.details && <p className="text-xs text-slate-500">{e.details}</p>}
                  <p className="text-[11px] text-slate-400">{e.due_at ? `Para ${fmtDate(e.due_at, true)} · ` : ""}registrado {fmtDate(e.created_at, true)}</p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ApplicationsPage() {
  const [apps, setApps] = useState<AppItem[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [dragging, setDragging] = useState<AppItem | null>(null);
  const load = useCallback(() => get<AppItem[]>("/applications").then(setApps), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!apps) return <Loading />;

  const move = async (a: AppItem, status: string) => {
    if (a.status === status) return;
    setApps(apps.map((x) => (x.id === a.id ? { ...x, status } : x)));
    await put(`/applications/by-job/${a.job_id}`, { status });
    load();
  };

  return (
    <>
      <PageHeader title="Candidaturas" subtitle="Toque num cartão para mudar a etapa e registrar observações, contatos e lembretes. No computador, também dá para arrastar entre as etapas." />
      {apps.length === 0 ? (
        <Empty title="Nenhuma vaga em acompanhamento">Abra uma vaga e mude a etapa para “Interessante” ou “Quero me candidatar”.</Empty>
      ) : (
        <>
        {/* Celular: lista agrupada por etapa (arrastar não funciona em tela de toque) */}
        <div className="space-y-5 lg:hidden">
          {COLUMNS.map((col) => {
            const items = apps.filter((a) => a.status === col);
            if (!items.length) return null;
            return (
              <section key={col}>
                <h2 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{STATUS_LABEL[col]} <Badge>{items.length}</Badge></h2>
                <div className="space-y-2">
                  {items.map((a) => (
                    <button key={a.id} onClick={() => setOpen(a.id)} className="card flex w-full items-center gap-3 p-3 text-left text-sm active:bg-slate-50 dark:active:bg-slate-800">
                      <div className="min-w-0 flex-1">
                        <div className="font-medium">{a.job?.title}</div>
                        <div className="text-xs text-slate-500">{a.job?.company || "Empresa não informada"}</div>
                      </div>
                      {a.score != null && <span className="text-xs font-semibold text-slate-500">{a.score}%</span>}
                    </button>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
        <div className="hidden gap-4 overflow-x-auto pb-4 lg:flex">
          {COLUMNS.map((col) => {
            const items = apps.filter((a) => a.status === col);
            return (
              <div key={col} className="w-64 shrink-0 rounded-xl bg-slate-100/70 p-2 dark:bg-slate-900/60"
                onDragOver={(e) => e.preventDefault()} onDrop={() => dragging && move(dragging, col)}>
                <div className="mb-2 flex items-center justify-between px-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {STATUS_LABEL[col]} <Badge>{items.length}</Badge>
                </div>
                <div className="min-h-[60px] space-y-2">
                  {items.map((a) => (
                    <button key={a.id} draggable onDragStart={() => setDragging(a)} onClick={() => setOpen(a.id)}
                      className="card w-full p-3 text-left text-sm hover:border-brand-300">
                      <div className="font-medium">{a.job?.title}</div>
                      <div className="text-xs text-slate-500">{a.job?.company || "Empresa não informada"}</div>
                      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
                        {a.score != null && <span>{a.score}%</span>}
                        <span>{a.applied_at ? `aplicado ${fmtDate(a.applied_at)}` : `atualizado ${fmtDate(a.updated_at)}`}</span>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
        </>
      )}
      {open && <Drawer id={open} onClose={() => setOpen(null)} onChange={load} />}
    </>
  );
}

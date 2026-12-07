"use client";

import clsx from "clsx";
import { ArrowUpRight, Bell, Check, Flag, SquareKanban, Plus, StickyNote, Trash2, X } from "lucide-react";
import Link from "next/link";
import { ReactNode, useCallback, useEffect, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Empty, Field, Loading, PageHeader } from "@/components/ui";
import { del, get, patch, post, put } from "@/lib/api";
import { fmtDate, scoreTone, STATUS_LABEL } from "@/lib/format";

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
const EVENT_ICON: Record<string, ReactNode> = {
  status: <Flag className="h-3 w-3" />, stage: <Check className="h-3 w-3" />, note: <StickyNote className="h-3 w-3" />, reminder: <Bell className="h-3 w-3" />,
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
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);

  const update = async (body: Record<string, unknown>) => {
    if (!a) return;
    const d = await put<AppItem>(`/applications/by-job/${a.job_id}`, { status: a.status, ...body });
    setA(d);
    onChange();
  };
  const addEvent = async () => {
    if (!a || !ev.title) return;
    try {
      const d = await post<AppItem>(`/applications/${a.id}/events`, { ...ev, due_at: ev.due_at ? new Date(ev.due_at).toISOString() : null });
      setA(d);
      setEv({ kind: "stage", title: "", details: "", due_at: "" });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex animate-fade-in justify-end bg-black/25" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Detalhes da candidatura"
        className="flex h-full w-full max-w-[480px] animate-slide-in flex-col border-l border-line bg-surface shadow-pop" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          {a ? (
            <div className="min-w-0">
              <Link href={`/vagas/${a.job_id}`} className="block text-sm font-semibold hover:underline">{a.job?.title}</Link>
              <p className="mt-0.5 text-xs text-ink-3">
                {a.job?.company || "Empresa não informada"}
                {a.job && <> · <a href={a.job.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 hover:text-ink">vaga original <ArrowUpRight className="h-3 w-3" /></a></>}
              </p>
            </div>
          ) : <span />}
          <button className="btn-icon -mr-2 -mt-1" onClick={onClose} aria-label="Fechar"><X className="h-4 w-4" /></button>
        </div>

        {!a ? <div className="p-5"><Loading rows={3} /></div> : (
          <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Etapa">
                <select className="input" value={a.status} onChange={(e) => update({ status: e.target.value })}>
                  {COLUMNS.map((c) => <option key={c} value={c}>{STATUS_LABEL[c]}</option>)}
                </select>
              </Field>
              <Field label="Data da candidatura">
                <input className="input" type="date" value={a.applied_at ? a.applied_at.slice(0, 10) : ""} onChange={(e) => update({ applied_at: e.target.value ? new Date(e.target.value + "T12:00:00").toISOString() : null })} />
              </Field>
              <p className="col-span-2 -mt-1 text-xs text-ink-3">Registro manual. O JobFinder nunca se candidata por você.</p>
            </div>

            <Field label="Observações">
              <textarea className="input h-auto min-h-[88px] py-2" value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => notes !== (a.notes || "") && update({ notes })} />
            </Field>

            <div>
              <span className="label">Contatos</span>
              {a.contacts.length > 0 && (
                <ul className="mb-2 divide-y divide-line rounded-md border border-line text-13">
                  {a.contacts.map((c, i) => (
                    <li key={i} className="flex items-center justify-between gap-2 px-3 py-1.5">
                      <span className="min-w-0 truncate"><span className="font-medium">{c.name}</span><span className="text-ink-3">{[c.role, c.email, c.phone].filter(Boolean).map((x) => ` · ${x}`)}</span></span>
                      <button className="text-ink-3 hover:text-danger" onClick={() => update({ contacts: a.contacts.filter((_, j) => j !== i) })} aria-label="Remover contato"><Trash2 className="h-3.5 w-3.5" /></button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="grid grid-cols-2 gap-2">
                <input className="input" placeholder="Nome" value={contact.name} onChange={(e) => setContact({ ...contact, name: e.target.value })} />
                <input className="input" placeholder="Cargo" value={contact.role} onChange={(e) => setContact({ ...contact, role: e.target.value })} />
                <input className="input" placeholder="E-mail" value={contact.email} onChange={(e) => setContact({ ...contact, email: e.target.value })} />
                <input className="input" placeholder="Telefone" value={contact.phone} onChange={(e) => setContact({ ...contact, phone: e.target.value })} />
              </div>
              <button className="btn-ghost btn-sm mt-1.5 -ml-2" disabled={!contact.name} onClick={() => { update({ contacts: [...a.contacts, contact] }); setContact({ name: "", role: "", email: "", phone: "" }); }}>
                <Plus className="h-3.5 w-3.5" /> Adicionar contato
              </button>
            </div>

            <div>
              <span className="label">Linha do tempo</span>
              <div className="space-y-2 rounded-md border border-line p-3">
                <div className="grid grid-cols-3 gap-2">
                  <select className="input" value={ev.kind} onChange={(e) => setEv({ ...ev, kind: e.target.value })} aria-label="Tipo">
                    <option value="stage">Etapa</option><option value="note">Observação</option><option value="reminder">Lembrete</option>
                  </select>
                  <input className="input col-span-2" placeholder="Título (ex.: Entrevista técnica)" value={ev.title} onChange={(e) => setEv({ ...ev, title: e.target.value })} />
                  <input className="input col-span-3 sm:col-span-2" placeholder="Detalhes" value={ev.details} onChange={(e) => setEv({ ...ev, details: e.target.value })} />
                  <input className="input col-span-3 sm:col-span-1" type="datetime-local" value={ev.due_at} onChange={(e) => setEv({ ...ev, due_at: e.target.value })} aria-label="Data" />
                </div>
                <div className="flex justify-end"><button className="btn-secondary btn-sm" onClick={addEvent} disabled={!ev.title}><Plus className="h-3.5 w-3.5" /> Registrar</button></div>
              </div>
              <ol className="mt-4 space-y-3">
                {a.events?.map((e) => (
                  <li key={e.id} className="group flex gap-3 text-13">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-line bg-subtle text-ink-3">{EVENT_ICON[e.kind]}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className={e.done ? "text-ink-3 line-through" : "font-medium"}>{e.title}</span>
                        {e.kind === "reminder" && !e.done && (
                          <button className="text-xs text-accent-ink hover:underline" onClick={async () => setA(await patch(`/applications/${a.id}/events/${e.id}`, { done: true }))}>concluir</button>
                        )}
                        {e.kind !== "status" && (
                          <button className="ml-auto text-ink-3 opacity-0 transition-opacity hover:text-danger group-hover:opacity-100 focus:opacity-100" onClick={async () => setA(await del(`/applications/${a.id}/events/${e.id}`))} aria-label="Excluir">
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                      {e.details && <p className="text-xs text-ink-2">{e.details}</p>}
                      <p className="text-2xs text-ink-3">{e.due_at ? `Para ${fmtDate(e.due_at, true)} · ` : ""}registrado {fmtDate(e.created_at, true)}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function AppRow({ a, onOpen, draggable, onDragStart }: { a: AppItem; onOpen: () => void; draggable?: boolean; onDragStart?: () => void }) {
  return (
    <button draggable={draggable} onDragStart={onDragStart} onClick={onOpen}
      className="w-full rounded-md border border-line bg-surface px-3 py-2.5 text-left transition-[border-color,box-shadow] duration-100 hover:border-line-strong hover:shadow-[0_1px_2px_rgb(0_0_0/0.05)] active:bg-subtle">
      <div className="line-clamp-2 text-13 font-medium leading-5">{a.job?.title}</div>
      <div className="mt-0.5 truncate text-xs text-ink-3">{a.job?.company || "Empresa não informada"}</div>
      <div className="mt-2 flex items-center justify-between text-2xs text-ink-3">
        {a.score != null ? <span className={clsx("font-semibold tabular-nums", scoreTone(a.score))}>{a.score}</span> : <span />}
        <span>{a.applied_at ? `aplicado ${fmtDate(a.applied_at)}` : `atualizado ${fmtDate(a.updated_at)}`}</span>
      </div>
    </button>
  );
}

export default function ApplicationsPage() {
  const [apps, setApps] = useState<AppItem[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [dragging, setDragging] = useState<AppItem | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const load = useCallback(() => get<AppItem[]>("/applications").then(setApps), []);
  const close = useCallback(() => setOpen(null), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!apps) return <Loading />;

  const move = async (a: AppItem, status: string) => {
    setOver(null);
    if (a.status === status) return;
    setApps(apps.map((x) => (x.id === a.id ? { ...x, status } : x)));
    await put(`/applications/by-job/${a.job_id}`, { status });
    load();
  };

  return (
    <>
      <PageHeader title="Candidaturas" subtitle="Acompanhe cada vaga por etapa. No computador, arraste entre as colunas; no celular, toque para mudar a etapa." />
      {apps.length === 0 ? (
        <div className="panel">
          <Empty icon={<SquareKanban className="h-4 w-4" />} title="Nenhuma vaga em acompanhamento" action={<Link href="/vagas" className="btn-secondary">Ver vagas</Link>}>
            Abra uma vaga e mude a etapa para Interessante ou Quero me candidatar.
          </Empty>
        </div>
      ) : (
        <>
          {/* Celular: lista por etapa (arrastar não funciona bem no toque) */}
          <div className="space-y-6 lg:hidden">
            {COLUMNS.map((col) => {
              const items = apps.filter((a) => a.status === col);
              if (!items.length) return null;
              return (
                <section key={col}>
                  <h2 className="mb-2 flex items-center gap-2 text-xs font-medium text-ink-2">
                    {STATUS_LABEL[col]} <span className="tabular-nums text-ink-3">{items.length}</span>
                  </h2>
                  <div className="space-y-2">{items.map((a) => <AppRow key={a.id} a={a} onOpen={() => setOpen(a.id)} />)}</div>
                </section>
              );
            })}
          </div>

          <div className="-mx-4 hidden gap-3 overflow-x-auto px-4 pb-4 sm:-mx-6 sm:px-6 lg:-mx-10 lg:flex lg:px-10">
            {COLUMNS.map((col) => {
              const items = apps.filter((a) => a.status === col);
              return (
                <div key={col}
                  className={clsx("flex w-[248px] shrink-0 flex-col rounded-lg border p-1.5 transition-colors duration-100", over === col ? "border-line-strong bg-hover" : "border-transparent bg-subtle")}
                  onDragOver={(e) => { e.preventDefault(); setOver(col); }}
                  onDragLeave={() => setOver((o) => (o === col ? null : o))}
                  onDrop={() => dragging && move(dragging, col)}>
                  <div className="flex h-8 items-center justify-between px-1.5 text-xs font-medium text-ink-2">
                    {STATUS_LABEL[col]} <span className="tabular-nums text-ink-3">{items.length}</span>
                  </div>
                  <div className="min-h-[72px] space-y-1.5">
                    {items.map((a) => <AppRow key={a.id} a={a} draggable onDragStart={() => setDragging(a)} onOpen={() => setOpen(a.id)} />)}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
      {open && <Drawer id={open} onClose={close} onChange={load} />}
    </>
  );
}

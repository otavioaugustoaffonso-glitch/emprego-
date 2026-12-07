"use client";

import { FileUp, Plus, Save, Trash2, Wand2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useToast } from "@/components/app-shell";
import { Alert, Card, Field, Loading, PageHeader, Spinner, TagInput, Toggle } from "@/components/ui";
import { api, get, put } from "@/lib/api";
import { EDUCATION_LABEL, SENIORITY_LABEL } from "@/lib/format";
import type { Profile } from "@/lib/types";

const EMPTY: Profile = {
  full_name: "", current_title: "", desired_titles: [], area: "", seniority: null, years_experience: null, education: [], education_level: null,
  courses: [], certifications: [], experiences: [], activities: [], technical_skills: [], soft_skills: [], languages: [], tools: [], summary: "",
  salary_min: null, salary_ideal: null, salary_currency: "BRL", work_modes: [], city: "", state: "", country: "Brasil", max_commute_km: null,
  travel_available: false, relocation_available: false, contract_types: [], keywords_required: [], keywords_desired: [], keywords_excluded: [],
};
const LEVELS = ["básico", "intermediário", "avançado", "fluente", "nativo"];

type Parsed = Partial<Profile> & { suggested_keywords?: string[] };

export default function ProfilePage() {
  const [p, setP] = useState<Profile | null>(null);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [draft, setDraft] = useState<{ parsed: Parsed; parser: string; filename: string; ai_error?: string } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const toast = useToast();

  useEffect(() => {
    get<Profile>("/profile").then((d) => setP({ ...EMPTY, ...Object.fromEntries(Object.entries(d).filter(([, v]) => v !== null)) } as Profile));
  }, []);

  if (!p) return <Loading />;
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP({ ...p, [k]: v });
  const toggleIn = (k: "work_modes" | "contract_types", v: string) => set(k, p[k].includes(v) ? p[k].filter((x) => x !== v) : [...p[k], v]);

  const save = async () => {
    setSaving(true);
    try {
      const body = { ...p, years_experience: p.years_experience === null || (p.years_experience as unknown) === "" ? null : Number(p.years_experience),
        salary_min: p.salary_min ? Number(p.salary_min) : null, salary_ideal: p.salary_ideal ? Number(p.salary_ideal) : null,
        max_commute_km: p.max_commute_km ? Number(p.max_commute_km) : null };
      const saved = await put<Profile>("/profile", body);
      setP({ ...EMPTY, ...Object.fromEntries(Object.entries(saved).filter(([, v]) => v !== null)) } as Profile);
      toast("Perfil salvo. As notas de compatibilidade estão sendo recalculadas.");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const upload = async (file: File) => {
    setUploading(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api<{ parsed: Parsed; parser: string; filename: string; ai_error?: string }>("/resumes", { method: "POST", body: fd });
      setDraft(res);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const applyDraft = () => {
    if (!draft) return;
    const d = draft.parsed;
    const merge = (a: string[] = [], b: string[] = []) => Array.from(new Set([...a, ...b]));
    setP({
      ...p,
      full_name: d.full_name || p.full_name,
      current_title: d.current_title || p.current_title,
      desired_titles: merge(p.desired_titles, d.desired_titles),
      area: d.area || p.area,
      summary: d.summary || p.summary,
      seniority: d.seniority || p.seniority,
      years_experience: d.years_experience ?? p.years_experience,
      education_level: d.education_level || p.education_level,
      education: d.education?.length ? d.education : p.education,
      courses: merge(p.courses, d.courses),
      certifications: merge(p.certifications, d.certifications),
      experiences: d.experiences?.length ? d.experiences : p.experiences,
      activities: merge(p.activities, d.activities),
      technical_skills: merge(p.technical_skills, d.technical_skills),
      tools: merge(p.tools, d.tools),
      soft_skills: merge(p.soft_skills, d.soft_skills),
      languages: d.languages?.length ? d.languages : p.languages,
      keywords_desired: merge(p.keywords_desired, d.suggested_keywords),
    });
    setDraft(null);
    toast("Dados do currículo aplicados. Revise e clique em Salvar perfil.", "info");
  };

  return (
    <>
      <PageHeader
        title="Perfil profissional"
        subtitle="Estas informações geram as pesquisas e calculam a compatibilidade de cada vaga."
        actions={
          <>
            <input ref={fileRef} type="file" accept=".pdf,.docx" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            <button className="btn-secondary" onClick={() => fileRef.current?.click()} disabled={uploading}>
              {uploading ? <Spinner /> : <FileUp className="h-4 w-4" />} Importar currículo (PDF/DOCX)
            </button>
            <button className="btn-primary" onClick={save} disabled={saving}>
              {saving ? <Spinner /> : <Save className="h-4 w-4" />} Salvar perfil
            </button>
          </>
        }
      />

      {draft && (
        <Card className="mb-6 border-line-strong" title={<span className="flex items-center gap-2"><Wand2 className="h-4 w-4 text-accent-ink" /> Dados extraídos de “{draft.filename}” ({draft.parser === "ai" ? "IA" : "regras automáticas"}) — revise antes de aplicar</span>}>
          {draft.ai_error && <div className="mb-3"><Alert tone="warn">IA indisponível ({draft.ai_error}); usada extração por regras.</Alert></div>}
          <dl className="grid gap-3 text-13 sm:grid-cols-2">
            <div><dt className="label">Nome</dt><dd>{draft.parsed.full_name || "—"}</dd></div>
            <div><dt className="label">Cargo atual</dt><dd>{draft.parsed.current_title || "—"}</dd></div>
            <div><dt className="label">Experiência</dt><dd>{draft.parsed.years_experience != null ? `${draft.parsed.years_experience} anos` : "—"}</dd></div>
            <div><dt className="label">Formação</dt><dd>{EDUCATION_LABEL[draft.parsed.education_level || ""] || "—"}</dd></div>
            <div className="sm:col-span-2"><dt className="label">Competências técnicas e ferramentas</dt><dd>{[...(draft.parsed.technical_skills || []), ...(draft.parsed.tools || [])].join(", ") || "—"}</dd></div>
            <div><dt className="label">Comportamentais</dt><dd>{draft.parsed.soft_skills?.join(", ") || "—"}</dd></div>
            <div><dt className="label">Idiomas</dt><dd>{draft.parsed.languages?.map((l) => `${l.name} (${l.level})`).join(", ") || "—"}</dd></div>
            <div className="sm:col-span-2"><dt className="label">Experiências</dt><dd>{draft.parsed.experiences?.map((e) => `${e.title}${e.company ? " — " + e.company : ""} (${e.start || "?"} a ${e.end || "?"})`).join("; ") || "—"}</dd></div>
            <div className="sm:col-span-2"><dt className="label">Palavras-chave sugeridas</dt><dd>{draft.parsed.suggested_keywords?.join(", ") || "—"}</dd></div>
          </dl>
          <div className="mt-4 flex gap-2">
            <button className="btn-primary" onClick={applyDraft}>Aplicar ao formulário</button>
            <button className="btn-ghost" onClick={() => setDraft(null)}>Descartar</button>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Dados profissionais">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nome completo"><input className="input" value={p.full_name || ""} onChange={(e) => set("full_name", e.target.value)} /></Field>
            <Field label="Cargo atual"><input className="input" value={p.current_title || ""} onChange={(e) => set("current_title", e.target.value)} /></Field>
            <div className="sm:col-span-2">
              <Field label="Cargos desejados" hint="Pressione Enter após cada cargo. Ex.: Analista de Dados, Cientista de Dados">
                <TagInput value={p.desired_titles} onChange={(v) => set("desired_titles", v)} placeholder="Digite um cargo e Enter" />
              </Field>
            </div>
            <Field label="Área de atuação"><input className="input" value={p.area || ""} onChange={(e) => set("area", e.target.value)} placeholder="Ex.: Dados / BI" /></Field>
            <Field label="Senioridade">
              <select className="input" value={p.seniority || ""} onChange={(e) => set("seniority", e.target.value || null)}>
                <option value="">Calcular pelo tempo de experiência</option>
                {Object.entries(SENIORITY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="Tempo de experiência (anos)"><input className="input" type="number" min={0} step={0.5} value={p.years_experience ?? ""} onChange={(e) => set("years_experience", e.target.value === "" ? null : Number(e.target.value))} /></Field>
            <Field label="Formação (maior nível)">
              <select className="input" value={p.education_level || ""} onChange={(e) => set("education_level", e.target.value || null)}>
                <option value="">Não informar</option>
                {Object.entries(EDUCATION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <div className="sm:col-span-2">
              <Field label="Resumo profissional"><textarea className="input min-h-[90px]" value={p.summary || ""} onChange={(e) => set("summary", e.target.value)} /></Field>
            </div>
          </div>
        </Card>

        <Card title="Competências">
          <div className="space-y-4">
            <Field label="Competências técnicas"><TagInput value={p.technical_skills} onChange={(v) => set("technical_skills", v)} placeholder="Python, SQL, Power BI..." /></Field>
            <Field label="Ferramentas e tecnologias"><TagInput value={p.tools} onChange={(v) => set("tools", v)} placeholder="Excel, Jira, Git..." /></Field>
            <Field label="Competências comportamentais"><TagInput value={p.soft_skills} onChange={(v) => set("soft_skills", v)} placeholder="Comunicação, Liderança..." tone="blue" /></Field>
            <Field label="Certificações"><TagInput value={p.certifications} onChange={(v) => set("certifications", v)} tone="gray" /></Field>
            <Field label="Cursos"><TagInput value={p.courses} onChange={(v) => set("courses", v)} tone="gray" /></Field>
            <div>
              <span className="label">Idiomas</span>
              <div className="space-y-2">
                {p.languages.map((l, i) => (
                  <div key={i} className="flex gap-2">
                    <input className="input" value={l.name} onChange={(e) => set("languages", p.languages.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} placeholder="Idioma" />
                    <select className="input" value={l.level} onChange={(e) => set("languages", p.languages.map((x, j) => (j === i ? { ...x, level: e.target.value } : x)))}>
                      {LEVELS.map((lv) => <option key={lv}>{lv}</option>)}
                    </select>
                    <button className="btn-ghost" onClick={() => set("languages", p.languages.filter((_, j) => j !== i))} aria-label="Remover idioma"><Trash2 className="h-4 w-4" /></button>
                  </div>
                ))}
                <button className="btn-ghost text-xs" onClick={() => set("languages", [...p.languages, { name: "Inglês", level: "intermediário" }])}><Plus className="h-3 w-3" /> Adicionar idioma</button>
              </div>
            </div>
          </div>
        </Card>

        <Card title="Experiências profissionais" className="lg:col-span-2">
          <div className="space-y-3">
            {p.experiences.map((x, i) => (
              <div key={i} className="grid gap-2 rounded-lg border border-line p-3 sm:grid-cols-4">
                <input className="input" placeholder="Cargo" value={x.title || ""} onChange={(e) => set("experiences", p.experiences.map((y, j) => (j === i ? { ...y, title: e.target.value } : y)))} />
                <input className="input" placeholder="Empresa" value={x.company || ""} onChange={(e) => set("experiences", p.experiences.map((y, j) => (j === i ? { ...y, company: e.target.value } : y)))} />
                <input className="input" placeholder="Início (AAAA-MM)" value={x.start || ""} onChange={(e) => set("experiences", p.experiences.map((y, j) => (j === i ? { ...y, start: e.target.value } : y)))} />
                <div className="flex gap-2">
                  <input className="input" placeholder="Fim ou 'atual'" value={x.end || ""} onChange={(e) => set("experiences", p.experiences.map((y, j) => (j === i ? { ...y, end: e.target.value } : y)))} />
                  <button className="btn-ghost" onClick={() => set("experiences", p.experiences.filter((_, j) => j !== i))} aria-label="Remover experiência"><Trash2 className="h-4 w-4" /></button>
                </div>
                <textarea className="input sm:col-span-4" placeholder="Principais atividades" value={x.description || ""} onChange={(e) => set("experiences", p.experiences.map((y, j) => (j === i ? { ...y, description: e.target.value } : y)))} />
              </div>
            ))}
            <button className="btn-ghost text-xs" onClick={() => set("experiences", [...p.experiences, { title: "", company: "", start: "", end: "", description: "" }])}><Plus className="h-3 w-3" /> Adicionar experiência</button>
          </div>
          <div className="mt-4">
            <Field label="Principais atividades desempenhadas"><TagInput value={p.activities} onChange={(v) => set("activities", v)} tone="gray" /></Field>
          </div>
        </Card>

        <Card title="Preferências">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Salário mínimo desejado (mensal)"><input className="input" type="number" min={0} value={p.salary_min ?? ""} onChange={(e) => set("salary_min", e.target.value === "" ? null : Number(e.target.value))} /></Field>
            <Field label="Salário ideal (mensal)"><input className="input" type="number" min={0} value={p.salary_ideal ?? ""} onChange={(e) => set("salary_ideal", e.target.value === "" ? null : Number(e.target.value))} /></Field>
            <Field label="Moeda">
              <select className="input" value={p.salary_currency} onChange={(e) => set("salary_currency", e.target.value)}>
                {["BRL", "USD", "EUR", "GBP"].map((c) => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Raio máximo de deslocamento (km)"><input className="input" type="number" min={0} value={p.max_commute_km ?? ""} onChange={(e) => set("max_commute_km", e.target.value === "" ? null : Number(e.target.value))} /></Field>
            <Field label="Cidade"><input className="input" value={p.city || ""} onChange={(e) => set("city", e.target.value)} /></Field>
            <Field label="Estado (UF)"><input className="input" maxLength={60} value={p.state || ""} onChange={(e) => set("state", e.target.value)} placeholder="SP" /></Field>
            <Field label="País"><input className="input" value={p.country || ""} onChange={(e) => set("country", e.target.value)} /></Field>
            <div>
              <span className="label">Modalidade</span>
              <div className="flex flex-wrap gap-3 pt-1 text-13">
                {[["remote", "Remoto"], ["hybrid", "Híbrido"], ["onsite", "Presencial"]].map(([k, v]) => (
                  <label key={k} className="flex items-center gap-1.5"><input type="checkbox" className="h-3.5 w-3.5 accent-[var(--accent)]" checked={p.work_modes.includes(k)} onChange={() => toggleIn("work_modes", k)} /> {v}</label>
                ))}
              </div>
            </div>
            <div className="sm:col-span-2">
              <span className="label">Tipo de contrato</span>
              <div className="flex flex-wrap gap-3 pt-1 text-13">
                {[["clt", "CLT"], ["pj", "PJ"], ["temporario", "Temporário"], ["estagio", "Estágio"], ["freelancer", "Freelancer"]].map(([k, v]) => (
                  <label key={k} className="flex items-center gap-1.5"><input type="checkbox" className="h-3.5 w-3.5 accent-[var(--accent)]" checked={p.contract_types.includes(k)} onChange={() => toggleIn("contract_types", k)} /> {v}</label>
                ))}
              </div>
            </div>
            <Toggle checked={p.travel_available} onChange={(v) => set("travel_available", v)} label="Disponível para viagens" />
            <Toggle checked={p.relocation_available} onChange={(v) => set("relocation_available", v)} label="Disponível para mudança" />
          </div>
        </Card>

        <Card title="Palavras-chave">
          <div className="space-y-4">
            <Field label="Obrigatórias" hint="Vagas sem estes termos perdem pontos."><TagInput value={p.keywords_required} onChange={(v) => set("keywords_required", v)} /></Field>
            <Field label="Desejáveis" hint="Dão um pequeno bônus quando aparecem."><TagInput value={p.keywords_desired} onChange={(v) => set("keywords_desired", v)} tone="green" /></Field>
            <Field label="Excluir vagas que contenham" hint="Ex.: estágio, call center. Essas vagas são descartadas."><TagInput value={p.keywords_excluded} onChange={(v) => set("keywords_excluded", v)} tone="red" /></Field>
          </div>
        </Card>
      </div>
      <div className="mt-6 flex justify-end">
        <button className="btn-primary" onClick={save} disabled={saving}>{saving ? <Spinner /> : <Save className="h-4 w-4" />} Salvar perfil</button>
      </div>
    </>
  );
}

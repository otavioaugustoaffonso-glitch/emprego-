export const MODE_LABEL: Record<string, string> = { remote: "Remoto", hybrid: "Híbrido", onsite: "Presencial" };
export const CONTRACT_LABEL: Record<string, string> = {
  clt: "CLT", pj: "PJ", temporario: "Temporário", estagio: "Estágio", freelancer: "Freelancer", full_time: "Tempo integral",
  part_time: "Meio período", contract: "Contrato",
};
export const STATUS_LABEL: Record<string, string> = {
  encontrada: "Encontrada", interessante: "Interessante", quero_candidatar: "Quero me candidatar",
  candidatura_realizada: "Candidatura realizada", entrevista: "Entrevista", aprovado: "Aprovado", reprovado: "Reprovado", descartado: "Descartado",
};
export const SENIORITY_LABEL: Record<string, string> = {
  estagio: "Estágio", trainee: "Trainee", junior: "Júnior", pleno: "Pleno", senior: "Sênior", especialista: "Especialista",
  lideranca: "Liderança", gestao: "Gestão",
};
export const EDUCATION_LABEL: Record<string, string> = {
  medio: "Ensino médio", tecnico: "Técnico", superior_cursando: "Superior (cursando)", superior: "Superior completo",
  pos_graduacao: "Pós-graduação / MBA", mestrado: "Mestrado", doutorado: "Doutorado",
};

export function fmtDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "Não informada";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Não informada";
  return d.toLocaleDateString("pt-BR", withTime ? { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" } : { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function relative(iso: string | null | undefined): string {
  if (!iso) return "—";
  const diff = Date.now() - new Date(iso).getTime();
  const future = diff < 0;
  const m = Math.round(Math.abs(diff) / 60000);
  const txt = m < 1 ? "agora" : m < 60 ? `${m} min` : m < 60 * 24 ? `${Math.round(m / 60)} h` : Math.round(m / 1440) === 1 ? "1 dia" : `${Math.round(m / 1440)} dias`;
  if (txt === "agora") return txt;
  return future ? `em ${txt}` : `há ${txt}`;
}

export function money(v: number | null | undefined, currency = "BRL"): string {
  if (v == null) return "";
  try {
    return v.toLocaleString("pt-BR", { style: "currency", currency: currency || "BRL", maximumFractionDigits: 0 });
  } catch {
    return `${currency} ${v.toLocaleString("pt-BR")}`;
  }
}

export function salaryLabel(j: { salary_min: number | null; salary_max: number | null; salary_currency: string | null; salary_period: string | null; salary_text: string | null }): string | null {
  if (j.salary_min == null && j.salary_max == null) return j.salary_text || null;
  const cur = j.salary_currency || "BRL";
  const per = j.salary_period === "year" ? "/ano" : j.salary_period === "hour" ? "/hora" : j.salary_period === "month" ? "/mês" : "";
  const range = j.salary_max && j.salary_max !== j.salary_min ? `${money(j.salary_min, cur)} – ${money(j.salary_max, cur)}` : money(j.salary_min ?? j.salary_max, cur);
  return `${range}${per}`;
}

/** Hierarquia por tom, não por arco-íris: só a faixa alta usa o acento. */
export function scoreTone(score: number): string {
  if (score >= 80) return "text-accent-ink";
  if (score >= 60) return "text-ink";
  if (score >= 40) return "text-ink-2";
  return "text-ink-3";
}

export function scoreBg(score: number): string {
  if (score >= 80) return "bg-accent";
  if (score >= 60) return "bg-ink-2";
  if (score >= 40) return "bg-ink-3";
  return "bg-line-strong";
}

export const APP_STATUS_ORDER = Object.keys(STATUS_LABEL);

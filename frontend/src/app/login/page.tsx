"use client";

import { Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Spinner } from "@/components/ui";
import { post } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ name: "", email: "", password: "", consent: false });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") await post("/auth/login", { email: form.email, password: form.password });
      else await post("/auth/register", form);
      router.replace(mode === "register" ? "/perfil" : "/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-gradient-to-br from-brand-700 via-brand-600 to-indigo-500 p-12 text-white lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <Sparkles className="h-5 w-5" /> JobFinder AI
        </div>
        <div>
          <h1 className="text-4xl font-semibold leading-tight">Seu recrutador pessoal, trabalhando 24 horas por dia.</h1>
          <p className="mt-4 max-w-md text-brand-100">
            Pesquisa vagas no Google, LinkedIn, Gupy, páginas de carreira e plataformas de emprego, calcula a compatibilidade com o seu perfil e avisa quando
            surge uma oportunidade boa.
          </p>
        </div>
        <p className="text-xs text-brand-200">Somente vagas reais, com link original. Nada de dados inventados.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4">
          <div>
            <h2 className="text-2xl font-semibold">{mode === "login" ? "Entrar" : "Criar conta"}</h2>
            <p className="mt-1 text-sm text-slate-500">{mode === "login" ? "Acesse seu painel de oportunidades." : "Leva menos de um minuto."}</p>
          </div>
          {error && <Alert tone="error">{error}</Alert>}
          {mode === "register" && (
            <label className="block">
              <span className="label">Nome</span>
              <input className="input" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </label>
          )}
          <label className="block">
            <span className="label">E-mail</span>
            <input className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          <label className="block">
            <span className="label">Senha</span>
            <input
              className="input"
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
            />
            {mode === "register" && <span className="mt-1 block text-xs text-slate-400">Mínimo de 8 caracteres, com letras e números.</span>}
          </label>
          {mode === "register" && (
            <label className="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input type="checkbox" className="mt-0.5" checked={form.consent} onChange={(e) => setForm({ ...form, consent: e.target.checked })} required />
              <span>
                Autorizo o tratamento dos meus dados profissionais (perfil, currículo e preferências) exclusivamente para buscar e analisar vagas, conforme a LGPD.
                Posso exportar ou excluir meus dados a qualquer momento em Configurações.
              </span>
            </label>
          )}
          <button className="btn-primary w-full" disabled={busy}>
            {busy && <Spinner />} {mode === "login" ? "Entrar" : "Criar conta"}
          </button>
          <p className="text-center text-sm text-slate-500">
            {mode === "login" ? "Ainda não tem conta?" : "Já tem conta?"}{" "}
            <button type="button" className="font-medium text-brand-600 hover:underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
              {mode === "login" ? "Cadastre-se" : "Entrar"}
            </button>
          </p>
        </form>
      </div>
    </div>
  );
}

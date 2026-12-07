"use client";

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
    <div className="flex min-h-screen flex-col">
      <div className="flex h-14 items-center gap-2 px-5 sm:px-8">
        <span className="flex h-6 w-6 items-center justify-center rounded-[5px] bg-primary text-on-primary" aria-hidden>
          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
            <circle cx="7" cy="7" r="3.6" />
            <path d="M9.8 9.8 13 13" />
          </svg>
        </span>
        <span className="text-13 font-semibold tracking-tight">JobFinder</span>
      </div>

      <div className="flex flex-1 items-start justify-center px-5 pb-16 pt-[12vh]">
        <div className="w-full max-w-[360px] animate-fade-in">
          <h1 className="text-[22px] font-semibold tracking-[-0.015em]">{mode === "login" ? "Entrar" : "Criar conta"}</h1>
          <p className="mt-1 text-13 text-ink-2">
            {mode === "login" ? "Acompanhe as vagas encontradas para o seu perfil." : "Seus dados ficam só nesta instalação e podem ser excluídos quando quiser."}
          </p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            {error && <Alert tone="error">{error}</Alert>}
            {mode === "register" && (
              <label className="block">
                <span className="label">Nome</span>
                <input className="input h-9" required minLength={2} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </label>
            )}
            <label className="block">
              <span className="label">E-mail</span>
              <input className="input h-9" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </label>
            <label className="block">
              <span className="label">Senha</span>
              <input
                className="input h-9"
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
              {mode === "register" && <span className="mt-1.5 block text-xs text-ink-3">Mínimo de 8 caracteres, com letras e números.</span>}
            </label>
            {mode === "register" && (
              <label className="flex items-start gap-2.5 text-xs leading-5 text-ink-2">
                <input type="checkbox" className="mt-[3px] h-3.5 w-3.5 accent-[var(--accent)]" checked={form.consent} onChange={(e) => setForm({ ...form, consent: e.target.checked })} required />
                <span>
                  Autorizo o tratamento dos meus dados profissionais (perfil, currículo e preferências) exclusivamente para buscar e analisar vagas, conforme a LGPD.
                  Posso exportar ou excluir meus dados em Configurações.
                </span>
              </label>
            )}
            <button className="btn-primary h-9 w-full" disabled={busy}>
              {busy && <Spinner />} {mode === "login" ? "Entrar" : "Criar conta"}
            </button>
          </form>

          <p className="mt-6 border-t border-line pt-5 text-13 text-ink-2">
            {mode === "login" ? "Ainda não tem conta?" : "Já tem conta?"}{" "}
            <button type="button" className="font-medium text-ink underline-offset-2 hover:underline" onClick={() => { setError(""); setMode(mode === "login" ? "register" : "login"); }}>
              {mode === "login" ? "Criar conta" : "Entrar"}
            </button>
          </p>
        </div>
      </div>

      <p className="px-5 pb-6 text-center text-2xs text-ink-3">Somente vagas reais, sempre com o link original. Candidaturas só com a sua aprovação.</p>
    </div>
  );
}

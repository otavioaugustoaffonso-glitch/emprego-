import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";

// O shell usa usePathname/useRouter (dados de URL disponíveis só em tempo de execução),
// por isso fica dentro de <Suspense> para não bloquear a pré-renderização.
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center text-sm text-slate-500">Carregando…</div>}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}

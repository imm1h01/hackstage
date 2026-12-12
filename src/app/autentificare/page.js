import { Suspense } from "react";
import AuthPage from "@/components/auth-page";
import { AuthProvider } from "@/components/auth-provider";
import PublicHeader from "@/components/public-header";
import { platformDestination } from "@/lib/auth-routes";

export const metadata = { title: "Cont VYBE" };

async function EntryForm({ searchParams }) {
  const { mode, next } = await searchParams;
  const view = mode === "register" || mode === "reset" ? mode : "login";
  return <AuthProvider><AuthPage key={view} entry mode={view} next={platformDestination(next)} /></AuthProvider>;
}

export default function SignInPage({ searchParams }) {
  return <div className="public-account" lang="ro">
    <PublicHeader account />
    <main>
      <Suspense fallback={<div className="auth-shell auth-loading" role="status">Se încarcă autentificarea…</div>}>
        <EntryForm searchParams={searchParams} />
      </Suspense>
    </main>
  </div>;
}

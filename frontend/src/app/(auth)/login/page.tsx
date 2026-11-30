"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { buttonVariants } from "@/components/ui/button";
import { Avatar } from "@/components/ui/misc";
import { errorMessage, get, post } from "@/lib/api";

/** Error codes the backend puts in /login?error=… when Microsoft sign-in fails. */
const ERRORS: Record<string, string> = {
  entra_denied: "Sign-in was cancelled, or your account doesn’t have access to Orbit. Ask your administrator if this keeps happening.",
  entra_wrong_tenant: "That Microsoft account isn’t part of your organization. Sign in with your work account.",
  entra_account_conflict: "Your email is already linked to a different Microsoft account. Ask your administrator.",
  entra_no_email: "Your Microsoft account has no email address. Ask your administrator.",
  entra_not_configured: "Microsoft sign-in isn’t configured on this server yet.",
  account_inactive: "Your Orbit account has been deactivated.",
  rate_limited: "Too many sign-in attempts. Wait a minute and try again.",
};
const FALLBACK = "Microsoft sign-in didn’t complete. Please try again.";

interface Methods {
  entra: boolean;
  dev_login: boolean;
}
interface DevUser {
  email: string;
  full_name: string;
  avatar_color: string;
}

function MicrosoftLogo() {
  return (
    <svg viewBox="0 0 21 21" aria-hidden="true" className="size-4">
      <rect x="1" y="1" width="9" height="9" fill="#f25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
      <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
      <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
    </svg>
  );
}

/** Development only (DEV_LOGIN=true on the API): pick any existing user. */
function DevLogin({ next }: { next: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["dev-users"], queryFn: () => get<DevUser[]>("/auth/dev/users") });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function signInAs(email: string) {
    setBusy(email);
    setError(null);
    try {
      await post("/auth/dev/login", { email });
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.replace(next);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  return (
    <div className="grid gap-2 rounded-lg border border-dashed p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Development sign-in</p>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {users.isLoading && <p className="text-sm text-muted-foreground">Loading users…</p>}
      {users.data?.length === 0 && (
        <p className="text-sm text-muted-foreground">No users yet. Run the seed to create demo data.</p>
      )}
      {users.data?.map((u) => (
        <button
          key={u.email}
          type="button"
          disabled={busy !== null}
          onClick={() => signInAs(u.email)}
          className="flex items-center gap-3 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent disabled:opacity-60"
        >
          <Avatar name={u.full_name} color={u.avatar_color} size={28} />
          <span className="grid">
            <span className="font-medium">{u.full_name}</span>
            <span className="text-xs text-muted-foreground">{u.email}</span>
          </span>
          {busy === u.email && <span className="ml-auto text-xs text-muted-foreground">Signing in…</span>}
        </button>
      ))}
    </div>
  );
}

function SignIn() {
  const params = useSearchParams();
  const methods = useQuery({ queryKey: ["auth-methods"], queryFn: () => get<Methods>("/auth/methods") });
  const code = params.get("error");
  const error = code ? (ERRORS[code] ?? FALLBACK) : null;
  const n = params.get("next");
  const next = n && n.startsWith("/") && !n.startsWith("//") ? n : "/";
  const entra = methods.data?.entra ?? true;

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Welcome to Orbit</h1>
      <p className="mt-1 text-sm text-muted-foreground">Sign in with your work Microsoft account.</p>
      <div className="mt-8 grid gap-4">
        {error && (
          <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {error}
          </p>
        )}
        {entra && (
          // Plain link, not client routing: the API redirects to Microsoft and back, then sets the session cookies.
          <a
            href={`/api/v1/auth/entra/login?${new URLSearchParams({ next })}`}
            className={buttonVariants({ variant: "secondary", size: "lg" })}
          >
            <MicrosoftLogo />
            Sign in with Microsoft
          </a>
        )}
        {methods.data?.dev_login && <DevLogin next={next} />}
      </div>
    </>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <SignIn />
    </Suspense>
  );
}

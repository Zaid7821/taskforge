"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { type UseQueryResult, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Avatar } from "@/components/ui/misc";
import { errorMessage, get, post } from "@/lib/api";

/** Error codes the backend puts in /login?error=… when Microsoft sign-in fails. */
const ERRORS: Record<string, string> = {
  entra_denied: "Sign-in was cancelled, or your account doesn’t have access to aionos. Ask your administrator if this keeps happening.",
  entra_wrong_tenant: "That Microsoft account isn’t part of your organization. Sign in with your work account.",
  entra_account_conflict: "Your email is already linked to a different Microsoft account. Ask your administrator.",
  entra_no_email: "Your Microsoft account has no email address. Ask your administrator.",
  entra_not_configured: "Microsoft sign-in isn’t configured on this server yet.",
  account_inactive: "Your aionos account has been deactivated.",
  rate_limited: "Too many sign-in attempts. Wait a minute and try again.",
};
const FALLBACK = "Microsoft sign-in didn’t complete. Please try again.";

interface Methods {
  entra: boolean;
  dev_login: boolean;
  access_code_required: boolean;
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

/** DEV_LOGIN=true on the API: pick any existing user (after the demo access code, when one is set). */
function DevLogin({ next, codeRequired }: { next: string; codeRequired: boolean }) {
  const router = useRouter();
  const qc = useQueryClient();
  const [draft, setDraft] = useState("");
  const [code, setCode] = useState<string | null>(codeRequired ? null : "");
  const users = useQuery({
    queryKey: ["dev-users", code],
    queryFn: () => post<DevUser[]>("/auth/dev/users", { access_code: code }),
    enabled: code !== null,
    retry: false,
  });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (code === null || (codeRequired && users.isError)) {
    return (
      <form
        className="grid gap-2 rounded-lg border border-dashed p-3"
        onSubmit={(e) => {
          e.preventDefault();
          setCode(draft.trim());
        }}
      >
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Demo access</p>
        {users.isError && <p role="alert" className="text-sm text-destructive">{errorMessage(users.error)}</p>}
        <Field label="Access code" htmlFor="demo-code">
          <Input id="demo-code" type="password" autoComplete="off" value={draft} onChange={(e) => setDraft(e.target.value)} required />
        </Field>
        <Button type="submit" variant="secondary" loading={users.isFetching}>Continue</Button>
      </form>
    );
  }

  async function signInAs(email: string) {
    setBusy(email);
    setError(null);
    try {
      await post("/auth/dev/login", { email, access_code: code ?? "" });
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.replace(next);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  return (
    <div className="grid gap-2 rounded-lg border border-dashed p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Demo sign-in</p>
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

function ServerStatus({ methods }: { methods: UseQueryResult<Methods> }) {
  if (methods.isError) {
    return (
      <div role="alert" className="grid gap-3 rounded-lg border p-4 text-sm">
        <p className="text-destructive">Couldn’t reach the server. It may be down or still starting.</p>
        <Button type="button" variant="secondary" onClick={() => methods.refetch()} loading={methods.isFetching}>
          Try again
        </Button>
      </div>
    );
  }
  const waking = methods.failureCount > 0;
  return (
    <div role="status" className="flex items-start gap-3 rounded-lg border p-4 text-sm text-muted-foreground">
      <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin" />
      <span>
        {waking
          ? "Server is waking up… this can take up to a minute. The page will continue on its own."
          : "Connecting to the server…"}
      </span>
    </div>
  );
}

function SignIn() {
  const params = useSearchParams();
  const methods = useQuery({
    queryKey: ["auth-methods"],
    queryFn: () => get<Methods>("/auth/methods"),
    // A sleeping (free-tier) API takes up to ~1 minute to wake; keep retrying for ~2 minutes.
    retry: 24,
    retryDelay: 5000,
  });
  const code = params.get("error");
  const error = code ? (ERRORS[code] ?? FALLBACK) : null;
  const n = params.get("next");
  const next = n && n.startsWith("/") && !n.startsWith("//") ? n : "/";
  const entra = methods.data?.entra ?? false;

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Welcome to aionos</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {entra || !methods.data ? "Sign in with your work Microsoft account." : "Sign in to explore the demo workspace."}
      </p>
      <div className="mt-8 grid gap-4">
        {error && (
          <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {error}
          </p>
        )}
        {!methods.data && <ServerStatus methods={methods} />}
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
        {methods.data?.dev_login && <DevLogin next={next} codeRequired={methods.data.access_code_required} />}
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

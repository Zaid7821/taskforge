"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { buttonVariants } from "@/components/ui/button";

/** Error codes the backend puts in /login?error=… when Microsoft sign-in fails. */
const ERRORS: Record<string, string> = {
  entra_denied: "Sign-in was cancelled, or your account doesn’t have access to Orbit. Ask your administrator if this keeps happening.",
  entra_wrong_tenant: "That Microsoft account isn’t part of your organization. Sign in with your work account.",
  entra_account_conflict: "Your email is already linked to a different Microsoft account. Ask your administrator.",
  entra_no_email: "Your Microsoft account has no email address. Ask your administrator.",
  account_inactive: "Your Orbit account has been deactivated.",
  rate_limited: "Too many sign-in attempts. Wait a minute and try again.",
};
const FALLBACK = "Microsoft sign-in didn’t complete. Please try again.";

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

function SignIn() {
  const params = useSearchParams();
  const code = params.get("error");
  const error = code ? (ERRORS[code] ?? FALLBACK) : null;
  const n = params.get("next");
  const next = n && n.startsWith("/") && !n.startsWith("//") ? n : "/";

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
        {/* Plain link, not client routing: the API redirects to Microsoft and back, then sets the session cookies. */}
        <a
          href={`/api/v1/auth/entra/login?${new URLSearchParams({ next })}`}
          className={buttonVariants({ variant: "secondary", size: "lg" })}
          autoFocus
        >
          <MicrosoftLogo />
          Sign in with Microsoft
        </a>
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

"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/misc";
import { ApiError, errorMessage, get, post } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { OrgSummary } from "@/lib/types";

export default function InvitePage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const session = useSession();
  const preview = useQuery({
    queryKey: ["invite", token],
    queryFn: () => get<{ organization_name: string; email: string; role: string }>(`/invitations/preview/${token}`),
    enabled: session.isSuccess,
    retry: false,
  });
  const accept = useMutation({
    mutationFn: () => post<OrgSummary>(`/invitations/accept/${token}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.replace("/");
    },
  });

  const next = encodeURIComponent(`/invite/${token}`);
  const unauth = session.error instanceof ApiError && session.error.status === 401;

  return (
    <div className="flex min-h-dvh items-center justify-center bg-sidebar px-4">
      <Card className="w-full max-w-md p-6">
        <Logo />
        {unauth ? (
          <div className="mt-6 grid gap-3">
            <h1 className="text-lg font-semibold">You’ve been invited to Orbit</h1>
            <p className="text-sm text-muted-foreground">Sign in or create an account with the invited email address to accept.</p>
            <div className="flex gap-2">
              <Button asChild><Link href={`/login?next=${next}`}>Sign in</Link></Button>
              <Button asChild variant="secondary"><Link href={`/register?next=${next}`}>Create account</Link></Button>
            </div>
          </div>
        ) : preview.isError ? (
          <p className="mt-6 text-sm text-destructive">{errorMessage(preview.error)}</p>
        ) : preview.data ? (
          <div className="mt-6 grid gap-3">
            <h1 className="text-lg font-semibold">Join {preview.data.organization_name}</h1>
            <p className="text-sm text-muted-foreground">
              Invitation for <span className="font-medium text-foreground">{preview.data.email}</span> as {preview.data.role}.
            </p>
            {accept.isError && <p className="text-sm text-destructive">{errorMessage(accept.error)}</p>}
            <Button onClick={() => accept.mutate()} loading={accept.isPending}>Accept invitation</Button>
          </div>
        ) : (
          <p className="mt-6 text-sm text-muted-foreground">Loading invitation…</p>
        )}
      </Card>
    </div>
  );
}

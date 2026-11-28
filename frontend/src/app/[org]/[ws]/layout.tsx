"use client";

import { useEffect, useMemo } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { AppShell } from "@/components/shell/app-shell";
import { ApiError, get } from "@/lib/api";
import { useSession, WorkspaceContext } from "@/lib/session";
import type { Workspace } from "@/lib/types";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  const { org: orgSlug, ws: wsSlug } = useParams<{ org: string; ws: string }>();
  const router = useRouter();
  const session = useSession();
  const org = session.data?.organizations.find((o) => o.slug === orgSlug);
  const ws = useQuery({
    queryKey: ["workspace", org?.id, wsSlug],
    queryFn: () => get<Workspace>(`/orgs/${org!.id}/workspaces/by-slug/${wsSlug}`),
    enabled: !!org,
  });

  useEffect(() => {
    if (session.error instanceof ApiError && session.error.status === 401) {
      router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    } else if (session.data && !org) {
      router.replace("/");
    }
  }, [session.error, session.data, org, router]);

  useEffect(() => {
    if (ws.data) {
      try {
        localStorage.setItem("orbit:last-workspace", `/${orgSlug}/${wsSlug}/home`);
      } catch {
        /* storage unavailable */
      }
    }
  }, [ws.data, orgSlug, wsSlug]);

  const value = useMemo(
    () => (org && ws.data ? { org, ws: ws.data, base: `/${orgSlug}/${wsSlug}` } : null),
    [org, ws.data, orgSlug, wsSlug],
  );

  if (ws.isError) {
    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-2">
        <p className="font-medium">Workspace not found</p>
        <button className="text-sm text-primary hover:underline" onClick={() => router.replace("/")}>Go to my workspaces</button>
      </div>
    );
  }
  if (!value) {
    return (
      <div className="flex h-dvh items-center justify-center text-muted-foreground">
        <Loader2 className="size-5 animate-spin" />
      </div>
    );
  }
  return (
    <WorkspaceContext.Provider value={value}>
      <AppShell>{children}</AppShell>
    </WorkspaceContext.Provider>
  );
}

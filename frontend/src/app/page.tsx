"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { get } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Workspace } from "@/lib/types";

/** Entry point: route to the last used workspace, onboarding, or sign-in. */
export default function IndexPage() {
  const router = useRouter();
  const session = useSession();

  useEffect(() => {
    if (session.isError) {
      router.replace("/login");
      return;
    }
    if (!session.data) return;
    const orgs = session.data.organizations;
    if (orgs.length === 0) {
      router.replace("/onboarding");
      return;
    }
    let last: string | null = null;
    try {
      last = localStorage.getItem("orbit:last-workspace");
    } catch {
      /* storage unavailable */
    }
    if (last && orgs.some((o) => last!.startsWith(`/${o.slug}/`))) {
      router.replace(last);
      return;
    }
    get<Workspace[]>(`/orgs/${orgs[0].id}/workspaces`).then((wss) => {
      router.replace(wss.length ? `/${orgs[0].slug}/${wss[0].slug}/home` : "/onboarding");
    });
  }, [session.data, session.isError, router]);

  return (
    <div className="flex h-dvh items-center justify-center text-muted-foreground">
      <Loader2 className="size-5 animate-spin" />
    </div>
  );
}

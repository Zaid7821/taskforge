"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FolderKanban, Plus, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, EmptyState, Progress, Skeleton } from "@/components/ui/misc";
import { HealthBadge } from "@/components/projects/health";
import { IssueTable, configLookup } from "@/components/issues/issue-table";
import { CreatedResolvedChart, WorkloadChart } from "@/components/reports/charts";
import { get } from "@/lib/api";
import { useIssueSearch, useWorkspaceMeta } from "@/lib/hooks";
import { useSession, useWorkspace } from "@/lib/session";
import type { WorkspaceOverview } from "@/lib/types";
import { useUI } from "@/stores/ui";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export default function HomePage() {
  const { ws, base } = useWorkspace();
  const session = useSession();
  const { openQuickCreate, setAiOpen } = useUI();
  const meta = useWorkspaceMeta(ws.id);
  const overview = useQuery({ queryKey: ["analytics", "ws", ws.id], queryFn: () => get<WorkspaceOverview>(`/workspaces/${ws.id}/analytics/overview`) });
  const mine = useIssueSearch({ workspaceId: ws.id }, {
    filter: { op: "and", conditions: [{ field: "assignee", op: "eq", value: "me" }, { field: "status_category", op: "in", value: ["todo", "in_progress"] }] },
    sort: [{ field: "priority", direction: "desc" }, { field: "due_date" }], limit: 8,
  });
  const o = overview.data;
  const firstName = session.data?.user.full_name.split(" ")[0];

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{greeting()}{firstName ? `, ${firstName}` : ""}</h1>
          <p className="text-sm text-muted-foreground">
            {o ? <>You have <span className="font-medium text-foreground">{o.my_open}</span> open issues{o.my_overdue ? <>, <span className="font-medium text-destructive">{o.my_overdue} overdue</span></> : null}.</> : "Loading your day…"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setAiOpen(true)}><Sparkles className="text-primary" /> Ask AI</Button>
          <Button onClick={() => openQuickCreate()}><Plus /> New issue</Button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ["Active projects", o?.projects.filter((p) => p.status === "active").length],
          ["Open issues", o ? o.totals.issues - o.totals.done : undefined],
          ["In progress", o?.totals.in_progress],
          ["Completed", o?.totals.done],
        ].map(([label, value]) => (
          <Card key={label as string} className="p-4">
            <div className="text-xs text-muted-foreground">{label}</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums">{value ?? <Skeleton className="h-7 w-10" />}</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">My open issues</h2>
            <Link href={`${base}/my-work`} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">View all <ArrowRight className="size-3" /></Link>
          </div>
          {meta.data && (
            <IssueTable page={mine.data} loading={mine.isLoading} lookup={configLookup(meta.data)} sort={{ field: "priority", direction: "desc" }}
              onSort={() => undefined} offset={0} onOffset={() => undefined} emptyTitle="Nothing assigned to you" />
          )}
        </div>
        <Card>
          <CardHeader title="Projects" action={<Link href={`${base}/projects`} className="text-xs text-muted-foreground hover:text-foreground">All</Link>} />
          <CardBody className="space-y-3">
            {o?.projects.length === 0 && (
              <EmptyState icon={<FolderKanban />} title="No projects yet" action={<Button size="sm" asChild><Link href={`${base}/projects?new=1`}>Create project</Link></Button>} />
            )}
            {o?.projects.filter((p) => p.status === "active").map((p) => (
              <Link key={p.id} href={`${base}/projects/${p.key}/overview`} className="block rounded-lg p-2 hover:bg-accent/50">
                <div className="flex items-center gap-2">
                  <span className="size-2.5 rounded-sm" style={{ background: p.color }} />
                  <span className="truncate text-sm font-medium">{p.name}</span>
                  <span className="ml-auto"><HealthBadge health={p.health} /></span>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <Progress value={p.percent} />
                  <span className="w-10 text-right text-xs tabular-nums text-muted-foreground">{Math.round(p.percent)}%</span>
                </div>
              </Link>
            ))}
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Created vs resolved" description="All projects, last 30 days" />
          <CardBody>{o && <CreatedResolvedChart data={o.trend} />}</CardBody>
        </Card>
        <Card>
          <CardHeader title="Team workload" description="Open story points per person" />
          <CardBody>{o && <WorkloadChart rows={o.workload.slice(0, 8)} />}</CardBody>
        </Card>
      </div>
    </div>
  );
}

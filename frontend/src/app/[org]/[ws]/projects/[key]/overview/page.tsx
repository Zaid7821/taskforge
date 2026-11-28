"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { Avatar, Card, CardBody, CardHeader, Progress } from "@/components/ui/misc";
import { Markdown } from "@/components/issues/markdown";
import { HEALTH_OPTIONS, HealthBadge } from "@/components/projects/health";
import { BreakdownBars, WorkloadChart } from "@/components/reports/charts";
import { HealthSignals } from "@/components/reports/health-signals";
import { errorMessage, get, post } from "@/lib/api";
import { useProjectCtx } from "@/lib/project-context";
import type { Health, ProjectOverview, ProjectUpdatePost } from "@/lib/types";
import { cn, fmtDate, fromNow } from "@/lib/utils";

function Stat({ label, value, tone }: { label: string; value: React.ReactNode; tone?: string }) {
  return (
    <Card className="p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={cn("mt-1 text-2xl font-semibold tabular-nums tracking-tight", tone)}>{value}</div>
    </Card>
  );
}

export default function ProjectOverviewPage() {
  const { project, canEdit } = useProjectCtx();
  const qc = useQueryClient();
  const overview = useQuery({ queryKey: ["analytics", "overview", project.id], queryFn: () => get<ProjectOverview>(`/projects/${project.id}/analytics/overview`) });
  const updates = useQuery({ queryKey: ["updates", project.id], queryFn: () => get<ProjectUpdatePost[]>(`/projects/${project.id}/updates`) });
  const [health, setHealth] = useState<Health>(project.health);
  const [body, setBody] = useState("");
  const postUpdate = useMutation({
    mutationFn: () => post(`/projects/${project.id}/updates`, { health, body }),
    onSuccess: () => {
      setBody("");
      toast.success("Update posted");
      qc.invalidateQueries({ queryKey: ["updates", project.id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["project-key"] });
      qc.invalidateQueries({ queryKey: ["config", project.id] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const o = overview.data;
  if (!o) return <div className="flex h-full items-center justify-center"><Loader2 className="size-5 animate-spin text-muted-foreground" /></div>;
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 md:p-6">
      {project.description && <Card className="p-4"><Markdown>{project.description}</Markdown></Card>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Complete" value={`${Math.round(o.progress.percent)}%`} />
        <Stat label="Open issues" value={o.progress.total - o.progress.done} />
        <Stat label="Overdue" value={o.overdue} tone={o.overdue ? "text-destructive" : undefined} />
        <Stat label="Unassigned (open)" value={o.unassigned_open} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Progress" description={`${o.progress.done} of ${o.progress.total} issues · ${o.progress.done_points} of ${o.progress.total_points} points`} />
          <CardBody>
            <Progress value={o.progress.percent} className="h-2.5" />
            <div className="mt-2 flex justify-between text-xs text-muted-foreground">
              <span>{project.start_date ? `Started ${fmtDate(project.start_date, "MMM d, yyyy")}` : "No start date"}</span>
              <span>{project.target_date ? `Target ${fmtDate(project.target_date, "MMM d, yyyy")}` : "No target date"}</span>
            </div>
            <h4 className="mb-3 mt-6 text-xs font-semibold uppercase tracking-wide text-muted-foreground">By status</h4>
            <BreakdownBars rows={o.distribution.status} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader
            title="Health"
            description={`Computed score ${o.health.score}/100`}
            action={<HealthBadge health={o.health.current} />}
          />
          <CardBody>
            {o.health.suggested !== o.health.current && (
              <p className="mb-3 rounded-md bg-muted px-2.5 py-1.5 text-xs">
                Signals suggest <span className="font-medium">{HEALTH_OPTIONS.find((h) => h.value === o.health.suggested)?.label}</span>.
              </p>
            )}
            <HealthSignals signals={o.health.signals} />
          </CardBody>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Team workload" description="Open story points per assignee" />
          <CardBody><WorkloadChart rows={o.workload} /></CardBody>
        </Card>
        <Card>
          <CardHeader title="Issue types & priorities" />
          <CardBody className="grid gap-6 sm:grid-cols-2">
            <BreakdownBars rows={o.distribution.type} />
            <BreakdownBars rows={o.distribution.priority} />
          </CardBody>
        </Card>
      </div>
      <Card>
        <CardHeader title="Project updates" description="Status updates from the team, newest first." />
        <CardBody className="space-y-4">
          {canEdit && (
            <form onSubmit={(e) => { e.preventDefault(); postUpdate.mutate(); }} className="grid gap-2 rounded-lg border p-3">
              <div className="flex flex-wrap gap-1.5">
                {HEALTH_OPTIONS.map((h) => (
                  <button type="button" key={h.value} onClick={() => setHealth(h.value)} aria-pressed={health === h.value}
                    className={cn("rounded-full border px-2.5 py-0.5 text-xs", health === h.value ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground")}>
                    {h.label}
                  </button>
                ))}
              </div>
              <Textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="What changed since the last update? Risks, wins, next steps…" />
              <div className="flex justify-end"><Button size="sm" disabled={!body.trim()} loading={postUpdate.isPending}>Post update</Button></div>
            </form>
          )}
          {updates.data?.length === 0 && <p className="text-sm text-muted-foreground">No updates yet.</p>}
          {updates.data?.map((u) => (
            <article key={u.id} className="flex gap-3">
              <Avatar name={u.author?.full_name} color={u.author?.avatar_color} size={28} />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-medium">{u.author?.full_name}</span>
                  <HealthBadge health={u.health} />
                  <span className="text-muted-foreground">{fromNow(u.created_at)}</span>
                </div>
                <Markdown className="mt-1">{u.body}</Markdown>
              </div>
            </article>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

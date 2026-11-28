"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarRange, Loader2 } from "lucide-react";
import { Badge, Card, CardBody, CardHeader, EmptyState, Progress } from "@/components/ui/misc";
import { Points, StatusIcon, TypeIcon } from "@/components/issues/meta";
import { BurndownChart } from "@/components/reports/charts";
import { get } from "@/lib/api";
import { useSprints } from "@/lib/hooks";
import { useProjectCtx } from "@/lib/project-context";
import { useWorkspace } from "@/lib/session";
import type { IssueSummary, SprintReport } from "@/lib/types";
import { cn, fmtDate } from "@/lib/utils";

function IssueList({ title, issues, tone }: { title: string; issues: IssueSummary[]; tone?: string }) {
  const { config } = useProjectCtx();
  const { base } = useWorkspace();
  return (
    <Card>
      <CardHeader title={<span className={tone}>{title} <span className="font-normal text-muted-foreground">({issues.length})</span></span>} />
      <CardBody className="pt-2">
        {issues.length === 0 ? <p className="text-xs text-muted-foreground">None</p> : (
          <ul className="divide-y">
            {issues.map((i) => (
              <li key={i.id}>
                <Link href={`${base}/issues/${i.key}`} className="flex items-center gap-2 py-1.5 text-sm hover:underline">
                  <TypeIcon type={config.types.find((t) => t.id === i.type_id)} className="size-3.5" />
                  <span className="w-20 shrink-0 font-mono text-xs text-muted-foreground">{i.key}</span>
                  <span className="min-w-0 flex-1 truncate">{i.summary}</span>
                  <StatusIcon status={config.statuses.find((s) => s.id === i.status_id)} />
                  <Points value={i.story_points} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

export default function SprintsPage() {
  const { project } = useProjectCtx();
  const sprints = useSprints(project.id);
  const [picked, setSelected] = useState<string | null>(null);
  const fallback = sprints.data?.length
    ? (sprints.data.find((s) => s.state === "active") ?? [...sprints.data].reverse().find((s) => s.state === "completed") ?? sprints.data[0]).id
    : null;
  const selected = picked ?? fallback;
  const report = useQuery({
    queryKey: ["sprint-report", selected],
    queryFn: () => get<SprintReport>(`/sprints/${selected}/report`),
    enabled: !!selected,
  });

  if (sprints.isLoading) return <div className="flex h-full items-center justify-center"><Loader2 className="size-5 animate-spin text-muted-foreground" /></div>;
  if (!sprints.data?.length) {
    return <EmptyState className="m-6" icon={<CalendarRange />} title="No sprints yet" description="Create a sprint from the backlog to start planning." />;
  }
  const r = report.data;
  return (
    <div className="grid gap-6 p-4 md:p-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <nav aria-label="Sprints" className="space-y-1.5">
        {[...sprints.data].reverse().map((s) => {
          const pct = s.points ? (100 * s.done_points) / s.points : 0;
          return (
            <button key={s.id} onClick={() => setSelected(s.id)}
              className={cn("w-full rounded-lg border bg-card p-3 text-left hover:border-ring/40", selected === s.id && "border-primary ring-1 ring-primary")}>
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium">{s.name}</span>
                <Badge variant={s.state === "active" ? "success" : s.state === "completed" ? "default" : "outline"} className="ml-auto capitalize">{s.state}</Badge>
              </div>
              <p className="mt-0.5 text-xs text-muted-foreground">{s.start_date ? `${fmtDate(s.start_date)} – ${fmtDate(s.end_date)}` : "Not scheduled"}</p>
              {s.state === "completed" ? (
                <p className="mt-1.5 text-xs text-muted-foreground">{Number(s.completed_points ?? 0)} of {Number(s.committed_points ?? 0)} committed pts done</p>
              ) : (
                <Progress value={pct} className="mt-2" />
              )}
            </button>
          );
        })}
      </nav>
      <div className="min-w-0 space-y-4">
        {!r ? <Loader2 className="size-5 animate-spin text-muted-foreground" /> : (
          <>
            <div>
              <h2 className="text-lg font-semibold">{r.sprint.name}</h2>
              {r.sprint.goal && <p className="text-sm text-muted-foreground">Goal: {r.sprint.goal}</p>}
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {[
                ["Committed", r.sprint.committed_points !== null ? `${Number(r.sprint.committed_points)} pts` : "—"],
                ["Completed", `${r.sprint.state === "completed" ? Number(r.sprint.completed_points ?? 0) : r.sprint.done_points} pts`],
                ["Issues done", `${r.completed.length} / ${r.completed.length + r.not_completed.length}`],
                ["Added after start", String(r.added_after_start.length)],
              ].map(([label, value]) => (
                <Card key={label} className="p-3">
                  <div className="text-xs text-muted-foreground">{label}</div>
                  <div className="mt-1 text-xl font-semibold tabular-nums">{value}</div>
                </Card>
              ))}
            </div>
            {r.sprint.state !== "planned" && (
              <Card>
                <CardHeader title="Burndown" description="Remaining story points per day, replayed from the activity log." />
                <CardBody><BurndownChart sprintId={r.sprint.id} /></CardBody>
              </Card>
            )}
            <div className="grid gap-4 xl:grid-cols-2">
              <IssueList title="Completed" issues={r.completed} tone="text-success" />
              <IssueList title={r.sprint.state === "completed" ? "Not completed (carried over)" : "Not completed"} issues={r.not_completed} />
              {r.added_after_start.length > 0 && <IssueList title="Added after sprint start" issues={r.added_after_start} />}
              {r.removed.length > 0 && <IssueList title="Removed from sprint" issues={r.removed} />}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

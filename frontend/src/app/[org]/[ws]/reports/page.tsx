"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Card, CardBody, CardHeader, Progress } from "@/components/ui/misc";
import { HealthBadge } from "@/components/projects/health";
import { CreatedResolvedChart, OpenIssuesChart, WorkloadChart } from "@/components/reports/charts";
import { get } from "@/lib/api";
import { useWorkspace } from "@/lib/session";
import type { WorkspaceOverview } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

export default function WorkspaceReportsPage() {
  const { ws, base } = useWorkspace();
  const o = useQuery({ queryKey: ["analytics", "ws", ws.id], queryFn: () => get<WorkspaceOverview>(`/workspaces/${ws.id}/analytics/overview`) }).data;
  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 md:p-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Reports</h1>
        <p className="text-sm text-muted-foreground">Portfolio view across {ws.name}. Open a project for sprint burndown and velocity.</p>
      </div>
      <Card>
        <CardHeader title="Project portfolio" />
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr><th className="px-4 py-2 font-medium">Project</th><th className="px-4 py-2 font-medium">Health</th><th className="px-4 py-2 font-medium">Progress</th><th className="px-4 py-2 text-right font-medium">Done / total</th><th className="px-4 py-2 font-medium">Target</th></tr>
            </thead>
            <tbody>
              {o?.projects.map((p) => (
                <tr key={p.id} className="border-b last:border-0">
                  <td className="px-4 py-2.5"><Link href={`${base}/projects/${p.key}/reports`} className="flex items-center gap-2 hover:underline"><span className="size-2.5 rounded-sm" style={{ background: p.color }} />{p.name}</Link></td>
                  <td className="px-4 py-2.5"><HealthBadge health={p.health} /></td>
                  <td className="px-4 py-2.5"><div className="flex items-center gap-2"><Progress value={p.percent} className="w-32" /><span className="text-xs tabular-nums">{Math.round(p.percent)}%</span></div></td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{p.done} / {p.total}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{p.target_date ? fmtDate(p.target_date, "MMM d, yyyy") : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardBody>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Created vs resolved" description="Last 30 days" /><CardBody>{o && <CreatedResolvedChart data={o.trend} />}</CardBody></Card>
        <Card><CardHeader title="Open issues" description="End of day, last 30 days" /><CardBody>{o && <OpenIssuesChart data={o.trend} height={220} />}</CardBody></Card>
      </div>
      <Card><CardHeader title="Workload" description="Open story points per person across all projects" /><CardBody>{o && <WorkloadChart rows={o.workload} />}</CardBody></Card>
    </div>
  );
}

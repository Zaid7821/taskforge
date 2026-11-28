"use client";

import { useQuery } from "@tanstack/react-query";
import { Card, CardBody, CardHeader } from "@/components/ui/misc";
import { BurndownChart, CreatedResolvedChart, OpenIssuesChart, VelocityChart, type TrendPoint } from "@/components/reports/charts";
import { get } from "@/lib/api";
import { useSprints } from "@/lib/hooks";
import { useProjectCtx } from "@/lib/project-context";

export default function ProjectReportsPage() {
  const { project } = useProjectCtx();
  const sprints = useSprints(project.id);
  const active = sprints.data?.find((s) => s.state === "active");
  const trend = useQuery({ queryKey: ["analytics", "trend", project.id], queryFn: () => get<TrendPoint[]>(`/projects/${project.id}/analytics/trend`, { days: 30 }) });
  return (
    <div className="mx-auto grid max-w-6xl gap-4 p-4 md:p-6 lg:grid-cols-2">
      {project.template === "scrum" && (
        <>
          <Card>
            <CardHeader title={active ? `Burndown · ${active.name}` : "Burndown"} description="Remaining points vs ideal; scope shows additions after start." />
            <CardBody>{active ? <BurndownChart sprintId={active.id} /> : <p className="py-8 text-center text-sm text-muted-foreground">No active sprint.</p>}</CardBody>
          </Card>
          <Card>
            <CardHeader title="Velocity" description="Committed vs completed story points, last 8 sprints." />
            <CardBody><VelocityChart projectId={project.id} /></CardBody>
          </Card>
        </>
      )}
      <Card>
        <CardHeader title="Created vs resolved" description="Issues per day, last 30 days." />
        <CardBody>{trend.data && <CreatedResolvedChart data={trend.data} />}</CardBody>
      </Card>
      <Card>
        <CardHeader title="Open issues" description="Unresolved issues at the end of each day." />
        <CardBody>{trend.data && <OpenIssuesChart data={trend.data} height={220} />}</CardBody>
      </Card>
    </div>
  );
}

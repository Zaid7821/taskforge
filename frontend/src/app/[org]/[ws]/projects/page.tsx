"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { FolderKanban, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Avatar, Badge, EmptyState, Progress, Skeleton } from "@/components/ui/misc";
import { CreateProjectDialog } from "@/components/projects/create-project-dialog";
import { HealthBadge } from "@/components/projects/health";
import { useProjects } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import { fmtDate } from "@/lib/utils";

function ProjectsPageInner() {
  const { ws, base } = useWorkspace();
  const params = useSearchParams();
  const router = useRouter();
  const [showArchived, setShowArchived] = useState(false);
  const projects = useProjects(ws.id, showArchived);
  const wantsNew = params.get("new") === "1";
  const [open, setOpen] = useState(wantsNew);
  // Adjust state when the ?new=1 flag appears (e.g. sidebar link while already here).
  const [prevWantsNew, setPrevWantsNew] = useState(wantsNew);
  if (wantsNew !== prevWantsNew) {
    setPrevWantsNew(wantsNew);
    if (wantsNew) setOpen(true);
  }
  useEffect(() => {
    if (wantsNew) router.replace(`${base}/projects`);
  }, [wantsNew, router, base]);

  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Projects</h1>
          <p className="text-sm text-muted-foreground">Every project in {ws.name} you have access to.</p>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} /> Show archived
          </label>
          {ws.role !== "viewer" && (
            <Button onClick={() => setOpen(true)}>
              <Plus /> New project
            </Button>
          )}
        </div>
      </div>
      <div className="mt-6 overflow-hidden rounded-xl border bg-card">
        <div className="hidden grid-cols-[minmax(0,2.5fr)_1fr_1.4fr_1fr_1fr] gap-4 border-b bg-muted/40 px-4 py-2 text-xs font-medium text-muted-foreground md:grid">
          <span>Project</span><span>Health</span><span>Progress</span><span>Lead</span><span>Target</span>
        </div>
        {projects.isLoading &&
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="m-4 h-10" />)}
        {projects.data?.length === 0 && (
          <EmptyState className="m-6" icon={<FolderKanban />} title="No projects yet"
            description="Create a Scrum or Kanban project to start tracking work."
            action={<Button onClick={() => setOpen(true)}><Plus /> New project</Button>} />
        )}
        {projects.data?.map((p) => (
          <Link key={p.id} href={`${base}/projects/${p.key}/board`}
            className="grid grid-cols-1 gap-2 border-b px-4 py-3 last:border-0 hover:bg-accent/50 md:grid-cols-[minmax(0,2.5fr)_1fr_1.4fr_1fr_1fr] md:items-center md:gap-4">
            <div className="flex min-w-0 items-center gap-3">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-lg text-xs font-bold text-white" style={{ background: p.color }}>
                {p.key.slice(0, 2)}
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="truncate font-medium">{p.name}</span>
                  <Badge variant="outline" className="font-mono">{p.key}</Badge>
                  {p.status === "archived" && <Badge>Archived</Badge>}
                  {p.visibility === "private" && <Badge variant="outline">Private</Badge>}
                </div>
                <p className="truncate text-xs text-muted-foreground">{p.template === "scrum" ? "Scrum" : "Kanban"} · {p.progress.total} issues</p>
              </div>
            </div>
            <div><HealthBadge health={p.health} /></div>
            <div className="flex items-center gap-2">
              <Progress value={p.progress.percent} className="max-w-32" />
              <span className="text-xs tabular-nums text-muted-foreground">{Math.round(p.progress.percent)}%</span>
            </div>
            <div className="flex items-center gap-2 text-sm">
              {p.lead && <Avatar name={p.lead.full_name} color={p.lead.avatar_color} size={20} />}
              <span className="truncate text-muted-foreground">{p.lead?.full_name ?? "—"}</span>
            </div>
            <div className="text-sm text-muted-foreground">{p.target_date ? fmtDate(p.target_date, "MMM d, yyyy") : "—"}</div>
          </Link>
        ))}
      </div>
      <CreateProjectDialog open={open} onOpenChange={setOpen} />
    </div>
  );
}

export default function ProjectsPage() {
  return (
    <Suspense>
      <ProjectsPageInner />
    </Suspense>
  );
}

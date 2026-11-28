"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useParams, usePathname } from "next/navigation";
import { Loader2 } from "lucide-react";
import { Badge, Progress } from "@/components/ui/misc";
import { HealthBadge } from "@/components/projects/health";
import { useConfig, useProjectByKey } from "@/lib/hooks";
import { ProjectContext } from "@/lib/project-context";
import { useProjectChannel } from "@/lib/realtime";
import { useWorkspace } from "@/lib/session";
import { cn } from "@/lib/utils";

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  const { key } = useParams<{ key: string }>();
  const { ws, base } = useWorkspace();
  const pathname = usePathname();
  const project = useProjectByKey(ws.id, key);
  const config = useConfig(project.data?.id);
  useProjectChannel(project.data?.id);

  const projectBase = `${base}/projects/${key}`;
  const value = useMemo(() => {
    if (!project.data || !config.data) return null;
    const role = config.data.role;
    const archived = project.data.status === "archived";
    return {
      project: config.data.project,
      config: config.data,
      base: projectBase,
      canEdit: role !== "viewer" && !archived,
      isAdmin: role === "admin",
    };
  }, [project.data, config.data, projectBase]);

  if (project.isError) {
    return <div className="p-10 text-center text-sm text-muted-foreground">Project not found or you don’t have access.</div>;
  }
  if (!value) {
    return <div className="flex h-full items-center justify-center text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>;
  }
  const p = value.project;
  const tabs = [
    ["overview", "Overview"],
    ["board", "Board"],
    ...(p.template === "scrum" ? [["backlog", "Backlog"], ["sprints", "Sprints"]] : []),
    ["issues", "Issues"],
    ["reports", "Reports"],
    ["settings", "Settings"],
  ];

  return (
    <ProjectContext.Provider value={value}>
      <div className="flex h-full flex-col">
        <div className="border-b px-4 pt-3 md:px-6">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex size-7 items-center justify-center rounded-md text-[11px] font-bold text-white" style={{ background: p.color }}>
              {p.key.slice(0, 2)}
            </span>
            <h1 className="text-lg font-semibold tracking-tight">{p.name}</h1>
            <HealthBadge health={p.health} />
            {p.status === "archived" && <Badge>Archived · read-only</Badge>}
            {value.config.role === "viewer" && <Badge variant="outline">View only</Badge>}
            <div className="ml-auto hidden items-center gap-2 text-xs text-muted-foreground sm:flex">
              <Progress value={p.progress.percent} className="w-28" />
              {Math.round(p.progress.percent)}% complete
            </div>
          </div>
          <nav className="-mb-px mt-3 flex gap-1 overflow-x-auto" aria-label="Project sections">
            {tabs.map(([slug, label]) => {
              const href = `${projectBase}/${slug}`;
              const active = pathname === href || pathname.startsWith(href + "/");
              return (
                <Link key={slug} href={href} aria-current={active ? "page" : undefined}
                  className={cn("border-b-2 px-3 pb-2 text-[13px] text-muted-foreground transition-colors hover:text-foreground",
                    active ? "border-primary font-medium text-foreground" : "border-transparent")}>
                  {label}
                </Link>
              );
            })}
          </nav>
        </div>
        <div className="min-h-0 flex-1">{children}</div>
      </div>
    </ProjectContext.Provider>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCorners,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ChevronDown, ChevronRight, GripVertical, Loader2, MoreHorizontal, Pencil, Play, Plus, Trash2, Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Avatar, Badge } from "@/components/ui/misc";
import { LabelChip, PriorityIcon, StatusIcon, TypeIcon } from "@/components/issues/meta";
import { CompleteSprintDialog, EditSprintDialog, StartSprintDialog } from "@/components/backlog/sprint-dialogs";
import { del, errorMessage, patch, post } from "@/lib/api";
import { useBacklog, useInvalidateProject } from "@/lib/hooks";
import { useProjectCtx } from "@/lib/project-context";
import { useWorkspace } from "@/lib/session";
import type { IssueSummary, ProjectConfig, Sprint } from "@/lib/types";
import { cn, fmtDate } from "@/lib/utils";
import { useUI } from "@/stores/ui";

type Containers = Record<string, IssueSummary[]>; // "backlog" | sprint id

function PointsCell({ issue, disabled }: { issue: IssueSummary; disabled: boolean }) {
  const invalidate = useInvalidateProject();
  return (
    <input
      type="number" min={0} max={999} step={0.5} disabled={disabled}
      key={`${issue.id}-${issue.story_points}`}
      defaultValue={issue.story_points === null ? "" : Number(issue.story_points)}
      onClick={(e) => e.stopPropagation()}
      onBlur={async (e) => {
        const v = e.target.value === "" ? null : Number(e.target.value);
        if (v === (issue.story_points === null ? null : Number(issue.story_points))) return;
        try {
          await patch(`/issues/${issue.id}`, { story_points: v });
          invalidate(issue.project_id);
        } catch (err) {
          toast.error(errorMessage(err));
        }
      }}
      className="h-6 w-12 rounded-full bg-muted px-2 text-center text-xs tabular-nums outline-none focus:ring-1 focus:ring-ring disabled:opacity-60"
      aria-label={`Story points for ${issue.key}`}
      placeholder="–"
    />
  );
}

function Row({ issue, config, epics, href, disabled }: {
  issue: IssueSummary; config: ProjectConfig; epics: Map<string, IssueSummary>; href: string; disabled: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: issue.id, disabled });
  const type = config.types.find((t) => t.id === issue.type_id);
  const status = config.statuses.find((s) => s.id === issue.status_id);
  const epic = issue.parent_id ? epics.get(issue.parent_id) : undefined;
  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("group flex h-10 items-center gap-2.5 border-b bg-card px-2 text-sm last:border-b-0 hover:bg-accent/40", isDragging && "opacity-40")}
    >
      <button {...attributes} {...listeners} className={cn("cursor-grab touch-none text-muted-foreground opacity-0 group-hover:opacity-100", disabled && "invisible")} aria-label={`Drag ${issue.key}`}>
        <GripVertical className="size-3.5" />
      </button>
      <TypeIcon type={type} />
      <Link href={href} className="w-20 shrink-0 font-mono text-xs text-muted-foreground hover:text-foreground">{issue.key}</Link>
      <Link href={href} className="min-w-0 flex-1 truncate hover:underline">{issue.summary}</Link>
      {epic && (
        <span className="hidden max-w-36 truncate rounded-md bg-violet-500/12 px-1.5 py-0.5 text-[11px] font-medium text-violet-600 md:inline dark:text-violet-300" title={epic.summary}>
          {epic.summary}
        </span>
      )}
      <span className="hidden gap-1 lg:flex">{issue.labels.slice(0, 2).map((l) => <LabelChip key={l.id} name={l.name} color={l.color} />)}</span>
      <span className="hidden items-center gap-1 text-xs text-muted-foreground sm:flex"><StatusIcon status={status} /> {status?.name}</span>
      <PriorityIcon priority={config.priorities.find((p) => p.id === issue.priority_id)} />
      <PointsCell issue={issue} disabled={disabled} />
      <Avatar name={issue.assignee?.full_name} color={issue.assignee?.avatar_color} size={22} />
    </div>
  );
}

function Container({ id, title, header, issues, children, collapsed, onToggle }: {
  id: string; title: React.ReactNode; header?: React.ReactNode; issues: IssueSummary[]; children: React.ReactNode;
  collapsed?: boolean; onToggle?: () => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: `container:${id}` });
  return (
    <section className={cn("rounded-xl border bg-muted/30", isOver && "ring-2 ring-primary/30")} aria-label={typeof title === "string" ? title : undefined}>
      <header className="flex flex-wrap items-center gap-2 px-3 py-2">
        <button onClick={onToggle} className="text-muted-foreground" aria-label={collapsed ? "Expand" : "Collapse"}>
          {collapsed ? <ChevronRight className="size-4" /> : <ChevronDown className="size-4" />}
        </button>
        {title}
        <span className="text-xs text-muted-foreground">{issues.length} issues</span>
        <div className="ml-auto flex items-center gap-2">{header}</div>
      </header>
      {!collapsed && (
        <div ref={setNodeRef} className="mx-2 mb-2 min-h-10 overflow-hidden rounded-lg border bg-card">
          {children}
          {issues.length === 0 && (
            <p className="px-3 py-3 text-center text-xs text-muted-foreground">Drag issues here to plan them.</p>
          )}
        </div>
      )}
    </section>
  );
}

function SprintHeader({ sprint, planned, isAdmin, canEdit, hasActive }: {
  sprint: Sprint; planned: Sprint[]; isAdmin: boolean; canEdit: boolean; hasActive: boolean;
}) {
  const [start, setStart] = useState(false);
  const [complete, setComplete] = useState(false);
  const [edit, setEdit] = useState(false);
  const invalidate = useInvalidateProject();
  const remove = useMutation({
    mutationFn: () => del(`/sprints/${sprint.id}`),
    onSuccess: () => invalidate(sprint.project_id),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <>
      <span className="text-xs tabular-nums text-muted-foreground">{sprint.done_points}/{sprint.points} pts</span>
      {sprint.state === "active" ? (
        <Button size="sm" variant="secondary" disabled={!isAdmin} onClick={() => setComplete(true)}>Complete sprint</Button>
      ) : (
        <Button size="sm" variant="secondary" disabled={!isAdmin || hasActive} onClick={() => setStart(true)}
          title={hasActive ? "Complete the active sprint first" : !isAdmin ? "Only project admins can start sprints" : undefined}>
          <Play /> Start sprint
        </Button>
      )}
      {canEdit && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild><Button size="icon-sm" variant="ghost" aria-label="Sprint actions"><MoreHorizontal /></Button></DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => setEdit(true)}><Pencil /> Edit sprint</DropdownMenuItem>
            {sprint.state === "planned" && isAdmin && (
              <DropdownMenuItem className="text-destructive" onSelect={() => remove.mutate()}><Trash2 /> Delete sprint</DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
      {start && <StartSprintDialog sprint={sprint} open={start} onOpenChange={setStart} />}
      {complete && <CompleteSprintDialog sprint={sprint} planned={planned} open={complete} onOpenChange={setComplete} />}
      {edit && <EditSprintDialog sprint={sprint} open={edit} onOpenChange={setEdit} />}
    </>
  );
}

export default function BacklogPage() {
  const { project, config, canEdit, isAdmin } = useProjectCtx();
  const { base } = useWorkspace();
  const qc = useQueryClient();
  const backlog = useBacklog(project.id);
  const invalidate = useInvalidateProject();
  const openQuickCreate = useUI((s) => s.openQuickCreate);
  const [containers, setContainers] = useState<Containers>({});
  const [dragging, setDragging] = useState<IssueSummary | null>(null);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [showEpics, setShowEpics] = useState(true);

  // Adopt fresh server data whenever we're not mid-drag (adjusting state during render).
  const [synced, setSynced] = useState<typeof backlog.data>(undefined);
  if (backlog.data && backlog.data !== synced && !dragging) {
    setSynced(backlog.data);
    setContainers({
      ...Object.fromEntries(backlog.data.sprints.map((s) => [s.sprint.id, s.issues])),
      backlog: backlog.data.backlog,
    });
  }

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const createSprint = useMutation({
    mutationFn: () => post(`/projects/${project.id}/sprints`, {}),
    onSuccess: () => invalidate(project.id),
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (!backlog.data) {
    return <div className="flex h-full items-center justify-center text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>;
  }
  const epics = new Map(backlog.data.epics.map((e) => [e.id, e]));
  const sprints = backlog.data.sprints.map((s) => s.sprint);
  const planned = sprints.filter((s) => s.state === "planned");
  const hasActive = sprints.some((s) => s.state === "active");

  const find = (id: string) =>
    id.startsWith("container:") ? id.slice(10) : Object.keys(containers).find((k) => containers[k].some((i) => i.id === id));

  function onDragOver(e: DragOverEvent) {
    if (!e.over) return;
    const from = find(String(e.active.id));
    const to = find(String(e.over.id));
    if (!from || !to || from === to) return;
    setContainers((c) => {
      const item = c[from].find((i) => i.id === e.active.id)!;
      const target = [...c[to]];
      const idx = target.findIndex((i) => i.id === e.over!.id);
      target.splice(idx >= 0 ? idx : target.length, 0, item);
      return { ...c, [from]: c[from].filter((i) => i.id !== e.active.id), [to]: target };
    });
  }

  async function onDragEnd(e: DragEndEvent) {
    const original = dragging;
    setDragging(null);
    if (!e.over || !original) return;
    const to = find(String(e.active.id));
    if (!to) return;
    let list = containers[to];
    const oldIdx = list.findIndex((i) => i.id === e.active.id);
    const overIdx = list.findIndex((i) => i.id === e.over!.id);
    if (overIdx >= 0 && overIdx !== oldIdx) {
      list = [...list];
      const [m] = list.splice(oldIdx, 1);
      list.splice(overIdx, 0, m);
      setContainers((c) => ({ ...c, [to]: list }));
    }
    const idx = list.findIndex((i) => i.id === e.active.id);
    const newSprint = to === "backlog" ? null : to;
    const sprintChanged = newSprint !== original.sprint_id;
    try {
      await post(`/issues/${e.active.id}/move`, {
        prev_id: list[idx - 1]?.id,
        next_id: list[idx + 1]?.id,
        set_sprint: sprintChanged,
        sprint_id: newSprint,
      });
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      invalidate(project.id);
      qc.invalidateQueries({ queryKey: ["config", project.id] });
    }
  }

  const renderRows = (issues: IssueSummary[]) => (
    <SortableContext items={issues.map((i) => i.id)} strategy={verticalListSortingStrategy}>
      {issues.map((i) => (
        <Row key={i.id} issue={i} config={config} epics={epics} href={`${base}/issues/${i.key}`} disabled={!canEdit} />
      ))}
    </SortableContext>
  );

  return (
    <div className="flex h-full">
      {showEpics && (
        <aside className="hidden w-64 shrink-0 overflow-y-auto border-r p-3 xl:block" aria-label="Epics">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Epics</h2>
            {canEdit && (
              <Button size="icon-sm" variant="ghost" aria-label="New epic" onClick={() => openQuickCreate({ projectId: project.id, typeKind: "epic" })}><Plus /></Button>
            )}
          </div>
          <ul className="space-y-1.5">
            {backlog.data.epics.map((e) => {
              const pct = e.child_count ? Math.round((100 * e.child_done_count) / e.child_count) : 0;
              return (
                <li key={e.id}>
                  <Link href={`${base}/issues/${e.key}`} className="block rounded-lg border bg-card p-2.5 hover:border-ring/40">
                    <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground"><Zap className="size-3 text-violet-500" />{e.key}</div>
                    <p className="mt-0.5 line-clamp-2 text-[13px]">{e.summary}</p>
                    <div className="mt-2 h-1 rounded-full bg-muted"><div className="h-1 rounded-full bg-violet-500" style={{ width: `${pct}%` }} /></div>
                    <p className="mt-1 text-[11px] text-muted-foreground">{e.child_done_count}/{e.child_count} done</p>
                  </Link>
                </li>
              );
            })}
            {backlog.data.epics.length === 0 && <p className="text-xs text-muted-foreground">No epics yet.</p>}
          </ul>
        </aside>
      )}
      <div className="min-w-0 flex-1 overflow-y-auto p-4 md:p-6">
        <div className="mb-4 flex items-center gap-2">
          <Button size="sm" variant="ghost" className="hidden xl:inline-flex" onClick={() => setShowEpics((v) => !v)}>
            <Zap /> {showEpics ? "Hide" : "Show"} epics
          </Button>
          <span className="flex-1" />
          {canEdit && (
            <>
              <Button size="sm" variant="secondary" onClick={() => openQuickCreate({ projectId: project.id, sprintId: null })}><Plus /> Issue</Button>
              <Button size="sm" variant="secondary" onClick={() => createSprint.mutate()} loading={createSprint.isPending}><Plus /> Sprint</Button>
            </>
          )}
        </div>
        <DndContext
          sensors={sensors}
          collisionDetection={closestCorners}
          onDragStart={(e) => {
            const all = Object.values(containers).flat();
            setDragging(all.find((i) => i.id === e.active.id) ?? null);
          }}
          onDragOver={onDragOver}
          onDragEnd={onDragEnd}
          onDragCancel={() => { setDragging(null); invalidate(project.id); }}
        >
          <div className="space-y-4">
            {sprints.map((s) => (
              <Container
                key={s.id}
                id={s.id}
                issues={containers[s.id] ?? []}
                collapsed={collapsed[s.id]}
                onToggle={() => setCollapsed((c) => ({ ...c, [s.id]: !c[s.id] }))}
                title={
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">{s.name}</span>
                    {s.state === "active" && <Badge variant="success">Active</Badge>}
                    {s.start_date && <span className="text-xs text-muted-foreground">{fmtDate(s.start_date)} – {fmtDate(s.end_date)}</span>}
                    {s.goal && <span className="hidden max-w-md truncate text-xs text-muted-foreground lg:inline">· {s.goal}</span>}
                  </span>
                }
                header={<SprintHeader sprint={s} planned={planned.filter((p) => p.id !== s.id)} isAdmin={isAdmin} canEdit={canEdit} hasActive={hasActive} />}
              >
                {renderRows(containers[s.id] ?? [])}
              </Container>
            ))}
            <Container
              id="backlog"
              issues={containers.backlog ?? []}
              collapsed={collapsed.backlog}
              onToggle={() => setCollapsed((c) => ({ ...c, backlog: !c.backlog }))}
              title={<span className="text-sm font-semibold">Backlog</span>}
              header={<span className="text-xs tabular-nums text-muted-foreground">{(containers.backlog ?? []).reduce((a, i) => a + Number(i.story_points ?? 0), 0)} pts</span>}
            >
              {renderRows(containers.backlog ?? [])}
            </Container>
          </div>
          <DragOverlay>
            {dragging && (
              <div className="flex h-10 items-center gap-2.5 rounded-lg border bg-card px-3 text-sm shadow-lg">
                <span className="font-mono text-xs text-muted-foreground">{dragging.key}</span> {dragging.summary}
              </div>
            )}
          </DragOverlay>
        </DndContext>
      </div>
    </div>
  );
}

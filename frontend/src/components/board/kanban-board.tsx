"use client";

import { useMemo, useState } from "react";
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
  type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Ban, Plus } from "lucide-react";
import { IssueCard } from "@/components/issues/issue-card";
import { StatusIcon } from "@/components/issues/meta";
import { errorMessage, post } from "@/lib/api";
import { useCreateIssue } from "@/lib/hooks";
import type { Board, IssueSummary, ProjectConfig, Status } from "@/lib/types";
import { cn } from "@/lib/utils";

type Columns = Record<string, IssueSummary[]>;

function toColumns(board: Board): Columns {
  return Object.fromEntries(board.columns.map((c) => [c.status.id, c.issues]));
}

/** Statuses the current user may move an issue into (mirrors server rules for UI hints only). */
function allowedTargets(config: ProjectConfig, fromStatusId: string): Set<string> {
  const all = config.statuses.map((s) => s.id);
  if (!config.workflow.enforce_transitions) return new Set(all);
  const ok = config.transitions
    .filter((t) => (t.from_status_id === null || t.from_status_id === fromStatusId) && t.allowed_roles.includes(config.role))
    .map((t) => t.to_status_id);
  return new Set([fromStatusId, ...ok]);
}

function SortableCard({ issue, config, href }: { issue: IssueSummary; config: ProjectConfig; href: string }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: issue.id,
    data: { statusId: issue.status_id },
    disabled: config.role === "viewer",
  });
  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("touch-none", isDragging && "opacity-30")}
      {...attributes}
      {...listeners}
      aria-roledescription="Draggable issue card"
    >
      <IssueCard issue={issue} config={config} href={href} />
    </div>
  );
}

function QuickAddForm({ status, config, sprintId, onClose }: {
  status: Status; config: ProjectConfig; sprintId?: string | null; onClose: () => void;
}) {
  const [text, setText] = useState("");
  const create = useCreateIssue(config.project.id);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (!text.trim()) return;
        await create.mutateAsync({ summary: text, status_id: status.id, sprint_id: sprintId ?? undefined }).catch(() => null);
        setText("");
      }}
    >
      <textarea
        autoFocus
        rows={2}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            e.currentTarget.form?.requestSubmit();
          }
          if (e.key === "Escape") onClose();
        }}
        onBlur={() => !text && onClose()}
        placeholder="What needs to be done? (Enter to save, Esc to close)"
        aria-label={`New issue in ${status.name}`}
        className="w-full resize-none rounded-lg border border-ring bg-card p-2 text-[13px] outline-none"
      />
    </form>
  );
}

function Column({
  status,
  issues,
  config,
  hrefFor,
  sprintId,
  dropState,
}: {
  status: Status;
  issues: IssueSummary[];
  config: ProjectConfig;
  hrefFor: (key: string) => string;
  sprintId?: string | null;
  dropState: "idle" | "allowed" | "blocked";
}) {
  const { setNodeRef, isOver } = useDroppable({ id: `col:${status.id}`, data: { statusId: status.id } });
  const [adding, setAdding] = useState(false);
  const overLimit = status.wip_limit !== null && issues.length > status.wip_limit;
  const points = issues.reduce((s, i) => s + Number(i.story_points ?? 0), 0);
  return (
    <section
      aria-label={`${status.name} column`}
      className={cn(
        "group/col flex w-72 shrink-0 flex-col rounded-xl bg-muted/50 transition-colors",
        overLimit && "bg-destructive/8 ring-1 ring-destructive/40",
        dropState === "blocked" && "opacity-50",
        isOver && dropState === "allowed" && "ring-2 ring-primary/40",
      )}
    >
      <header className="flex items-center gap-2 px-3 pb-2 pt-3">
        <StatusIcon status={status} />
        <h3 className="text-[13px] font-semibold">{status.name}</h3>
        <span className={cn("text-xs text-muted-foreground", overLimit && "font-semibold text-destructive")}>
          {issues.length}
          {status.wip_limit !== null && ` / ${status.wip_limit}`}
        </span>
        {dropState === "blocked" && <Ban className="size-3.5 text-muted-foreground" aria-label="Transition not allowed" />}
        <span className="ml-auto text-[11px] text-muted-foreground" title="Story points">{points ? `${points} pts` : ""}</span>
        {config.role !== "viewer" && config.project.status === "active" && (
          <button onClick={() => setAdding(true)} aria-label={`Add issue to ${status.name}`}
            className="rounded p-0.5 text-muted-foreground opacity-60 hover:bg-accent hover:text-foreground hover:opacity-100 focus:opacity-100 group-hover/col:opacity-100">
            <Plus className="size-3.5" />
          </button>
        )}
      </header>
      {overLimit && <p className="px-3 pb-1 text-[11px] font-medium text-destructive">WIP limit exceeded</p>}
      <div ref={setNodeRef} className="flex min-h-24 flex-1 flex-col gap-2 overflow-y-auto px-2 pb-2">
        {adding && <QuickAddForm status={status} config={config} sprintId={sprintId} onClose={() => setAdding(false)} />}
        <SortableContext items={issues.map((i) => i.id)} strategy={verticalListSortingStrategy}>
          {issues.map((issue) => (
            <SortableCard key={issue.id} issue={issue} config={config} href={hrefFor(issue.key)} />
          ))}
        </SortableContext>
      </div>
    </section>
  );
}

export function KanbanBoard({
  board,
  config,
  hrefFor,
}: {
  board: Board;
  config: ProjectConfig;
  hrefFor: (key: string) => string;
}) {
  const qc = useQueryClient();
  const [columns, setColumns] = useState<Columns>(() => toColumns(board));
  const [active, setActive] = useState<IssueSummary | null>(null);
  const [origin, setOrigin] = useState<string | null>(null);

  // Adopt fresh server data whenever we're not mid-drag (adjusting state during render).
  const [syncedBoard, setSyncedBoard] = useState(board);
  if (board !== syncedBoard && !active) {
    setSyncedBoard(board);
    setColumns(toColumns(board));
  }

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const allowed = useMemo(() => (origin ? allowedTargets(config, origin) : null), [origin, config]);

  function columnOf(id: string): string | undefined {
    if (id.startsWith("col:")) return id.slice(4);
    return Object.keys(columns).find((k) => columns[k].some((i) => i.id === id));
  }

  function onDragStart(e: DragStartEvent) {
    const col = columnOf(String(e.active.id));
    if (!col) return;
    setOrigin(col);
    setActive(columns[col].find((i) => i.id === e.active.id) ?? null);
  }

  function onDragOver(e: DragOverEvent) {
    const { active: a, over } = e;
    if (!over) return;
    const from = columnOf(String(a.id));
    const to = columnOf(String(over.id));
    if (!from || !to || from === to) return;
    if (allowed && !allowed.has(to)) return; // don't preview illegal moves
    setColumns((cols) => {
      const item = cols[from].find((i) => i.id === a.id);
      if (!item) return cols;
      const target = [...cols[to]];
      const overIndex = target.findIndex((i) => i.id === over.id);
      target.splice(overIndex >= 0 ? overIndex : target.length, 0, { ...item, status_id: to });
      return { ...cols, [from]: cols[from].filter((i) => i.id !== a.id), [to]: target };
    });
  }

  async function onDragEnd(e: DragEndEvent) {
    const { active: a, over } = e;
    const startCol = origin;
    setActive(null);
    setOrigin(null);
    if (!over || !startCol) {
      setColumns(toColumns(board));
      return;
    }
    const col = columnOf(String(a.id));
    if (!col) return;
    let list = columns[col];
    const oldIndex = list.findIndex((i) => i.id === a.id);
    let newIndex = over.id === `col:${col}` ? list.length - 1 : list.findIndex((i) => i.id === over.id);
    if (newIndex < 0) newIndex = oldIndex;
    if (oldIndex !== newIndex) {
      list = [...list];
      const [moved] = list.splice(oldIndex, 1);
      list.splice(newIndex, 0, moved);
      setColumns((cols) => ({ ...cols, [col]: list }));
    }
    const idx = list.findIndex((i) => i.id === a.id);
    const statusChanged = col !== startCol;
    if (!statusChanged && oldIndex === newIndex) return;
    try {
      await post(`/issues/${a.id}/move`, {
        status_id: statusChanged ? col : undefined,
        prev_id: list[idx - 1]?.id,
        next_id: list[idx + 1]?.id,
      });
    } catch (err) {
      toast.error(errorMessage(err));
      setColumns(toColumns(board)); // revert to server truth
    } finally {
      qc.invalidateQueries({ queryKey: ["board", config.project.id] });
      qc.invalidateQueries({ queryKey: ["issue", String(a.id)] });
      qc.invalidateQueries({ queryKey: ["projects"] });
    }
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCorners}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDragEnd={onDragEnd}
      onDragCancel={() => { setActive(null); setOrigin(null); setColumns(toColumns(board)); }}
      accessibility={{
        screenReaderInstructions: {
          draggable: "To pick up an issue, press space or enter. Use arrow keys to move it, then press space or enter to drop.",
        },
      }}
    >
      <div className="flex h-full gap-3 overflow-x-auto p-4 pt-3">
        {board.columns.map(({ status }) => (
          <Column
            key={status.id}
            status={status}
            issues={columns[status.id] ?? []}
            config={config}
            hrefFor={hrefFor}
            sprintId={board.sprint?.id}
            dropState={!allowed ? "idle" : allowed.has(status.id) ? "allowed" : "blocked"}
          />
        ))}
      </div>
      <DragOverlay dropAnimation={{ duration: 160, easing: "ease-out" }}>
        {active ? <IssueCard issue={active} config={config} href={hrefFor(active.key)} dragging className="w-68" /> : null}
      </DragOverlay>
    </DndContext>
  );
}

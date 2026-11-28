"use client";

import Link from "next/link";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Avatar, EmptyState } from "@/components/ui/misc";
import { LabelChip, Points, PriorityIcon, StatusIcon, TypeIcon } from "@/components/issues/meta";
import { useWorkspace } from "@/lib/session";
import type { IssueSummary, Page, Priority, Status, IssueTypeDef } from "@/lib/types";
import { cn, fmtDate, isOverdue } from "@/lib/utils";

export interface SortState {
  field: string;
  direction: "asc" | "desc";
}

export interface Lookup {
  status: (id: string) => Status | undefined;
  type: (id: string) => IssueTypeDef | undefined;
  priority: (id: string) => Priority | undefined;
  projectKey?: (projectId: string) => string | undefined;
}

const COLUMNS: { field?: string; label: string; className: string }[] = [
  { field: "key", label: "Key", className: "w-24" },
  { field: "summary", label: "Summary", className: "flex-1 min-w-0" },
  { field: "status", label: "Status", className: "w-32 hidden @xl:flex" },
  { field: "priority", label: "Priority", className: "w-24 hidden @2xl:flex" },
  { label: "Assignee", className: "w-36 hidden @4xl:flex" },
  { field: "due_date", label: "Due", className: "w-20 hidden @3xl:flex" },
  { field: "story_points", label: "Pts", className: "w-12 hidden @lg:flex justify-end" },
  { field: "updated_at", label: "Updated", className: "w-24 hidden @5xl:flex" },
];

export function IssueTable({
  page,
  loading,
  lookup,
  sort,
  onSort,
  offset,
  onOffset,
  emptyTitle = "No issues match",
  emptyDescription,
}: {
  page?: Page<IssueSummary>;
  loading?: boolean;
  lookup: Lookup;
  sort: SortState;
  onSort: (s: SortState) => void;
  offset: number;
  onOffset: (o: number) => void;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  const { base } = useWorkspace();
  return (
    <div className="@container overflow-hidden rounded-xl border bg-card">
      <div className="flex items-center gap-3 border-b bg-muted/40 px-3 py-2 text-xs font-medium text-muted-foreground" role="row">
        {COLUMNS.map((c) => (
          <button
            key={c.label}
            disabled={!c.field}
            onClick={() => c.field && onSort({ field: c.field, direction: sort.field === c.field && sort.direction === "asc" ? "desc" : "asc" })}
            className={cn("flex items-center gap-1 text-left disabled:cursor-default", c.className, c.field && "hover:text-foreground")}
            aria-sort={sort.field === c.field ? (sort.direction === "asc" ? "ascending" : "descending") : undefined}
          >
            {c.label}
            {sort.field === c.field && (sort.direction === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
          </button>
        ))}
      </div>
      {loading && !page && <div className="flex justify-center py-10 text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>}
      {page && page.items.length === 0 && <EmptyState className="m-4 border-0" title={emptyTitle} description={emptyDescription} />}
      <div role="rowgroup">
        {page?.items.map((i) => {
          const status = lookup.status(i.status_id);
          const overdue = isOverdue(i.due_date, status?.category === "done");
          return (
            <Link key={i.id} href={`${base}/issues/${i.key}`} role="row"
              className="flex h-10 items-center gap-3 border-b px-3 text-sm last:border-0 hover:bg-accent/40">
              <span className="flex w-24 items-center gap-1.5 font-mono text-xs text-muted-foreground">
                <TypeIcon type={lookup.type(i.type_id)} className="size-3.5" /> {i.key}
              </span>
              <span className="flex min-w-0 flex-1 items-center gap-2">
                <span className={cn("truncate", status?.category === "done" && "text-muted-foreground")}>{i.summary}</span>
                <span className="hidden gap-1 @6xl:flex">{i.labels.slice(0, 2).map((l) => <LabelChip key={l.id} name={l.name} color={l.color} />)}</span>
              </span>
              <span className="hidden w-32 items-center gap-1.5 truncate text-xs @xl:flex"><StatusIcon status={status} /> {status?.name}</span>
              <span className="hidden w-24 items-center gap-1.5 text-xs @2xl:flex">
                <PriorityIcon priority={lookup.priority(i.priority_id)} /> {lookup.priority(i.priority_id)?.name}
              </span>
              <span className="hidden w-36 items-center gap-1.5 truncate text-xs @4xl:flex">
                <Avatar name={i.assignee?.full_name} color={i.assignee?.avatar_color} size={18} />
                <span className="truncate">{i.assignee?.full_name ?? <span className="text-muted-foreground">Unassigned</span>}</span>
              </span>
              <span className={cn("hidden w-20 text-xs @3xl:flex", overdue ? "font-medium text-destructive" : "text-muted-foreground")}>{fmtDate(i.due_date)}</span>
              <span className="hidden w-12 justify-end @lg:flex"><Points value={i.story_points} /></span>
              <span className="hidden w-24 text-xs text-muted-foreground @5xl:flex">{fmtDate(i.updated_at)}</span>
            </Link>
          );
        })}
      </div>
      {page && page.total > page.limit && (
        <div className="flex items-center justify-between border-t px-3 py-2 text-xs text-muted-foreground">
          <span>{offset + 1}–{Math.min(offset + page.limit, page.total)} of {page.total}</span>
          <div className="flex gap-1">
            <Button size="icon-sm" variant="ghost" disabled={offset === 0} onClick={() => onOffset(Math.max(0, offset - page.limit))} aria-label="Previous page"><ChevronLeft /></Button>
            <Button size="icon-sm" variant="ghost" disabled={offset + page.limit >= page.total} onClick={() => onOffset(offset + page.limit)} aria-label="Next page"><ChevronRight /></Button>
          </div>
        </div>
      )}
    </div>
  );
}

export function configLookup(config: { statuses: Status[]; types: IssueTypeDef[]; priorities: Priority[] }): Lookup {
  return {
    status: (id) => config.statuses.find((s) => s.id === id),
    type: (id) => config.types.find((t) => t.id === id),
    priority: (id) => config.priorities.find((p) => p.id === id),
  };
}

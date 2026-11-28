"use client";

import Link from "next/link";
import { CalendarClock, GitBranch, MessageSquare, Sparkles } from "lucide-react";
import { Avatar } from "@/components/ui/misc";
import { LabelChip, Points, PriorityIcon, TypeIcon } from "@/components/issues/meta";
import type { IssueSummary, ProjectConfig } from "@/lib/types";
import { cn, fmtDate, isOverdue } from "@/lib/utils";

export function IssueCard({
  issue,
  config,
  href,
  dragging,
  className,
}: {
  issue: IssueSummary;
  config: ProjectConfig;
  href: string;
  dragging?: boolean;
  className?: string;
}) {
  const type = config.types.find((t) => t.id === issue.type_id);
  const priority = config.priorities.find((p) => p.id === issue.priority_id);
  const status = config.statuses.find((s) => s.id === issue.status_id);
  const overdue = isOverdue(issue.due_date, status?.category === "done");
  return (
    <div
      className={cn(
        "group rounded-lg border bg-card p-2.5 text-left shadow-xs transition-shadow hover:border-ring/40 hover:shadow-sm",
        dragging && "rotate-1 shadow-lg ring-2 ring-primary/40",
        status?.category === "done" && "opacity-75",
        className,
      )}
    >
      <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <TypeIcon type={type} className="size-3.5" />
        <Link href={href} className="font-mono hover:text-foreground hover:underline" onClick={(e) => e.stopPropagation()}>
          {issue.key}
        </Link>
        {issue.created_by_ai && <Sparkles className="size-3 text-primary" aria-label="Created with AI" />}
        <span className="ml-auto" />
        <PriorityIcon priority={priority} />
      </div>
      <Link href={href} className="mt-1 line-clamp-3 block text-[13px] leading-snug text-foreground" onClick={(e) => e.stopPropagation()}>
        {issue.summary}
      </Link>
      {issue.labels.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {issue.labels.slice(0, 3).map((l) => <LabelChip key={l.id} name={l.name} color={l.color} />)}
        </div>
      )}
      <div className="mt-2 flex items-center gap-2 text-[11px] text-muted-foreground">
        {issue.due_date && (
          <span className={cn("inline-flex items-center gap-1", overdue && "font-medium text-destructive")}>
            <CalendarClock className="size-3" /> {fmtDate(issue.due_date)}
          </span>
        )}
        {issue.child_count > 0 && (
          <span className="inline-flex items-center gap-1" title="Sub-issues done">
            <GitBranch className="size-3" /> {issue.child_done_count}/{issue.child_count}
          </span>
        )}
        {issue.comment_count > 0 && (
          <span className="inline-flex items-center gap-1">
            <MessageSquare className="size-3" /> {issue.comment_count}
          </span>
        )}
        <span className="ml-auto flex items-center gap-1.5">
          <Points value={issue.story_points} />
          <Avatar name={issue.assignee?.full_name} color={issue.assignee?.avatar_color} size={20} />
        </span>
      </div>
    </div>
  );
}

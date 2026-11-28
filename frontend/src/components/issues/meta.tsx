import { Bookmark, Bug, CheckSquare, CircleDashed, GitBranch, Zap } from "lucide-react";
import type { IssueKind, IssueTypeDef, Priority, Status, StatusCategory } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_ICON: Record<IssueKind, typeof Bug> = {
  epic: Zap,
  story: Bookmark,
  task: CheckSquare,
  bug: Bug,
  subtask: GitBranch,
};

export function TypeIcon({ type, className }: { type?: IssueTypeDef; className?: string }) {
  if (!type) return <CircleDashed className={cn("size-4 text-muted-foreground", className)} />;
  const Icon = KIND_ICON[type.kind] ?? CheckSquare;
  return (
    <span title={type.name} className={cn("inline-flex size-4 shrink-0 items-center justify-center rounded-[4px]", className)} style={{ background: type.color }}>
      <Icon className="size-2.5 text-white" strokeWidth={3} />
    </span>
  );
}

/** Signal-bar priority glyph (Urgent shows an exclamation badge). */
export function PriorityIcon({ priority, className }: { priority?: Priority; className?: string }) {
  if (!priority) return null;
  if (priority.level >= 4) {
    return (
      <span title={priority.name} className={cn("inline-flex size-4 items-center justify-center rounded-[4px] text-[10px] font-bold text-white", className)} style={{ background: priority.color }}>
        !
      </span>
    );
  }
  return (
    <span title={priority.name} className={cn("inline-flex size-4 items-end justify-center gap-[2px] pb-[2px]", className)} aria-label={priority.name}>
      {[1, 2, 3].map((bar) => (
        <span
          key={bar}
          className="w-[3px] rounded-[1px]"
          style={{ height: 3 + bar * 3, background: priority.level >= bar ? priority.color : "var(--border)" }}
        />
      ))}
    </span>
  );
}

export function StatusIcon({ status, className }: { status?: Status; className?: string }) {
  if (!status) return null;
  const cat: StatusCategory = status.category;
  return (
    <svg viewBox="0 0 16 16" className={cn("size-3.5 shrink-0", className)} aria-label={status.name}>
      <circle cx="8" cy="8" r="6" fill="none" stroke={status.color} strokeWidth="2" strokeDasharray={cat === "todo" ? "2.5 2" : undefined} />
      {cat === "in_progress" && <path d="M8 4 A4 4 0 0 1 8 12 Z" fill={status.color} />}
      {cat === "done" && (
        <>
          <circle cx="8" cy="8" r="6" fill={status.color} />
          <path d="M5.2 8.2 7.1 10 10.8 6.2" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </>
      )}
    </svg>
  );
}

export function LabelChip({ name, color }: { name: string; color: string }) {
  return (
    <span className="inline-flex max-w-32 items-center gap-1 rounded-full border px-1.5 py-px text-[11px] text-muted-foreground">
      <span className="size-1.5 shrink-0 rounded-full" style={{ background: color }} />
      <span className="truncate">{name}</span>
    </span>
  );
}

export function Points({ value }: { value: string | number | null }) {
  if (value === null || value === undefined) return null;
  const n = Number(value);
  return (
    <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-muted px-1 text-[10px] font-medium text-muted-foreground" title={`${n} story points`}>
      {Number.isInteger(n) ? n : n.toFixed(1)}
    </span>
  );
}

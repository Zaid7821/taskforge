"use client";

import { useState } from "react";
import { IssueTable, configLookup, type SortState } from "@/components/issues/issue-table";
import { useIssueSearch, useWorkspaceMeta } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { FilterNode } from "@/lib/types";

const TABS: { id: string; label: string; filter: FilterNode }[] = [
  { id: "assigned", label: "Assigned to me", filter: { op: "and", conditions: [{ field: "assignee", op: "eq", value: "me" }, { field: "status_category", op: "in", value: ["todo", "in_progress"] }] } },
  { id: "progress", label: "In progress", filter: { op: "and", conditions: [{ field: "assignee", op: "eq", value: "me" }, { field: "status_category", op: "eq", value: "in_progress" }] } },
  { id: "overdue", label: "Overdue", filter: { op: "and", conditions: [{ field: "assignee", op: "eq", value: "me" }, { field: "overdue", op: "eq", value: true }] } },
  { id: "reported", label: "Reported by me", filter: { field: "reporter", op: "eq", value: "me" } },
  { id: "done", label: "Recently done", filter: { op: "and", conditions: [{ field: "assignee", op: "eq", value: "me" }, { field: "resolved_at", op: "gte", value: "-14d" }] } },
];

export default function MyWorkPage() {
  const { ws } = useWorkspace();
  const meta = useWorkspaceMeta(ws.id);
  const [tab, setTab] = useState("assigned");
  const [sort, setSort] = useState<SortState>({ field: "priority", direction: "desc" });
  const [offset, setOffset] = useState(0);
  const filter = TABS.find((t) => t.id === tab)!.filter;
  const page = useIssueSearch({ workspaceId: ws.id }, { filter, sort: [sort], limit: 50, offset });
  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 md:p-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">My work</h1>
        <p className="text-sm text-muted-foreground">Everything on your plate across {ws.name}.</p>
      </div>
      <div className="flex flex-wrap gap-1">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => { setTab(t.id); setOffset(0); }}
            className={`rounded-full border px-3 py-1 text-xs ${tab === t.id ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent"}`}>
            {t.label}
          </button>
        ))}
      </div>
      {meta.data && (
        <IssueTable page={page.data} loading={page.isLoading} lookup={configLookup(meta.data)} sort={sort}
          onSort={setSort} offset={offset} onOffset={setOffset} emptyTitle="Nothing here" emptyDescription="Enjoy the calm — or pick something up from a backlog." />
      )}
    </div>
  );
}

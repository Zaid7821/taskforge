"use client";

import { useState } from "react";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { IssueTable, configLookup, type SortState } from "@/components/issues/issue-table";
import { useIssueSearch, useWorkspaceMeta } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { FilterNode } from "@/lib/types";

export default function WorkspaceIssuesPage() {
  const { ws } = useWorkspace();
  const meta = useWorkspaceMeta(ws.id);
  const [text, setText] = useState("");
  const [projects, setProjects] = useState<string[]>([]);
  const [category, setCategory] = useState<string>("open");
  const [sort, setSort] = useState<SortState>({ field: "updated_at", direction: "desc" });
  const [offset, setOffset] = useState(0);
  const conditions: FilterNode[] = [];
  if (text.trim()) conditions.push({ field: "text", op: "contains", value: text.trim() });
  if (projects.length) conditions.push({ field: "project", op: "in", value: projects });
  if (category === "open") conditions.push({ field: "status_category", op: "in", value: ["todo", "in_progress"] });
  if (category === "done") conditions.push({ field: "status_category", op: "eq", value: "done" });
  const page = useIssueSearch({ workspaceId: ws.id }, { filter: conditions.length ? { op: "and", conditions } : null, sort: [sort], limit: 50, offset });

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 md:p-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Issues</h1>
        <p className="text-sm text-muted-foreground">Search and filter issues across every project you can access.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input value={text} onChange={(e) => { setText(e.target.value); setOffset(0); }} placeholder="Search text or key…" className="w-64 pl-7" aria-label="Search issues" />
        </div>
        <select value={category} onChange={(e) => { setCategory(e.target.value); setOffset(0); }} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="Status">
          <option value="open">Open</option><option value="done">Done</option><option value="all">All</option>
        </select>
        <div className="flex flex-wrap gap-1">
          {meta.data?.projects.map((p) => {
            const on = projects.includes(p.id);
            return (
              <button key={p.id} onClick={() => { setProjects(on ? projects.filter((x) => x !== p.id) : [...projects, p.id]); setOffset(0); }}
                className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs ${on ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent"}`}>
                <span className="size-2 rounded-sm" style={{ background: p.color }} />{p.key}
              </button>
            );
          })}
        </div>
      </div>
      {meta.data && (
        <IssueTable page={page.data} loading={page.isLoading} lookup={configLookup(meta.data)} sort={sort} onSort={setSort} offset={offset} onOffset={setOffset} />
      )}
    </div>
  );
}

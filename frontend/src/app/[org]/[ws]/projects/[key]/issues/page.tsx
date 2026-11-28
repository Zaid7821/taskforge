"use client";

import { useState } from "react";
import { FilterBar } from "@/components/board/filter-bar";
import { emptyFilters, toFilterNode } from "@/components/board/filters";
import { IssueTable, configLookup, type SortState } from "@/components/issues/issue-table";
import { useIssueSearch } from "@/lib/hooks";
import { useProjectCtx } from "@/lib/project-context";
import type { FilterNode } from "@/lib/types";

const PRESETS: { id: string; label: string; filter: FilterNode | null }[] = [
  { id: "all", label: "All", filter: null },
  { id: "open", label: "Open", filter: { field: "status_category", op: "in", value: ["todo", "in_progress"] } },
  { id: "mine", label: "Assigned to me", filter: { field: "assignee", op: "eq", value: "me" } },
  { id: "overdue", label: "Overdue", filter: { field: "overdue", op: "eq", value: true } },
  { id: "bugs", label: "Bugs", filter: { field: "type_kind", op: "eq", value: "bug" } },
  { id: "done", label: "Done", filter: { field: "status_category", op: "eq", value: "done" } },
];

export default function ProjectIssuesPage() {
  const { project, config } = useProjectCtx();
  const [filters, setFilters] = useState(emptyFilters);
  const [preset, setPreset] = useState("open");
  const [sort, setSort] = useState<SortState>({ field: "priority", direction: "desc" });
  const [offset, setOffset] = useState(0);
  const chips = toFilterNode(filters);
  const presetFilter = PRESETS.find((p) => p.id === preset)?.filter ?? null;
  const filter: FilterNode | null = chips && presetFilter ? { op: "and", conditions: [presetFilter, chips] } : chips ?? presetFilter;
  const page = useIssueSearch({ projectId: project.id }, { filter, sort: [sort], limit: 50, offset });

  return (
    <div className="space-y-3 p-4 md:p-6">
      <div className="flex flex-wrap gap-1">
        {PRESETS.map((p) => (
          <button key={p.id} onClick={() => { setPreset(p.id); setOffset(0); }}
            className={`rounded-full border px-3 py-1 text-xs ${preset === p.id ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground hover:bg-accent"}`}>
            {p.label}
          </button>
        ))}
      </div>
      <FilterBar config={config} value={filters} onChange={(v) => { setFilters(v); setOffset(0); }} view="list" />
      <IssueTable page={page.data} loading={page.isLoading} lookup={configLookup(config)} sort={sort}
        onSort={(s) => { setSort(s); setOffset(0); }} offset={offset} onOffset={setOffset} />
    </div>
  );
}

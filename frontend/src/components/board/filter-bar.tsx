"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bookmark, ChevronDown, Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Dialog, DialogContent, DialogFooter, DialogHeader } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/input";
import { Avatar } from "@/components/ui/misc";
import { PriorityIcon, TypeIcon } from "@/components/issues/meta";
import { type BoardFilterState, emptyFilters, fromFilterNode, isEmptyFilter, toFilterNode } from "@/components/board/filters";
import { del, errorMessage, get, post } from "@/lib/api";
import { useWorkspace } from "@/lib/session";
import type { FilterNode, ProjectConfig } from "@/lib/types";
import { cn } from "@/lib/utils";

interface SavedFilter {
  id: string;
  name: string;
  query: FilterNode;
  view: string;
  is_shared: boolean;
  owner_id: string;
}

function MultiMenu({ label, count, children }: { label: string; count: number; children: React.ReactNode }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant={count ? "secondary" : "ghost"} size="sm" className={cn(count && "border-primary/40 text-primary")}>
          {label}
          {count > 0 && <span className="rounded bg-primary/15 px-1 text-[10px]">{count}</span>}
          <ChevronDown className="opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="max-h-80 overflow-y-auto">{children}</DropdownMenuContent>
    </DropdownMenu>
  );
}

function toggle(list: string[], v: string) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export function FilterBar({
  config,
  value,
  onChange,
  view,
}: {
  config: ProjectConfig;
  value: BoardFilterState;
  onChange: (v: BoardFilterState) => void;
  view: "board" | "list";
}) {
  const { ws } = useWorkspace();
  const qc = useQueryClient();
  const projectId = config.project.id;
  const saved = useQuery({
    queryKey: ["saved-filters", ws.id, projectId],
    queryFn: () => get<SavedFilter[]>(`/workspaces/${ws.id}/filters`, { project_id: projectId }),
  });
  const [saveOpen, setSaveOpen] = useState(false);
  const [name, setName] = useState("");
  const [shared, setShared] = useState(false);
  const save = useMutation({
    mutationFn: () => post<SavedFilter>(`/workspaces/${ws.id}/filters`, {
      name, query: toFilterNode(value) ?? { op: "and", conditions: [] }, view, project_id: projectId, is_shared: shared,
    }),
    onSuccess: () => {
      toast.success("View saved");
      setSaveOpen(false);
      setName("");
      qc.invalidateQueries({ queryKey: ["saved-filters"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => del(`/filters/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-filters"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <div className="relative">
        <Search className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={value.text}
          onChange={(e) => onChange({ ...value, text: e.target.value })}
          placeholder="Filter issues…"
          className="h-7 w-44 pl-7 text-xs"
          aria-label="Filter by text"
        />
      </div>
      <div className="flex -space-x-1">
        {config.members.filter((m) => m.role !== "viewer").slice(0, 6).map((m) => (
          <button
            key={m.user.id}
            onClick={() => onChange({ ...value, assignees: toggle(value.assignees, m.user.id) })}
            className={cn("rounded-full ring-2 ring-background transition-transform hover:z-10 hover:-translate-y-0.5",
              value.assignees.includes(m.user.id) && "z-10 ring-primary")}
            aria-pressed={value.assignees.includes(m.user.id)}
            title={m.user.full_name}
          >
            <Avatar name={m.user.full_name} color={m.user.avatar_color} size={24} />
          </button>
        ))}
      </div>
      <MultiMenu label="Assignee" count={value.assignees.length}>
        <DropdownMenuCheckboxItem checked={value.assignees.includes("none")} onCheckedChange={() => onChange({ ...value, assignees: toggle(value.assignees, "none") })} onSelect={(e) => e.preventDefault()}>
          Unassigned
        </DropdownMenuCheckboxItem>
        {config.members.map((m) => (
          <DropdownMenuCheckboxItem key={m.user.id} checked={value.assignees.includes(m.user.id)} onSelect={(e) => e.preventDefault()}
            onCheckedChange={() => onChange({ ...value, assignees: toggle(value.assignees, m.user.id) })}>
            <Avatar name={m.user.full_name} color={m.user.avatar_color} size={16} /> {m.user.full_name}
          </DropdownMenuCheckboxItem>
        ))}
      </MultiMenu>
      <MultiMenu label="Type" count={value.types.length}>
        {config.types.map((t) => (
          <DropdownMenuCheckboxItem key={t.id} checked={value.types.includes(t.id)} onSelect={(e) => e.preventDefault()}
            onCheckedChange={() => onChange({ ...value, types: toggle(value.types, t.id) })}>
            <TypeIcon type={t} /> {t.name}
          </DropdownMenuCheckboxItem>
        ))}
      </MultiMenu>
      <MultiMenu label="Priority" count={value.priorities.length}>
        {config.priorities.map((p) => (
          <DropdownMenuCheckboxItem key={p.id} checked={value.priorities.includes(String(p.level))} onSelect={(e) => e.preventDefault()}
            onCheckedChange={() => onChange({ ...value, priorities: toggle(value.priorities, String(p.level)) })}>
            <PriorityIcon priority={p} /> {p.name}
          </DropdownMenuCheckboxItem>
        ))}
      </MultiMenu>
      <MultiMenu label="Label" count={value.labels.length}>
        {config.labels.map((l) => (
          <DropdownMenuCheckboxItem key={l.id} checked={value.labels.includes(l.id)} onSelect={(e) => e.preventDefault()}
            onCheckedChange={() => onChange({ ...value, labels: toggle(value.labels, l.id) })}>
            <span className="size-2 rounded-full" style={{ background: l.color }} /> {l.name}
          </DropdownMenuCheckboxItem>
        ))}
      </MultiMenu>
      {!isEmptyFilter(value) && (
        <Button variant="ghost" size="sm" onClick={() => onChange(emptyFilters)}>
          <X /> Clear
        </Button>
      )}
      <span className="flex-1" />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="sm">
            <Bookmark /> Views {saved.data?.length ? <span className="text-muted-foreground">{saved.data.length}</span> : null}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          <DropdownMenuLabel>Saved views</DropdownMenuLabel>
          {saved.data?.length === 0 && <p className="px-2 py-1.5 text-xs text-muted-foreground">No saved views yet.</p>}
          {saved.data?.map((f) => (
            <DropdownMenuItem key={f.id} onSelect={() => onChange(fromFilterNode(f.query))}>
              <span className="flex-1 truncate">{f.name}</span>
              {f.is_shared && <span className="text-[10px] text-muted-foreground">shared</span>}
              <button
                className="rounded p-0.5 text-muted-foreground hover:text-destructive"
                onClick={(e) => { e.stopPropagation(); e.preventDefault(); remove.mutate(f.id); }}
                aria-label={`Delete view ${f.name}`}
              >
                <X className="size-3" />
              </button>
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem disabled={isEmptyFilter(value)} onSelect={() => setSaveOpen(true)}>
            <Bookmark /> Save current filters…
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={saveOpen} onOpenChange={setSaveOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader title="Save view" description="Saved views keep these filters one click away." />
          <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid gap-3">
            <Field label="Name" htmlFor="view-name">
              <Input id="view-name" value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={shared} onChange={(e) => setShared(e.target.checked)} /> Share with workspace
            </label>
            <DialogFooter>
              <Button type="submit" loading={save.isPending}>Save</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader } from "@/components/ui/dialog";
import { Input, Textarea } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { AssigneePicker, LabelPicker, PriorityPicker, SprintPicker, StatusPicker, TypePicker } from "@/components/issues/pickers";
import { useConfig, useCreateIssue, useProjects } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { UUID } from "@/lib/types";
import { useUI } from "@/stores/ui";

export function QuickCreateDialog() {
  const { quickCreate, closeQuickCreate } = useUI();
  const { ws, base } = useWorkspace();
  const router = useRouter();
  const projects = useProjects(ws.id);
  const writable = (projects.data ?? []).filter((p) => p.role !== "viewer" && p.status === "active");
  const [projectId, setProjectId] = useState<UUID | undefined>();
  const cfg = useConfig(projectId);
  const create = useCreateIssue(projectId ?? "");
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [createMore, setCreateMore] = useState(false);

  // Reset the form each time the dialog opens (adjusting state during render, no effect).
  const [openedWith, setOpenedWith] = useState<typeof quickCreate | null>(null);
  if (quickCreate.open && openedWith !== quickCreate) {
    setOpenedWith(quickCreate);
    const d = quickCreate.defaults;
    setProjectId(d.projectId ?? (writable.some((p) => p.id === projectId) ? projectId : writable[0]?.id));
    setForm({ summary: "", description: "", status_id: d.statusId, sprint_id: d.sprintId ?? null, parent_id: d.parentId, label_ids: [] });
  } else if (!quickCreate.open && openedWith) {
    setOpenedWith(null);
  }
  if (!projectId && writable[0] && quickCreate.open) setProjectId(writable[0].id);

  // Defaults derived from the project's configuration; explicit choices in `form` win.
  const d = quickCreate.defaults;
  const kind = d.typeKind ?? (d.parentId ? "subtask" : "task");
  const valid = (id: unknown, list?: { id: string }[]) => (id && list?.some((x) => x.id === id) ? (id as string) : undefined);
  const values: Record<string, unknown> = cfg.data
    ? {
        ...form,
        type_id: valid(form.type_id, cfg.data.types) ?? cfg.data.types.find((t) => t.kind === kind)?.id,
        priority_id: valid(form.priority_id, cfg.data.priorities) ?? cfg.data.priorities.find((p) => p.level === 2)?.id,
        status_id: valid(form.status_id, cfg.data.statuses) ?? cfg.data.statuses[0]?.id,
      }
    : form;

  const set = (k: string) => (v: unknown) => setForm((f) => ({ ...f, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId || !String(form.summary ?? "").trim()) return;
    const body = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== undefined && v !== ""));
    const issue = await create.mutateAsync(body).catch(() => null);
    if (!issue) return;
    toast.success(`Created ${issue.key}`, {
      action: { label: "Open", onClick: () => router.push(`${base}/issues/${issue.key}`) },
    });
    if (createMore) setForm((f) => ({ ...f, summary: "", description: "" }));
    else closeQuickCreate();
  }

  const c = cfg.data;
  return (
    <Dialog open={quickCreate.open} onOpenChange={(o) => !o && closeQuickCreate()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader title="New issue" />
        {writable.length === 0 && !projects.isLoading ? (
          <p className="text-sm text-muted-foreground">Create a project first — issues always belong to a project.</p>
        ) : (
          <form onSubmit={submit} className="grid gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <div className="w-56">
                <Select
                  aria-label="Project"
                  value={projectId}
                  onValueChange={(v) => { setProjectId(v); setForm((f) => ({ ...f, status_id: undefined, sprint_id: null, label_ids: [] })); }}
                  options={writable.map((p) => ({ value: p.id, label: `${p.key} · ${p.name}` }))}
                />
              </div>
              {c && values.type_id ? <TypePicker types={c.types} value={values.type_id as string} onChange={set("type_id")} /> : null}
            </div>
            <Input
              autoFocus
              placeholder="Issue title"
              className="h-10 border-0 bg-transparent px-0 text-lg font-medium shadow-none focus-visible:ring-0"
              value={String(form.summary ?? "")}
              onChange={(e) => set("summary")(e.target.value)}
              maxLength={255}
              required
            />
            <Textarea
              placeholder="Add a description… (Markdown supported)"
              className="min-h-28"
              value={String(form.description ?? "")}
              onChange={(e) => set("description")(e.target.value)}
            />
            {c && (
              <div className="flex flex-wrap items-center gap-1 rounded-md border bg-muted/40 p-1">
                {values.status_id ? <StatusPicker statuses={c.statuses} value={values.status_id as string} onChange={set("status_id")} /> : null}
                {values.priority_id ? <PriorityPicker priorities={c.priorities} value={values.priority_id as string} onChange={set("priority_id")} /> : null}
                <AssigneePicker members={c.members} value={(form.assignee_id as string) ?? null} onChange={set("assignee_id")} />
                <LabelPicker labels={c.labels} value={(form.label_ids as string[]) ?? []} onChange={set("label_ids")} />
                {c.project.template === "scrum" && (
                  <SprintPicker sprints={c.sprints} value={(form.sprint_id as string) ?? null} onChange={set("sprint_id")} />
                )}
                <label className="flex items-center gap-1 px-1.5 text-sm text-muted-foreground">
                  Points
                  <input
                    type="number" min={0} max={999} step={0.5}
                    className="h-7 w-14 rounded-md border bg-card px-1.5 text-foreground"
                    value={(form.story_points as number | undefined) ?? ""}
                    onChange={(e) => set("story_points")(e.target.value === "" ? undefined : Number(e.target.value))}
                  />
                </label>
                <label className="flex items-center gap-1 px-1.5 text-sm text-muted-foreground">
                  Due
                  <input type="date" className="h-7 rounded-md border bg-card px-1.5 text-foreground"
                    value={(form.due_date as string) ?? ""} onChange={(e) => set("due_date")(e.target.value || undefined)} />
                </label>
              </div>
            )}
            <div className="mt-2 flex items-center justify-between">
              <label className="flex items-center gap-2 text-sm text-muted-foreground">
                <input type="checkbox" checked={createMore} onChange={(e) => setCreateMore(e.target.checked)} />
                Create more
              </label>
              <div className="flex gap-2">
                <Button type="button" variant="ghost" onClick={closeQuickCreate}>Cancel</Button>
                <Button type="submit" loading={create.isPending} disabled={!projectId || !String(form.summary ?? "").trim()}>
                  Create issue
                </Button>
              </div>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

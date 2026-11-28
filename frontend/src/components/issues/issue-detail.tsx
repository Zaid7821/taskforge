"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Bell,
  BellOff,
  Download,
  Link2,
  MoreHorizontal,
  Paperclip,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Avatar, Badge, Separator } from "@/components/ui/misc";
import { Markdown } from "@/components/issues/markdown";
import { MentionTextarea } from "@/components/issues/mention-textarea";
import { Points, PriorityIcon, StatusIcon, TypeIcon } from "@/components/issues/meta";
import {
  AssigneePicker,
  LabelPicker,
  PickerMenu,
  PriorityPicker,
  SprintPicker,
  StatusPicker,
  TypePicker,
} from "@/components/issues/pickers";
import { IssueAIActions } from "@/components/ai/issue-ai-actions";
import { del, errorMessage, get, patch, post } from "@/lib/api";
import { useActivity, useDeleteIssue, useIssueSearch, useUpdateIssue } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { Activity, Comment, IssueDetail, ProjectConfig } from "@/lib/types";
import { cn, fmtDate, fromNow, isOverdue } from "@/lib/utils";
import { useUI } from "@/stores/ui";

function PropRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[6.5rem_1fr] items-center gap-2 py-0.5">
      <span className="text-xs text-muted-foreground">{label}</span>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function EditableTitle({ issue, canEdit, onSave }: { issue: IssueDetail; canEdit: boolean; onSave: (v: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(issue.summary);
  if (!editing) {
    return (
      <h1
        className={cn("rounded-md text-2xl font-semibold leading-tight tracking-tight", canEdit && "-mx-1 cursor-text px-1 hover:bg-accent/60")}
        onClick={() => { if (canEdit) { setValue(issue.summary); setEditing(true); } }}
      >
        {issue.summary}
      </h1>
    );
  }
  const commit = () => {
    setEditing(false);
    if (value.trim() && value.trim() !== issue.summary) onSave(value.trim());
  };
  return (
    <textarea
      autoFocus
      rows={2}
      maxLength={255}
      value={value}
      onChange={(e) => setValue(e.target.value.replace(/\n/g, ""))}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") { e.preventDefault(); commit(); }
        if (e.key === "Escape") setEditing(false);
      }}
      className="w-full resize-none rounded-md border border-ring bg-card px-1 text-2xl font-semibold leading-tight tracking-tight outline-none"
    />
  );
}

function Description({ issue, canEdit, onSave, saving }: { issue: IssueDetail; canEdit: boolean; onSave: (v: string | null) => void; saving: boolean }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(issue.description ?? "");
  if (editing) {
    return (
      <div className="grid gap-2">
        <textarea
          autoFocus
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="min-h-48 w-full rounded-md border border-ring bg-card p-3 font-mono text-[13px] leading-6 outline-none"
          placeholder="Describe the issue. Markdown and checklists (- [ ] item) are supported."
        />
        <div className="flex gap-2">
          <Button size="sm" loading={saving} onClick={() => { onSave(value.trim() ? value : null); setEditing(false); }}>Save</Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
        </div>
      </div>
    );
  }
  return (
    <div
      className={cn("group relative rounded-md", canEdit && "-mx-2 cursor-text px-2 py-1 hover:bg-accent/40")}
      onClick={(e) => {
        if (!canEdit || (e.target as HTMLElement).closest("a")) return;
        setValue(issue.description ?? "");
        setEditing(true);
      }}
    >
      {issue.description ? (
        <Markdown>{issue.description}</Markdown>
      ) : (
        <p className="text-sm text-muted-foreground">{canEdit ? "Add a description…" : "No description."}</p>
      )}
      {canEdit && <Pencil className="absolute right-2 top-2 size-3.5 text-muted-foreground opacity-0 group-hover:opacity-100" />}
    </div>
  );
}

function describeActivity(a: Activity): React.ReactNode {
  const field = a.field?.replace("_", " ");
  switch (a.action) {
    case "created":
      return "created the issue";
    case "commented":
      return null;
    case "attached":
      return <>attached <span className="font-medium text-foreground">{a.new_value}</span></>;
    case "transitioned":
      return <>moved from <span className="font-medium text-foreground">{a.old_value}</span> to <span className="font-medium text-foreground">{a.new_value}</span></>;
    default:
      if (a.field === "description") return "updated the description";
      if (!a.new_value) return <>cleared {field}</>;
      if (!a.old_value) return <>set {field} to <span className="font-medium text-foreground">{a.new_value}</span></>;
      return <>changed {field} from <span className="text-foreground line-through decoration-muted-foreground/60">{a.old_value}</span> to <span className="font-medium text-foreground">{a.new_value}</span></>;
  }
}

function Timeline({ issue, config, canEdit }: { issue: IssueDetail; config: ProjectConfig; canEdit: boolean }) {
  const qc = useQueryClient();
  const activity = useActivity(issue.id);
  const comments = useQuery({ queryKey: ["comments", issue.id], queryFn: () => get<Comment[]>(`/issues/${issue.id}/comments`) });
  const [body, setBody] = useState("");
  const [filter, setFilter] = useState<"all" | "comments" | "history">("all");
  const [editing, setEditing] = useState<{ id: string; body: string } | null>(null);
  const meId = qc.getQueryData<{ user: { id: string } }>(["session"])?.user.id;

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["comments", issue.id] });
    qc.invalidateQueries({ queryKey: ["activity", issue.id] });
  };
  const add = useMutation({
    mutationFn: () => post<Comment>(`/issues/${issue.id}/comments`, { body }),
    onSuccess: () => { setBody(""); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const save = useMutation({
    mutationFn: (c: { id: string; body: string }) => patch(`/comments/${c.id}`, { body: c.body }),
    onSuccess: () => { setEditing(null); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => del(`/comments/${id}`),
    onSuccess: refresh,
    onError: (e) => toast.error(errorMessage(e)),
  });

  type Entry = { kind: "comment"; at: string; c: Comment } | { kind: "activity"; at: string; a: Activity };
  const entries: Entry[] = [
    ...(filter !== "history" ? (comments.data ?? []).map((c) => ({ kind: "comment" as const, at: c.created_at, c })) : []),
    ...(filter !== "comments" ? (activity.data ?? []).filter((a) => a.action !== "commented").map((a) => ({ kind: "activity" as const, at: a.created_at, a })) : []),
  ].sort((x, y) => x.at.localeCompare(y.at));

  return (
    <section aria-label="Activity" className="mt-8">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Activity</h2>
        <div className="flex rounded-md bg-muted p-0.5 text-xs">
          {(["all", "comments", "history"] as const).map((f) => (
            <button key={f} onClick={() => setFilter(f)}
              className={cn("rounded px-2 py-0.5 capitalize text-muted-foreground", filter === f && "bg-card text-foreground shadow-xs")}>{f}</button>
          ))}
        </div>
      </div>
      <ol className="mt-4 space-y-4">
        {entries.map((e) =>
          e.kind === "activity" ? (
            <li key={`a-${e.a.id}`} className="flex items-start gap-2.5 pl-1 text-[13px] text-muted-foreground">
              <Avatar name={e.a.actor?.full_name} color={e.a.actor?.avatar_color} size={18} />
              <p>
                <span className="font-medium text-foreground">{e.a.actor?.full_name ?? "Someone"}</span> {describeActivity(e.a)}
                {e.a.via_ai && <Badge variant="primary" className="ml-1.5"><Sparkles className="size-2.5" /> via AI</Badge>}
                <span className="ml-1.5 text-xs">· {fromNow(e.a.created_at)}</span>
              </p>
            </li>
          ) : (
            <li key={`c-${e.c.id}`} className="flex gap-3">
              <Avatar name={e.c.author?.full_name} color={e.c.author?.avatar_color} size={28} />
              <div className="min-w-0 flex-1 rounded-lg border bg-card px-3 py-2">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-medium">{e.c.author?.full_name ?? "Deleted user"}</span>
                  <span className="text-muted-foreground">{fromNow(e.c.created_at)}{e.c.edited && " · edited"}</span>
                  {(e.c.author?.id === meId || config.role === "admin") && (
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <button className="ml-auto rounded p-0.5 text-muted-foreground hover:bg-accent" aria-label="Comment actions"><MoreHorizontal className="size-3.5" /></button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        {e.c.author?.id === meId && <DropdownMenuItem onSelect={() => setEditing({ id: e.c.id, body: e.c.body })}><Pencil /> Edit</DropdownMenuItem>}
                        <DropdownMenuItem onSelect={() => remove.mutate(e.c.id)} className="text-destructive"><Trash2 /> Delete</DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  )}
                </div>
                {editing?.id === e.c.id ? (
                  <div className="mt-2 grid gap-2">
                    <MentionTextarea value={editing.body} onChange={(v) => setEditing({ ...editing, body: v })} members={config.members} autoFocus
                      onSubmit={() => save.mutate(editing)} />
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => save.mutate(editing)} loading={save.isPending}>Save</Button>
                      <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                    </div>
                  </div>
                ) : (
                  <Markdown className="mt-1">{e.c.body}</Markdown>
                )}
              </div>
            </li>
          ),
        )}
      </ol>
      {canEdit && (
        <div className="mt-5 grid gap-2">
          <MentionTextarea
            value={body}
            onChange={setBody}
            members={config.members}
            placeholder="Leave a comment… Type @ to mention someone. ⌘/Ctrl+Enter to send."
            onSubmit={() => body.trim() && add.mutate()}
          />
          <div className="flex justify-end">
            <Button size="sm" disabled={!body.trim()} loading={add.isPending} onClick={() => add.mutate()}>Comment</Button>
          </div>
        </div>
      )}
    </section>
  );
}

function Attachments({ issue, canEdit }: { issue: IssueDetail; canEdit: boolean }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      try {
        await post(`/issues/${issue.id}/attachments`, form);
      } catch (e) {
        toast.error(`${file.name}: ${errorMessage(e)}`);
      }
    }
    setUploading(false);
    qc.invalidateQueries({ queryKey: ["issue", issue.id] });
    qc.invalidateQueries({ queryKey: ["activity", issue.id] });
  }

  async function remove(id: string) {
    try {
      await del(`/attachments/${id}`);
      qc.invalidateQueries({ queryKey: ["issue", issue.id] });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  if (!issue.attachments.length && !canEdit) return null;
  return (
    <section className="mt-6" aria-label="Attachments">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Attachments</h2>
        {canEdit && (
          <>
            <input ref={input} type="file" multiple hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
            <Button size="sm" variant="ghost" onClick={() => input.current?.click()} loading={uploading}><Paperclip /> Attach</Button>
          </>
        )}
      </div>
      {issue.attachments.length > 0 && (
        <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
          {issue.attachments.map((a) => (
            <li key={a.id} className="flex items-center gap-2 rounded-md border px-2.5 py-2 text-sm">
              <Paperclip className="size-3.5 text-muted-foreground" />
              <a href={`/api/v1/attachments/${a.id}/download`} className="min-w-0 flex-1 truncate hover:underline">{a.filename}</a>
              <span className="text-xs text-muted-foreground">{(a.size_bytes / 1024).toFixed(0)} KB</span>
              <a href={`/api/v1/attachments/${a.id}/download`} aria-label={`Download ${a.filename}`} className="text-muted-foreground hover:text-foreground"><Download className="size-3.5" /></a>
              {canEdit && <button onClick={() => remove(a.id)} aria-label={`Delete ${a.filename}`} className="text-muted-foreground hover:text-destructive"><Trash2 className="size-3.5" /></button>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ParentPicker({ issue, config, onChange, disabled }: { issue: IssueDetail; config: ProjectConfig; onChange: (id: string | null) => void; disabled: boolean }) {
  const kind = config.types.find((t) => t.id === issue.type_id)?.kind;
  const wantKinds = kind === "subtask" ? ["story", "task", "bug"] : ["epic"];
  const typeIds = config.types.filter((t) => wantKinds.includes(t.kind)).map((t) => t.id);
  const candidates = useIssueSearch({ projectId: issue.project_id },
    { filter: { field: "type", op: "in", value: typeIds }, limit: 100, sort: [{ field: "key", direction: "desc" }] }, !disabled && kind !== "epic");
  if (kind === "epic") return <span className="px-1.5 text-sm text-muted-foreground">—</span>;
  return (
    <PickerMenu
      disabled={disabled}
      selected={[issue.parent_id ?? "none"]}
      onSelect={(id) => onChange(id === "none" ? null : id)}
      items={[
        ...(kind === "subtask" ? [] : [{ id: "none", label: "No parent" }]),
        ...(candidates.data?.items ?? []).filter((i) => i.id !== issue.id).map((i) => ({ id: i.id, label: `${i.key} ${i.summary}` })),
      ]}
    >
      <button type="button" className="inline-flex h-7 max-w-full items-center gap-1.5 truncate rounded-md px-1.5 text-sm hover:bg-accent disabled:hover:bg-transparent">
        {issue.parent ? <span className="truncate"><span className="font-mono text-xs text-muted-foreground">{issue.parent.key}</span> {issue.parent.summary}</span> : <span className="text-muted-foreground">None</span>}
      </button>
    </PickerMenu>
  );
}

export function IssueDetailView({ issue, config }: { issue: IssueDetail; config: ProjectConfig }) {
  const { base } = useWorkspace();
  const router = useRouter();
  const qc = useQueryClient();
  const update = useUpdateIssue(issue.id, issue.project_id);
  const remove = useDeleteIssue();
  const openQuickCreate = useUI((s) => s.openQuickCreate);
  const canEdit = config.role !== "viewer" && config.project.status === "active";
  const status = config.statuses.find((s) => s.id === issue.status_id);
  const type = config.types.find((t) => t.id === issue.type_id);
  const set = (changes: Record<string, unknown>) => update.mutate(changes);
  const watch = useMutation({
    mutationFn: () => (issue.watching ? del(`/issues/${issue.id}/watch`) : post(`/issues/${issue.id}/watch`)),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["issue", issue.id] }),
  });

  return (
    <div className="mx-auto grid max-w-6xl gap-8 px-4 py-6 md:px-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
      <div className="min-w-0">
        <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <Link href={`${base}/projects/${issue.project_key}/board`} className="hover:text-foreground">{config.project.name}</Link>
          <span>/</span>
          {issue.parent && (
            <>
              <Link href={`${base}/issues/${issue.parent.key}`} className="font-mono hover:text-foreground">{issue.parent.key}</Link>
              <span>/</span>
            </>
          )}
          <span className="inline-flex items-center gap-1.5 font-mono text-foreground"><TypeIcon type={type} className="size-3.5" />{issue.key}</span>
          {issue.created_by_ai && <Badge variant="primary"><Sparkles className="size-2.5" /> AI-drafted</Badge>}
          <span className="ml-auto flex items-center gap-1">
            <Button variant="ghost" size="icon-sm" aria-label="Copy link"
              onClick={() => { navigator.clipboard.writeText(window.location.href); toast.success("Link copied"); }}>
              <Link2 />
            </Button>
            <Button variant="ghost" size="icon-sm" aria-label={issue.watching ? "Stop watching" : "Watch"} onClick={() => watch.mutate()}>
              {issue.watching ? <BellOff /> : <Bell />}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon-sm" aria-label="More actions"><MoreHorizontal /></Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem disabled={!canEdit} onSelect={() => openQuickCreate({ projectId: issue.project_id, parentId: issue.id, typeKind: type?.kind === "epic" ? "story" : "subtask", sprintId: issue.sprint_id })}>
                  <Plus /> Add child issue
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  disabled={!canEdit}
                  className="text-destructive"
                  onSelect={() => {
                    if (confirm(`Delete ${issue.key}? This cannot be undone.`)) {
                      remove.mutate(issue, { onSuccess: () => router.push(`${base}/projects/${issue.project_key}/board`) });
                    }
                  }}
                >
                  <Trash2 /> Delete issue
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </span>
        </div>
        <EditableTitle issue={issue} canEdit={canEdit} onSave={(summary) => set({ summary })} />
        <div className="mt-5">
          <Description issue={issue} canEdit={canEdit} onSave={(description) => set({ description })} saving={update.isPending} />
        </div>

        {(issue.children.length > 0 || (canEdit && type?.kind !== "subtask")) && (
          <section className="mt-8" aria-label="Sub-issues">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">
                {type?.kind === "epic" ? "Issues in this epic" : "Sub-tasks"}
                {issue.children.length > 0 && (
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    {issue.children.filter((c) => config.statuses.find((s) => s.id === c.status_id)?.category === "done").length}/{issue.children.length} done
                  </span>
                )}
              </h2>
              {canEdit && type?.kind !== "subtask" && (
                <Button size="sm" variant="ghost" onClick={() => openQuickCreate({ projectId: issue.project_id, parentId: issue.id, typeKind: type?.kind === "epic" ? "story" : "subtask", sprintId: issue.sprint_id })}>
                  <Plus /> Add
                </Button>
              )}
            </div>
            <ul className="mt-2 divide-y rounded-lg border">
              {issue.children.map((c) => {
                const st = config.statuses.find((s) => s.id === c.status_id);
                return (
                  <li key={c.id}>
                    <Link href={`${base}/issues/${c.key}`} className="flex items-center gap-2.5 px-3 py-2 text-sm hover:bg-accent/50">
                      <StatusIcon status={st} />
                      <span className="w-20 shrink-0 font-mono text-xs text-muted-foreground">{c.key}</span>
                      <span className={cn("min-w-0 flex-1 truncate", st?.category === "done" && "text-muted-foreground line-through")}>{c.summary}</span>
                      <PriorityIcon priority={config.priorities.find((p) => p.id === c.priority_id)} />
                      <Points value={c.story_points} />
                      <Avatar name={c.assignee?.full_name} color={c.assignee?.avatar_color} size={18} />
                    </Link>
                  </li>
                );
              })}
              {issue.children.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">Nothing here yet.</li>}
            </ul>
          </section>
        )}

        <Attachments issue={issue} canEdit={canEdit} />
        <Timeline issue={issue} config={config} canEdit={canEdit} />
      </div>

      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start" aria-label="Issue properties">
        <div className="rounded-xl border bg-card p-3">
          <PropRow label="Status">
            <StatusPicker statuses={config.statuses} value={issue.status_id} allowed={issue.allowed_status_ids} disabled={!canEdit} onChange={(status_id) => set({ status_id })} />
          </PropRow>
          <PropRow label="Priority">
            <PriorityPicker priorities={config.priorities} value={issue.priority_id} disabled={!canEdit} onChange={(priority_id) => set({ priority_id })} />
          </PropRow>
          <PropRow label="Assignee">
            <AssigneePicker members={config.members} value={issue.assignee?.id ?? null} disabled={!canEdit} onChange={(assignee_id) => set({ assignee_id })} />
          </PropRow>
          <PropRow label="Type">
            <TypePicker types={config.types} value={issue.type_id} disabled={!canEdit} onChange={(type_id) => set({ type_id })} />
          </PropRow>
          <PropRow label="Labels">
            <LabelPicker labels={config.labels} value={issue.labels.map((l) => l.id)} disabled={!canEdit} onChange={(label_ids) => set({ label_ids })} />
          </PropRow>
          {config.project.template === "scrum" && type?.kind !== "epic" && (
            <PropRow label="Sprint">
              <SprintPicker sprints={config.sprints} value={issue.sprint_id} disabled={!canEdit || type?.kind === "subtask"} onChange={(sprint_id) => set({ sprint_id })} />
            </PropRow>
          )}
          <PropRow label="Parent">
            <ParentPicker issue={issue} config={config} disabled={!canEdit} onChange={(parent_id) => set({ parent_id })} />
          </PropRow>
          <PropRow label="Story points">
            <input
              type="number" min={0} max={999} step={0.5} disabled={!canEdit}
              defaultValue={issue.story_points === null ? "" : Number(issue.story_points)}
              key={`sp-${issue.story_points}`}
              onBlur={(e) => {
                const v = e.target.value === "" ? null : Number(e.target.value);
                if (v !== (issue.story_points === null ? null : Number(issue.story_points))) set({ story_points: v });
              }}
              className="h-7 w-20 rounded-md border border-transparent bg-transparent px-1.5 text-sm hover:border-input focus:border-ring"
              placeholder="—"
              aria-label="Story points"
            />
          </PropRow>
          <PropRow label="Start date">
            <input type="date" disabled={!canEdit} value={issue.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value || null })}
              className="h-7 rounded-md border border-transparent bg-transparent px-1.5 text-sm hover:border-input" aria-label="Start date" />
          </PropRow>
          <PropRow label="Due date">
            <input type="date" disabled={!canEdit} value={issue.due_date ?? ""} onChange={(e) => set({ due_date: e.target.value || null })}
              className={cn("h-7 rounded-md border border-transparent bg-transparent px-1.5 text-sm hover:border-input",
                isOverdue(issue.due_date, status?.category === "done") && "font-medium text-destructive")} aria-label="Due date" />
          </PropRow>
          <Separator className="my-2" />
          <PropRow label="Reporter">
            <span className="flex items-center gap-1.5 px-1.5 text-sm">
              <Avatar name={issue.reporter?.full_name} color={issue.reporter?.avatar_color} size={18} /> {issue.reporter?.full_name ?? "—"}
            </span>
          </PropRow>
          <PropRow label="Watchers">
            <span className="flex -space-x-1 px-1.5">
              {issue.watchers.map((w) => <Avatar key={w.id} name={w.full_name} color={w.avatar_color} size={20} className="ring-2 ring-card" />)}
            </span>
          </PropRow>
          <p className="mt-2 px-1 text-[11px] text-muted-foreground">
            Created {fmtDate(issue.created_at, "MMM d, yyyy")} · Updated {fromNow(issue.updated_at)}
            {issue.resolved_at && <> · Resolved {fmtDate(issue.resolved_at, "MMM d")}</>}
          </p>
        </div>
        <IssueAIActions issue={issue} config={config} />
      </aside>
    </div>
  );
}

"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowDown, ArrowRight, ArrowUp, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Avatar, Badge, Card, CardBody, CardHeader } from "@/components/ui/misc";
import { Switch, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { StatusIcon, TypeIcon } from "@/components/issues/meta";
import { del, errorMessage, get, patch, post, put } from "@/lib/api";
import { useProjectCtx } from "@/lib/project-context";
import { useWorkspace } from "@/lib/session";
import type { IssueKind, OrgMember, ProjectRole, StatusCategory } from "@/lib/types";

function useConfigMutation<T>(fn: (v: T) => Promise<unknown>, success?: string) {
  const qc = useQueryClient();
  const { project } = useProjectCtx();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      if (success) toast.success(success);
      qc.invalidateQueries({ queryKey: ["config", project.id] });
      qc.invalidateQueries({ queryKey: ["project-key"] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["board", project.id] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

function GeneralTab() {
  const { project, isAdmin, config } = useProjectCtx();
  const { org, base } = useWorkspace();
  const router = useRouter();
  const [form, setForm] = useState({
    name: project.name, description: project.description ?? "", start_date: project.start_date ?? "", target_date: project.target_date ?? "",
    visibility: project.visibility, lead_id: project.lead?.id ?? "",
  });
  const save = useConfigMutation(() => patch(`/projects/${project.id}`, {
    ...form, description: form.description || null, start_date: form.start_date || null, target_date: form.target_date || null,
    lead_id: form.lead_id || null,
  }), "Project saved");
  const archive = useConfigMutation(() => patch(`/projects/${project.id}`, { status: project.status === "active" ? "archived" : "active" }),
    project.status === "active" ? "Project archived" : "Project restored");
  const remove = useMutation({
    mutationFn: () => del(`/projects/${project.id}`),
    onSuccess: () => { toast.success("Project deleted"); router.push(`${base}/projects`); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const disabled = !isAdmin;
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader title="Details" />
        <CardBody>
          <form className="grid max-w-xl gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined); }}>
            <Field label="Name" htmlFor="name"><Input id="name" disabled={disabled} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="Description (Markdown)" htmlFor="desc"><Textarea id="desc" disabled={disabled} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Start date" htmlFor="sd"><Input id="sd" type="date" disabled={disabled} value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /></Field>
              <Field label="Target date" htmlFor="td"><Input id="td" type="date" disabled={disabled} value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} /></Field>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Lead" htmlFor="lead">
                <select id="lead" disabled={disabled} value={form.lead_id} onChange={(e) => setForm({ ...form, lead_id: e.target.value })} className="h-8 rounded-md border border-input bg-card px-2 text-sm">
                  <option value="">No lead</option>
                  {config.members.map((m) => <option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}
                </select>
              </Field>
              <Field label="Access" htmlFor="vis">
                <select id="vis" disabled={disabled} value={form.visibility} onChange={(e) => setForm({ ...form, visibility: e.target.value as "workspace" | "private" })} className="h-8 rounded-md border border-input bg-card px-2 text-sm">
                  <option value="workspace">Everyone in workspace</option>
                  <option value="private">Private (members only)</option>
                </select>
              </Field>
            </div>
            {!disabled && <div><Button loading={save.isPending}>Save changes</Button></div>}
          </form>
        </CardBody>
      </Card>
      {isAdmin && (
        <Card className="border-destructive/30">
          <CardHeader title="Danger zone" />
          <CardBody className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => archive.mutate(undefined)} loading={archive.isPending}>
              {project.status === "active" ? "Archive project" : "Restore project"}
            </Button>
            {["owner", "admin"].includes(org.role) && (
              <Button variant="destructive" loading={remove.isPending}
                onClick={() => confirm(`Delete ${project.name} and all of its issues? This cannot be undone.`) && remove.mutate()}>
                Delete project
              </Button>
            )}
          </CardBody>
        </Card>
      )}
    </div>
  );
}

function MembersTab() {
  const { project, config, isAdmin } = useProjectCtx();
  const { org } = useWorkspace();
  const orgMembers = useQuery({ queryKey: ["org-members", org.id], queryFn: () => get<OrgMember[]>(`/orgs/${org.id}/members`), enabled: isAdmin });
  const [userId, setUserId] = useState("");
  const [role, setRole] = useState<ProjectRole>("member");
  const setMember = useConfigMutation((v: { user_id: string; role: ProjectRole }) => put(`/projects/${project.id}/members`, v), "Member saved");
  const remove = useConfigMutation((uid: string) => del(`/projects/${project.id}/members/${uid}`), "Member removed");
  const existing = new Set(config.members.map((m) => m.user.id));
  return (
    <Card>
      <CardHeader title="People with access" description={project.visibility === "workspace" ? "Workspace members have access by default; explicit roles can raise it." : "Private project: only listed members (and org admins) have access."} />
      <CardBody>
        {isAdmin && (
          <form className="mb-4 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (userId) setMember.mutate({ user_id: userId, role }); }}>
            <select value={userId} onChange={(e) => setUserId(e.target.value)} className="h-8 min-w-56 rounded-md border border-input bg-card px-2 text-sm" aria-label="Person">
              <option value="">Add or change a member…</option>
              {orgMembers.data?.map((m) => <option key={m.user.id} value={m.user.id}>{m.user.full_name} {existing.has(m.user.id) ? "(has access)" : ""}</option>)}
            </select>
            <select value={role} onChange={(e) => setRole(e.target.value as ProjectRole)} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="Role">
              <option value="admin">Admin</option><option value="member">Member</option><option value="viewer">Viewer</option>
            </select>
            <Button size="sm" disabled={!userId} loading={setMember.isPending}><Plus /> Save</Button>
          </form>
        )}
        <ul className="divide-y">
          {config.members.map((m) => (
            <li key={m.user.id} className="flex items-center gap-3 py-2">
              <Avatar name={m.user.full_name} color={m.user.avatar_color} size={28} />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{m.user.full_name}</p>
                <p className="truncate text-xs text-muted-foreground">{m.user.email}</p>
              </div>
              <Badge variant={m.role === "admin" ? "primary" : "default"} className="capitalize">{m.role}</Badge>
              {!m.explicit && <span className="text-[11px] text-muted-foreground">inherited</span>}
              {isAdmin && m.explicit && (
                <Button size="icon-sm" variant="ghost" aria-label={`Remove ${m.user.full_name}`} onClick={() => remove.mutate(m.user.id)}><Trash2 /></Button>
              )}
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}

function WorkflowTab() {
  const { project, config, isAdmin } = useProjectCtx();
  const statuses = config.statuses;
  const name = (id: string | null) => (id ? statuses.find((s) => s.id === id)?.name ?? "?" : "Any status");
  const [newStatus, setNewStatus] = useState({ name: "", category: "in_progress" as StatusCategory, color: "#3b82f6" });
  const [tr, setTr] = useState({ from_status_id: "", to_status_id: "", roles: ["admin", "member"] as ProjectRole[], require_assignee: false, require_estimate: false, require_subtasks_done: false });

  const enforce = useConfigMutation((v: boolean) => patch(`/projects/${project.id}/workflow`, { enforce_transitions: v }), "Workflow updated");
  const addStatus = useConfigMutation(() => post(`/projects/${project.id}/statuses`, newStatus), "Status added");
  const updateStatus = useConfigMutation((v: { id: string; changes: Record<string, unknown> }) => patch(`/projects/${project.id}/statuses/${v.id}`, v.changes));
  const reorder = useConfigMutation((ids: string[]) => put(`/projects/${project.id}/statuses/order`, { status_ids: ids }));
  const deleteStatus = useConfigMutation((v: { id: string; replacement?: string }) =>
    del(`/projects/${project.id}/statuses/${v.id}${v.replacement ? `?replacement_id=${v.replacement}` : ""}`), "Status deleted");
  const addTransition = useConfigMutation(() => post(`/projects/${project.id}/transitions`, {
    from_status_id: tr.from_status_id || null, to_status_id: tr.to_status_id, allowed_roles: tr.roles,
    require_assignee: tr.require_assignee, require_estimate: tr.require_estimate, require_subtasks_done: tr.require_subtasks_done,
  }), "Transition added");
  const deleteTransition = useConfigMutation((id: string) => del(`/projects/${project.id}/transitions/${id}`), "Transition removed");

  function move(idx: number, dir: -1 | 1) {
    const ids = statuses.map((s) => s.id);
    const j = idx + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[idx], ids[j]] = [ids[j], ids[idx]];
    reorder.mutate(ids);
  }

  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader title="Statuses" description="Each status is a board column. Categories drive progress, resolution and reports." />
        <CardBody>
          <ul className="divide-y rounded-lg border">
            {statuses.map((s, idx) => (
              <li key={s.id} className="flex flex-wrap items-center gap-2 px-3 py-2">
                <StatusIcon status={s} />
                <Input defaultValue={s.name} disabled={!isAdmin} className="h-7 w-40" aria-label="Status name"
                  onBlur={(e) => e.target.value !== s.name && updateStatus.mutate({ id: s.id, changes: { name: e.target.value } })} />
                <select defaultValue={s.category} disabled={!isAdmin} aria-label="Category" className="h-7 rounded-md border border-input bg-card px-1.5 text-xs"
                  onChange={(e) => updateStatus.mutate({ id: s.id, changes: { category: e.target.value } })}>
                  <option value="todo">To do</option><option value="in_progress">In progress</option><option value="done">Done</option>
                </select>
                <input type="color" defaultValue={s.color} disabled={!isAdmin} aria-label="Color" className="h-7 w-8 cursor-pointer rounded border bg-transparent"
                  onBlur={(e) => e.target.value !== s.color && updateStatus.mutate({ id: s.id, changes: { color: e.target.value } })} />
                <label className="flex items-center gap-1 text-xs text-muted-foreground">
                  WIP
                  <input type="number" min={1} defaultValue={s.wip_limit ?? ""} disabled={!isAdmin} placeholder="∞" className="h-7 w-14 rounded-md border border-input bg-card px-1.5 text-foreground"
                    onBlur={(e) => {
                      const v = e.target.value === "" ? null : Number(e.target.value);
                      if (v !== s.wip_limit) updateStatus.mutate({ id: s.id, changes: { wip_limit: v } });
                    }} />
                </label>
                {isAdmin && (
                  <span className="ml-auto flex gap-0.5">
                    <Button size="icon-sm" variant="ghost" aria-label="Move up" disabled={idx === 0} onClick={() => move(idx, -1)}><ArrowUp /></Button>
                    <Button size="icon-sm" variant="ghost" aria-label="Move down" disabled={idx === statuses.length - 1} onClick={() => move(idx, 1)}><ArrowDown /></Button>
                    <Button size="icon-sm" variant="ghost" aria-label={`Delete ${s.name}`} onClick={() => {
                      const others = statuses.filter((o) => o.id !== s.id);
                      const replacement = others.find((o) => o.category === s.category) ?? others[0];
                      if (confirm(`Delete “${s.name}”? Issues in it will move to “${replacement?.name}”.`)) deleteStatus.mutate({ id: s.id, replacement: replacement?.id });
                    }}><Trash2 /></Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
          {isAdmin && (
            <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); addStatus.mutate(undefined); setNewStatus({ ...newStatus, name: "" }); }}>
              <Input placeholder="New status name" value={newStatus.name} onChange={(e) => setNewStatus({ ...newStatus, name: e.target.value })} className="w-48" required />
              <select value={newStatus.category} onChange={(e) => setNewStatus({ ...newStatus, category: e.target.value as StatusCategory })} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="Category">
                <option value="todo">To do</option><option value="in_progress">In progress</option><option value="done">Done</option>
              </select>
              <input type="color" value={newStatus.color} onChange={(e) => setNewStatus({ ...newStatus, color: e.target.value })} className="h-8 w-9 rounded border" aria-label="Color" />
              <Button size="sm" variant="secondary"><Plus /> Add status</Button>
            </form>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Transitions & rules"
          description="When enforcement is on, the server rejects any status change not covered by a transition below — from every client, including the board and AI."
          action={
            <label className="flex items-center gap-2 text-sm">
              Enforce
              <Switch checked={config.workflow.enforce_transitions} disabled={!isAdmin} onCheckedChange={(v) => enforce.mutate(v)} aria-label="Enforce transitions" />
            </label>
          }
        />
        <CardBody>
          {config.transitions.length === 0 ? (
            <p className="text-sm text-muted-foreground">No transitions defined — issues can move freely between statuses.</p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {config.transitions.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center gap-2 px-3 py-2 text-sm">
                  <span className="font-medium">{name(t.from_status_id)}</span>
                  <ArrowRight className="size-3.5 text-muted-foreground" />
                  <span className="font-medium">{name(t.to_status_id)}</span>
                  <span className="flex gap-1">{t.allowed_roles.map((r) => <Badge key={r} className="capitalize">{r}</Badge>)}</span>
                  {t.require_assignee && <Badge variant="outline">needs assignee</Badge>}
                  {t.require_estimate && <Badge variant="outline">needs estimate</Badge>}
                  {t.require_subtasks_done && <Badge variant="outline">sub-tasks done</Badge>}
                  {isAdmin && <Button size="icon-sm" variant="ghost" className="ml-auto" aria-label="Delete transition" onClick={() => deleteTransition.mutate(t.id)}><Trash2 /></Button>}
                </li>
              ))}
            </ul>
          )}
          {isAdmin && (
            <form className="mt-3 grid gap-2 rounded-lg border p-3" onSubmit={(e) => { e.preventDefault(); addTransition.mutate(undefined); }}>
              <div className="flex flex-wrap items-center gap-2">
                <select value={tr.from_status_id} onChange={(e) => setTr({ ...tr, from_status_id: e.target.value })} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="From status">
                  <option value="">Any status</option>
                  {statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <ArrowRight className="size-4 text-muted-foreground" />
                <select required value={tr.to_status_id} onChange={(e) => setTr({ ...tr, to_status_id: e.target.value })} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="To status">
                  <option value="">To status…</option>
                  {statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>
              <div className="flex flex-wrap gap-3 text-sm">
                {(["admin", "member", "viewer"] as ProjectRole[]).map((r) => (
                  <label key={r} className="flex items-center gap-1.5 capitalize">
                    <input type="checkbox" checked={tr.roles.includes(r)} onChange={(e) => setTr({ ...tr, roles: e.target.checked ? [...tr.roles, r] : tr.roles.filter((x) => x !== r) })} /> {r}
                  </label>
                ))}
                <span className="text-muted-foreground">|</span>
                {([["require_assignee", "Require assignee"], ["require_estimate", "Require estimate"], ["require_subtasks_done", "Sub-tasks done"]] as const).map(([k, label]) => (
                  <label key={k} className="flex items-center gap-1.5">
                    <input type="checkbox" checked={tr[k]} onChange={(e) => setTr({ ...tr, [k]: e.target.checked })} /> {label}
                  </label>
                ))}
              </div>
              <div><Button size="sm" variant="secondary" loading={addTransition.isPending}><Plus /> Add transition</Button></div>
            </form>
          )}
        </CardBody>
      </Card>
    </div>
  );
}

function TypesTab() {
  const { project, config, isAdmin } = useProjectCtx();
  const [form, setForm] = useState({ name: "", kind: "task" as IssueKind, color: "#3b82f6" });
  const add = useConfigMutation(() => post(`/projects/${project.id}/types`, form), "Issue type added");
  const update = useConfigMutation((v: { id: string; name?: string; color?: string }) => patch(`/projects/${project.id}/types/${v.id}`, v));
  const remove = useConfigMutation((id: string) => del(`/projects/${project.id}/types/${id}`), "Issue type removed");
  return (
    <Card>
      <CardHeader title="Issue types" description="Each type maps to a kind (epic, story, task, bug, subtask) that drives hierarchy rules." />
      <CardBody>
        <ul className="divide-y rounded-lg border">
          {config.types.map((t) => (
            <li key={t.id} className="flex items-center gap-2 px-3 py-2">
              <TypeIcon type={t} />
              <Input defaultValue={t.name} disabled={!isAdmin} className="h-7 w-44" aria-label="Type name"
                onBlur={(e) => e.target.value !== t.name && update.mutate({ id: t.id, name: e.target.value })} />
              <Badge variant="outline" className="capitalize">{t.kind}</Badge>
              <input type="color" defaultValue={t.color} disabled={!isAdmin} className="h-7 w-8 rounded border" aria-label="Color"
                onBlur={(e) => e.target.value !== t.color && update.mutate({ id: t.id, color: e.target.value })} />
              {isAdmin && <Button size="icon-sm" variant="ghost" className="ml-auto" aria-label={`Delete ${t.name}`} onClick={() => remove.mutate(t.id)}><Trash2 /></Button>}
            </li>
          ))}
        </ul>
        {isAdmin && (
          <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(undefined); setForm({ ...form, name: "" }); }}>
            <Input placeholder="Type name (e.g. Spike)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-48" required />
            <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as IssueKind })} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="Kind">
              {["epic", "story", "task", "bug", "subtask"].map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
            <input type="color" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} className="h-8 w-9 rounded border" aria-label="Color" />
            <Button size="sm" variant="secondary"><Plus /> Add type</Button>
          </form>
        )}
      </CardBody>
    </Card>
  );
}

export default function ProjectSettingsPage() {
  const { isAdmin } = useProjectCtx();
  return (
    <div className="mx-auto max-w-4xl p-4 md:p-6">
      {!isAdmin && <p className="mb-4 rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">Only project admins can change these settings.</p>}
      <Tabs defaultValue="general">
        <TabsList>
          <TabsTrigger value="general">General</TabsTrigger>
          <TabsTrigger value="members">Members</TabsTrigger>
          <TabsTrigger value="workflow">Workflow</TabsTrigger>
          <TabsTrigger value="types">Issue types</TabsTrigger>
        </TabsList>
        <div className="mt-4">
          <TabsContent value="general"><GeneralTab /></TabsContent>
          <TabsContent value="members"><MembersTab /></TabsContent>
          <TabsContent value="workflow"><WorkflowTab /></TabsContent>
          <TabsContent value="types"><TypesTab /></TabsContent>
        </div>
      </Tabs>
    </div>
  );
}

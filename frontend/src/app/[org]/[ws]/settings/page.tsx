"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Copy, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Avatar, Badge, Card, CardBody, CardHeader } from "@/components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { del, errorMessage, get, patch, post, put } from "@/lib/api";
import { useSession, useWorkspace } from "@/lib/session";
import type { Invitation, Label, OrgMember, OrgRole, WorkspaceMember, WorkspaceRole } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

const onErr = (e: unknown) => toast.error(errorMessage(e));

function ProfileTab() {
  const session = useSession();
  const qc = useQueryClient();
  const user = session.data?.user;
  const [name, setName] = useState(user?.full_name ?? "");
  const [color, setColor] = useState(user?.avatar_color ?? "#6366f1");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const save = useMutation({
    mutationFn: () => patch("/auth/me", { full_name: name, avatar_color: color }),
    onSuccess: () => { toast.success("Profile saved"); qc.invalidateQueries({ queryKey: ["session"] }); },
    onError: onErr,
  });
  const change = useMutation({
    mutationFn: () => post("/auth/change-password", pw),
    onSuccess: () => { toast.success("Password changed. Other sessions were signed out."); setPw({ current_password: "", new_password: "" }); },
    onError: onErr,
  });
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader title="Profile" />
        <CardBody>
          <form className="grid max-w-md gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <div className="flex items-center gap-3"><Avatar name={name} color={color} size={44} /><input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-8 w-10 rounded border" aria-label="Avatar color" /></div>
            <Field label="Full name" htmlFor="pf-name"><Input id="pf-name" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            <Field label="Email" htmlFor="pf-email"><Input id="pf-email" value={user?.email ?? ""} disabled /></Field>
            <div><Button loading={save.isPending}>Save</Button></div>
          </form>
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Password" description="Changing your password signs out every other session." />
        <CardBody>
          <form className="grid max-w-md gap-3" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
            <Field label="Current password" htmlFor="pw-cur"><Input id="pw-cur" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
            <Field label="New password" htmlFor="pw-new" hint="At least 10 characters, mixing letters with numbers or symbols."><Input id="pw-new" type="password" autoComplete="new-password" minLength={10} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required /></Field>
            <div><Button loading={change.isPending}>Change password</Button></div>
          </form>
        </CardBody>
      </Card>
    </div>
  );
}

function WorkspaceTab() {
  const { ws, org } = useWorkspace();
  const qc = useQueryClient();
  const [name, setName] = useState(ws.name);
  const [description, setDescription] = useState(ws.description ?? "");
  const [orgName, setOrgName] = useState(org.name);
  const isOrgAdmin = ["owner", "admin"].includes(org.role);
  const save = useMutation({
    mutationFn: () => patch(`/workspaces/${ws.id}`, { name, description }),
    onSuccess: () => { toast.success("Workspace saved"); qc.invalidateQueries({ queryKey: ["workspace"] }); qc.invalidateQueries({ queryKey: ["workspaces"] }); },
    onError: onErr,
  });
  const saveOrg = useMutation({
    mutationFn: () => patch(`/orgs/${org.id}`, { name: orgName }),
    onSuccess: () => { toast.success("Organization saved"); qc.invalidateQueries({ queryKey: ["session"] }); },
    onError: onErr,
  });
  const [newWs, setNewWs] = useState("");
  const createWs = useMutation({
    mutationFn: () => post(`/orgs/${org.id}/workspaces`, { name: newWs }),
    onSuccess: () => { toast.success("Workspace created"); setNewWs(""); qc.invalidateQueries({ queryKey: ["workspaces"] }); },
    onError: onErr,
  });
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader title="Workspace" />
        <CardBody>
          <form className="grid max-w-md gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <Field label="Name" htmlFor="ws-name"><Input id="ws-name" value={name} disabled={ws.role !== "admin"} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Description" htmlFor="ws-desc"><Textarea id="ws-desc" value={description} disabled={ws.role !== "admin"} onChange={(e) => setDescription(e.target.value)} /></Field>
            {ws.role === "admin" && <div><Button loading={save.isPending}>Save</Button></div>}
          </form>
        </CardBody>
      </Card>
      {isOrgAdmin && (
        <Card>
          <CardHeader title="Organization" description={`Slug: ${org.slug}`} />
          <CardBody className="grid gap-4">
            <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); saveOrg.mutate(); }}>
              <Input value={orgName} onChange={(e) => setOrgName(e.target.value)} aria-label="Organization name" />
              <Button loading={saveOrg.isPending}>Rename</Button>
            </form>
            <form className="flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); createWs.mutate(); }}>
              <Input value={newWs} onChange={(e) => setNewWs(e.target.value)} placeholder="New workspace name" minLength={2} required aria-label="New workspace name" />
              <Button variant="secondary" loading={createWs.isPending}><Plus /> Add workspace</Button>
            </form>
          </CardBody>
        </Card>
      )}
    </div>
  );
}

function MembersTab() {
  const { ws, org } = useWorkspace();
  const qc = useQueryClient();
  const session = useSession();
  const isOrgAdmin = ["owner", "admin"].includes(org.role);
  const orgMembers = useQuery({ queryKey: ["org-members", org.id], queryFn: () => get<OrgMember[]>(`/orgs/${org.id}/members`) });
  const wsMembers = useQuery({ queryKey: ["ws-members", ws.id], queryFn: () => get<WorkspaceMember[]>(`/workspaces/${ws.id}/members`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["org-members"] }); qc.invalidateQueries({ queryKey: ["ws-members"] }); };
  const setOrgRole = useMutation({ mutationFn: (v: { user: string; role: OrgRole }) => patch(`/orgs/${org.id}/members/${v.user}`, { role: v.role }), onSuccess: refresh, onError: onErr });
  const setWsRole = useMutation({ mutationFn: (v: { user: string; role: WorkspaceRole }) => put(`/workspaces/${ws.id}/members`, { user_id: v.user, role: v.role }), onSuccess: refresh, onError: onErr });
  const removeOrg = useMutation({ mutationFn: (user: string) => del(`/orgs/${org.id}/members/${user}`), onSuccess: refresh, onError: onErr });
  const wsRole = new Map(wsMembers.data?.map((m) => [m.user.id, m.role]));
  return (
    <Card>
      <CardHeader title="Members" description="Organization role controls administration; workspace role controls access to this workspace." />
      <CardBody>
        <div className="hidden grid-cols-[1fr_9rem_9rem_2rem] gap-3 border-b pb-2 text-xs font-medium text-muted-foreground md:grid">
          <span>Person</span><span>Organization role</span><span>Workspace access</span><span />
        </div>
        <ul className="divide-y">
          {orgMembers.data?.map((m) => {
            const me = m.user.id === session.data?.user.id;
            return (
              <li key={m.user.id} className="grid grid-cols-1 items-center gap-2 py-2.5 md:grid-cols-[1fr_9rem_9rem_2rem] md:gap-3">
                <div className="flex items-center gap-2.5">
                  <Avatar name={m.user.full_name} color={m.user.avatar_color} size={28} />
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{m.user.full_name} {me && <span className="text-xs text-muted-foreground">(you)</span>}</p>
                    <p className="truncate text-xs text-muted-foreground">{m.user.email} · joined {fmtDate(m.created_at, "MMM yyyy")}</p>
                  </div>
                </div>
                <select disabled={!isOrgAdmin || me} value={m.role} onChange={(e) => setOrgRole.mutate({ user: m.user.id, role: e.target.value as OrgRole })}
                  className="h-7 rounded-md border border-input bg-card px-2 text-xs capitalize" aria-label={`Organization role for ${m.user.full_name}`}>
                  {["owner", "admin", "member", "guest"].map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
                <select disabled={ws.role !== "admin"} value={wsRole.get(m.user.id) ?? ""} onChange={(e) => setWsRole.mutate({ user: m.user.id, role: e.target.value as WorkspaceRole })}
                  className="h-7 rounded-md border border-input bg-card px-2 text-xs" aria-label={`Workspace access for ${m.user.full_name}`}>
                  <option value="" disabled>No access</option>
                  <option value="admin">Admin</option><option value="member">Member</option><option value="viewer">Viewer</option>
                </select>
                {isOrgAdmin && !me ? (
                  <Button size="icon-sm" variant="ghost" aria-label={`Remove ${m.user.full_name}`} onClick={() => confirm(`Remove ${m.user.full_name} from ${org.name}?`) && removeOrg.mutate(m.user.id)}><Trash2 /></Button>
                ) : <span />}
              </li>
            );
          })}
        </ul>
      </CardBody>
    </Card>
  );
}

function InvitationsTab() {
  const { ws, org } = useWorkspace();
  const qc = useQueryClient();
  const isOrgAdmin = ["owner", "admin"].includes(org.role);
  const invites = useQuery({ queryKey: ["invites", org.id], queryFn: () => get<Invitation[]>(`/orgs/${org.id}/invitations`), enabled: isOrgAdmin });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<OrgRole>("member");
  const [link, setLink] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => post<Invitation>(`/orgs/${org.id}/invitations`, { email, role, workspace_id: ws.id }),
    onSuccess: (inv) => { setLink(`${window.location.origin}${inv.accept_path}`); setEmail(""); qc.invalidateQueries({ queryKey: ["invites"] }); },
    onError: onErr,
  });
  const revoke = useMutation({ mutationFn: (id: string) => del(`/invitations/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["invites"] }), onError: onErr });
  if (!isOrgAdmin) return <p className="text-sm text-muted-foreground">Only organization admins can invite people.</p>;
  return (
    <Card>
      <CardHeader title="Invite people" description="Each invite is a single-use link valid for 7 days. It’s shown once — share it directly." />
      <CardBody className="grid gap-4">
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
          <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com" className="w-64" aria-label="Email" />
          <select value={role} onChange={(e) => setRole(e.target.value as OrgRole)} className="h-8 rounded-md border border-input bg-card px-2 text-sm" aria-label="Role">
            <option value="member">Member</option><option value="admin">Admin</option><option value="guest">Guest</option>
            {org.role === "owner" && <option value="owner">Owner</option>}
          </select>
          <Button loading={create.isPending}><Plus /> Create invite</Button>
        </form>
        {link && (
          <div className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 p-2">
            <code className="min-w-0 flex-1 truncate text-xs">{link}</code>
            <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard.writeText(link); toast.success("Copied"); }}><Copy /> Copy</Button>
          </div>
        )}
        <ul className="divide-y rounded-lg border">
          {invites.data?.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">No pending invitations.</li>}
          {invites.data?.map((i) => (
            <li key={i.id} className="flex items-center gap-3 px-3 py-2 text-sm">
              <span className="flex-1 truncate">{i.email}</span>
              <Badge className="capitalize">{i.role}</Badge>
              <span className="text-xs text-muted-foreground">expires {fmtDate(i.expires_at)}</span>
              <Button size="icon-sm" variant="ghost" aria-label={`Revoke invite for ${i.email}`} onClick={() => revoke.mutate(i.id)}><Trash2 /></Button>
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}

function LabelsTab() {
  const { ws } = useWorkspace();
  const qc = useQueryClient();
  const labels = useQuery({ queryKey: ["labels", ws.id], queryFn: () => get<Label[]>(`/workspaces/${ws.id}/labels`) });
  const [name, setName] = useState("");
  const [color, setColor] = useState("#64748b");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["labels"] }); qc.invalidateQueries({ queryKey: ["config"] }); };
  const create = useMutation({ mutationFn: () => post(`/workspaces/${ws.id}/labels`, { name, color }), onSuccess: () => { setName(""); refresh(); }, onError: onErr });
  const remove = useMutation({ mutationFn: (id: string) => del(`/labels/${id}`), onSuccess: refresh, onError: onErr });
  return (
    <Card>
      <CardHeader title="Labels" description="Shared by every project in this workspace." />
      <CardBody>
        {ws.role !== "viewer" && (
          <form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Label name" required className="w-48" aria-label="Label name" />
            <input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-8 w-10 rounded border" aria-label="Label color" />
            <Button variant="secondary" loading={create.isPending}><Plus /> Add</Button>
          </form>
        )}
        <div className="flex flex-wrap gap-2">
          {labels.data?.map((l) => (
            <span key={l.id} className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm">
              <span className="size-2 rounded-full" style={{ background: l.color }} />{l.name}
              {ws.role === "admin" && <button onClick={() => remove.mutate(l.id)} aria-label={`Delete label ${l.name}`} className="text-muted-foreground hover:text-destructive"><Trash2 className="size-3" /></button>}
            </span>
          ))}
        </div>
      </CardBody>
    </Card>
  );
}

function SettingsInner() {
  const params = useSearchParams();
  return (
    <div className="mx-auto max-w-4xl p-4 md:p-6">
      <h1 className="mb-4 text-xl font-semibold tracking-tight">Settings</h1>
      <Tabs defaultValue={params.get("tab") ?? "workspace"}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="workspace">Workspace</TabsTrigger>
          <TabsTrigger value="members">Members</TabsTrigger>
          <TabsTrigger value="invites">Invitations</TabsTrigger>
          <TabsTrigger value="labels">Labels</TabsTrigger>
          <TabsTrigger value="profile">Profile</TabsTrigger>
        </TabsList>
        <div className="mt-4">
          <TabsContent value="workspace"><WorkspaceTab /></TabsContent>
          <TabsContent value="members"><MembersTab /></TabsContent>
          <TabsContent value="invites"><InvitationsTab /></TabsContent>
          <TabsContent value="labels"><LabelsTab /></TabsContent>
          <TabsContent value="profile"><ProfileTab /></TabsContent>
        </div>
      </Tabs>
    </div>
  );
}

export default function SettingsPage() {
  return <Suspense><SettingsInner /></Suspense>;
}

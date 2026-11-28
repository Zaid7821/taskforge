"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plus, Trash2, UserPlus, Users, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Avatar, Card, CardBody, EmptyState } from "@/components/ui/misc";
import { PickerMenu } from "@/components/issues/pickers";
import { del, errorMessage, get, post } from "@/lib/api";
import { useWorkspace } from "@/lib/session";
import type { Team, WorkspaceMember } from "@/lib/types";

export default function TeamsPage() {
  const { ws } = useWorkspace();
  const qc = useQueryClient();
  const teams = useQuery({ queryKey: ["teams", ws.id], queryFn: () => get<Team[]>(`/workspaces/${ws.id}/teams`) });
  const members = useQuery({ queryKey: ["ws-members", ws.id], queryFn: () => get<WorkspaceMember[]>(`/workspaces/${ws.id}/members`) });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: "", description: "", color: "#0ea5e9" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["teams", ws.id] });
  const onErr = (e: unknown) => toast.error(errorMessage(e));
  const create = useMutation({ mutationFn: () => post(`/workspaces/${ws.id}/teams`, form), onSuccess: () => { setOpen(false); setForm({ name: "", description: "", color: "#0ea5e9" }); refresh(); }, onError: onErr });
  const addMember = useMutation({ mutationFn: (v: { team: string; user: string }) => post(`/teams/${v.team}/members`, { user_id: v.user }), onSuccess: refresh, onError: onErr });
  const removeMember = useMutation({ mutationFn: (v: { team: string; user: string }) => del(`/teams/${v.team}/members/${v.user}`), onSuccess: refresh, onError: onErr });
  const remove = useMutation({ mutationFn: (id: string) => del(`/teams/${id}`), onSuccess: refresh, onError: onErr });
  const canEdit = ws.role !== "viewer";

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 md:p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Teams</h1>
          <p className="text-sm text-muted-foreground">Group people who work together. Teams can own projects.</p>
        </div>
        {canEdit && <Button onClick={() => setOpen(true)}><Plus /> New team</Button>}
      </div>
      {teams.data?.length === 0 && <EmptyState icon={<Users />} title="No teams yet" description="Create a team for each group that plans work together." />}
      <div className="grid gap-4 md:grid-cols-2">
        {teams.data?.map((t) => (
          <Card key={t.id}>
            <CardBody>
              <div className="flex items-start gap-3">
                <span className="mt-0.5 flex size-8 items-center justify-center rounded-lg text-xs font-bold text-white" style={{ background: t.color }}>{t.name.slice(0, 2).toUpperCase()}</span>
                <div className="min-w-0 flex-1">
                  <h2 className="font-medium">{t.name}</h2>
                  {t.description && <p className="text-sm text-muted-foreground">{t.description}</p>}
                </div>
                {ws.role === "admin" && <Button size="icon-sm" variant="ghost" aria-label={`Delete ${t.name}`} onClick={() => confirm(`Delete team ${t.name}?`) && remove.mutate(t.id)}><Trash2 /></Button>}
              </div>
              <ul className="mt-4 space-y-1.5">
                {t.members.map((m) => (
                  <li key={m.id} className="group flex items-center gap-2 text-sm">
                    <Avatar name={m.full_name} color={m.avatar_color} size={22} />
                    <span className="flex-1">{m.full_name}</span>
                    {canEdit && <button className="text-muted-foreground opacity-0 hover:text-destructive group-hover:opacity-100" aria-label={`Remove ${m.full_name}`} onClick={() => removeMember.mutate({ team: t.id, user: m.id })}><X className="size-3.5" /></button>}
                  </li>
                ))}
              </ul>
              {canEdit && (
                <PickerMenu
                  selected={t.members.map((m) => m.id)}
                  onSelect={(uid) => !t.members.some((m) => m.id === uid) && addMember.mutate({ team: t.id, user: uid })}
                  items={(members.data ?? []).map((m) => ({ id: m.user.id, label: m.user.full_name, icon: <Avatar name={m.user.full_name} color={m.user.avatar_color} size={16} /> }))}
                >
                  <Button size="sm" variant="ghost" className="mt-2"><UserPlus /> Add member</Button>
                </PickerMenu>
              )}
            </CardBody>
          </Card>
        ))}
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader title="New team" />
          <form onSubmit={(e) => { e.preventDefault(); create.mutate(); }} className="grid gap-3">
            <Field label="Name" htmlFor="t-name"><Input id="t-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoFocus /></Field>
            <Field label="Description" htmlFor="t-desc"><Textarea id="t-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            <Field label="Color" htmlFor="t-color"><input id="t-color" type="color" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} className="h-8 w-12 rounded border" /></Field>
            <DialogFooter><Button loading={create.isPending}>Create team</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

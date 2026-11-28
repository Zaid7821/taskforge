"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plus, Target, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Avatar, Badge, Card, CardBody, EmptyState, Progress } from "@/components/ui/misc";
import { del, errorMessage, get, patch, post } from "@/lib/api";
import { useProjects } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { UserBrief } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

interface GoalRow {
  goal: { id: string; title: string; description: string | null; status: string; target_date: string | null; owner: UserBrief | null };
  progress: number;
  projects: { id: string; key: string; name: string; color: string; percent: number }[];
}

const STATUS: Record<string, { label: string; variant: "default" | "primary" | "success" | "destructive" }> = {
  planned: { label: "Planned", variant: "default" },
  in_progress: { label: "In progress", variant: "primary" },
  achieved: { label: "Achieved", variant: "success" },
  missed: { label: "Missed", variant: "destructive" },
};

export default function GoalsPage() {
  const { ws, base } = useWorkspace();
  const qc = useQueryClient();
  const goals = useQuery({ queryKey: ["goals", ws.id], queryFn: () => get<GoalRow[]>(`/workspaces/${ws.id}/goals`) });
  const projects = useProjects(ws.id);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ title: "", description: "", target_date: "", project_ids: [] as string[] });
  const refresh = () => qc.invalidateQueries({ queryKey: ["goals", ws.id] });
  const create = useMutation({
    mutationFn: () => post(`/workspaces/${ws.id}/goals`, { ...form, target_date: form.target_date || null, description: form.description || null }),
    onSuccess: () => { setOpen(false); setForm({ title: "", description: "", target_date: "", project_ids: [] }); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const setStatus = useMutation({ mutationFn: (v: { id: string; status: string }) => patch(`/goals/${v.id}`, { status: v.status }), onSuccess: refresh });
  const remove = useMutation({ mutationFn: (id: string) => del(`/goals/${id}`), onSuccess: refresh });
  const canEdit = ws.role !== "viewer";

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 md:p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Goals</h1>
          <p className="text-sm text-muted-foreground">Outcomes that projects ladder up to. Progress rolls up from linked projects.</p>
        </div>
        {canEdit && <Button onClick={() => setOpen(true)}><Plus /> New goal</Button>}
      </div>
      {goals.data?.length === 0 && <EmptyState icon={<Target />} title="No goals yet" description="Set a goal and link the projects that deliver it." />}
      <div className="space-y-3">
        {goals.data?.map(({ goal, progress, projects: linked }) => (
          <Card key={goal.id}>
            <CardBody>
              <div className="flex flex-wrap items-start gap-3">
                <Target className="mt-0.5 size-5 text-primary" />
                <div className="min-w-0 flex-1">
                  <h2 className="font-medium">{goal.title}</h2>
                  {goal.description && <p className="text-sm text-muted-foreground">{goal.description}</p>}
                  <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                    {goal.owner && <><Avatar name={goal.owner.full_name} color={goal.owner.avatar_color} size={16} /> {goal.owner.full_name}</>}
                    {goal.target_date && <span>· Target {fmtDate(goal.target_date, "MMM d, yyyy")}</span>}
                  </div>
                </div>
                {canEdit ? (
                  <select value={goal.status} onChange={(e) => setStatus.mutate({ id: goal.id, status: e.target.value })} className="h-7 rounded-md border border-input bg-card px-2 text-xs" aria-label="Goal status">
                    {Object.entries(STATUS).map(([v, s]) => <option key={v} value={v}>{s.label}</option>)}
                  </select>
                ) : <Badge variant={STATUS[goal.status].variant}>{STATUS[goal.status].label}</Badge>}
                {canEdit && <Button size="icon-sm" variant="ghost" aria-label="Delete goal" onClick={() => confirm("Delete this goal?") && remove.mutate(goal.id)}><Trash2 /></Button>}
              </div>
              <div className="mt-3 flex items-center gap-2">
                <Progress value={progress} />
                <span className="w-10 text-right text-xs tabular-nums text-muted-foreground">{Math.round(progress)}%</span>
              </div>
              {linked.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {linked.map((p) => (
                    <Link key={p.id} href={`${base}/projects/${p.key}/overview`} className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs hover:bg-accent">
                      <span className="size-2 rounded-sm" style={{ background: p.color }} />{p.name}<span className="text-muted-foreground">{Math.round(p.percent)}%</span>
                    </Link>
                  ))}
                </div>
              )}
            </CardBody>
          </Card>
        ))}
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader title="New goal" />
          <form onSubmit={(e) => { e.preventDefault(); create.mutate(); }} className="grid gap-3">
            <Field label="Title" htmlFor="g-title"><Input id="g-title" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} autoFocus /></Field>
            <Field label="Description" htmlFor="g-desc"><Textarea id="g-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            <Field label="Target date" htmlFor="g-date"><Input id="g-date" type="date" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} /></Field>
            <fieldset className="grid gap-1.5">
              <legend className="mb-1 text-xs font-medium text-muted-foreground">Linked projects</legend>
              {projects.data?.map((p) => (
                <label key={p.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={form.project_ids.includes(p.id)}
                    onChange={(e) => setForm({ ...form, project_ids: e.target.checked ? [...form.project_ids, p.id] : form.project_ids.filter((x) => x !== p.id) })} />
                  {p.name}
                </label>
              ))}
            </fieldset>
            <DialogFooter><Button loading={create.isPending}>Create goal</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

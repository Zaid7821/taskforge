"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { errorMessage, patch, post } from "@/lib/api";
import { useInvalidateProject } from "@/lib/hooks";
import type { Sprint } from "@/lib/types";

function isoToday(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toISOString().slice(0, 10);
}

export function StartSprintDialog({ sprint, open, onOpenChange }: { sprint: Sprint; open: boolean; onOpenChange: (o: boolean) => void }) {
  const invalidate = useInvalidateProject();
  const [goal, setGoal] = useState(sprint.goal ?? "");
  const [start, setStart] = useState(sprint.start_date ?? isoToday());
  const [end, setEnd] = useState(sprint.end_date ?? isoToday(14));
  const m = useMutation({
    mutationFn: () => post(`/sprints/${sprint.id}/start`, { goal, start_date: start, end_date: end }),
    onSuccess: () => {
      toast.success(`${sprint.name} started`);
      invalidate(sprint.project_id);
      onOpenChange(false);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader
          title={`Start ${sprint.name}`}
          description={`${sprint.issue_count} issues · ${sprint.points} story points will be committed.`}
        />
        <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="grid gap-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start date" htmlFor="s-start"><Input id="s-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} required /></Field>
            <Field label="End date" htmlFor="s-end"><Input id="s-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} required /></Field>
          </div>
          <Field label="Sprint goal" htmlFor="s-goal">
            <Textarea id="s-goal" value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="What should this sprint achieve?" />
          </Field>
          {sprint.issue_count === 0 && <p className="text-sm text-warning">This sprint has no issues yet.</p>}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={m.isPending}>Start sprint</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function CompleteSprintDialog({ sprint, planned, open, onOpenChange }: {
  sprint: Sprint; planned: Sprint[]; open: boolean; onOpenChange: (o: boolean) => void;
}) {
  const invalidate = useInvalidateProject();
  const [moveTo, setMoveTo] = useState<string>(planned[0]?.id ?? "backlog");
  const open_ = sprint.issue_count - sprint.done_count;
  const m = useMutation({
    mutationFn: () => post<{ completed_issues: number; carried_over: number }>(`/sprints/${sprint.id}/complete`, { move_to: moveTo }),
    onSuccess: (r) => {
      toast.success(`${sprint.name} completed: ${r.completed_issues} done, ${r.carried_over} carried over`);
      invalidate(sprint.project_id);
      onOpenChange(false);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader title={`Complete ${sprint.name}`} />
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg border p-3">
            <div className="text-2xl font-semibold">{sprint.done_count}</div>
            <div className="text-xs text-muted-foreground">completed issues · {sprint.done_points} pts</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-2xl font-semibold">{open_}</div>
            <div className="text-xs text-muted-foreground">open issues · {sprint.points - sprint.done_points} pts</div>
          </div>
        </div>
        {open_ > 0 && (
          <Field label="Move open issues to" htmlFor="move-to" className="mt-4">
            <select id="move-to" value={moveTo} onChange={(e) => setMoveTo(e.target.value)} className="h-8 rounded-md border border-input bg-card px-2 text-sm">
              {planned.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              <option value="backlog">Backlog</option>
            </select>
          </Field>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button onClick={() => m.mutate()} loading={m.isPending}>Complete sprint</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function EditSprintDialog({ sprint, open, onOpenChange }: { sprint: Sprint; open: boolean; onOpenChange: (o: boolean) => void }) {
  const invalidate = useInvalidateProject();
  const [name, setName] = useState(sprint.name);
  const [goal, setGoal] = useState(sprint.goal ?? "");
  const [start, setStart] = useState(sprint.start_date ?? "");
  const [end, setEnd] = useState(sprint.end_date ?? "");
  const m = useMutation({
    mutationFn: () => patch(`/sprints/${sprint.id}`, { name, goal: goal || null, start_date: start || null, end_date: end || null }),
    onSuccess: () => { invalidate(sprint.project_id); onOpenChange(false); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader title="Edit sprint" />
        <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="grid gap-3">
          <Field label="Name" htmlFor="e-name"><Input id="e-name" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start" htmlFor="e-start"><Input id="e-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
            <Field label="End" htmlFor="e-end"><Input id="e-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
          </div>
          <Field label="Goal" htmlFor="e-goal"><Textarea id="e-goal" value={goal} onChange={(e) => setGoal(e.target.value)} /></Field>
          <DialogFooter><Button type="submit" loading={m.isPending}>Save</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

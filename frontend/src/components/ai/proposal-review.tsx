"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, ShieldCheck, Sparkles, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/misc";
import { errorMessage, post } from "@/lib/api";
import { useInvalidateProject } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { AIProposal, DraftIssue, SprintBrief } from "@/lib/types";
import { cn } from "@/lib/utils";

const KINDS = ["story", "task", "bug"] as const;
const PRIORITIES = ["urgent", "high", "medium", "low"] as const;

/**
 * Human-in-the-loop review of an AI proposal. Nothing is written until "Create" is pressed;
 * the edited payload is re-validated and permission-checked by the server.
 */
export function ProposalReview({ proposal, sprints, onDone }: { proposal: AIProposal; sprints?: SprintBrief[]; onDone?: () => void }) {
  const { base } = useWorkspace();
  const invalidate = useInvalidateProject();
  const [items, setItems] = useState<(DraftIssue & { include: boolean })[]>(
    (proposal.payload.items ?? []).map((i) => ({ ...i, include: true })),
  );
  const [epic, setEpic] = useState(proposal.payload.epic ?? null);
  const [includeEpic, setIncludeEpic] = useState(!!proposal.payload.epic);
  const [criteria, setCriteria] = useState<string[]>(proposal.payload.criteria ?? []);
  const [sprintId, setSprintId] = useState<string>("");
  const [result, setResult] = useState<string[] | null>(proposal.result?.issue_keys ?? null);

  const apply = useMutation({
    mutationFn: () => {
      const payload =
        proposal.kind === "acceptance_criteria"
          ? { criteria: criteria.filter((c) => c.trim()) }
          : {
              ...(proposal.kind === "generate_tasks" ? { epic: includeEpic ? epic : null } : {}),
              items: items.filter((i) => i.include).map((i) => ({
                summary: i.summary, description: i.description, kind: i.kind, priority: i.priority,
                story_points: i.story_points, acceptance_criteria: i.acceptance_criteria,
              })),
            };
      return post<AIProposal>(`/ai/proposals/${proposal.id}/apply`, { payload, sprint_id: sprintId || null });
    },
    onSuccess: (p) => {
      setResult(p.result?.issue_keys ?? []);
      invalidate(proposal.project_id);
      toast.success(proposal.kind === "acceptance_criteria" ? "Acceptance criteria added" : `Created ${p.result?.issue_keys.length} issues`);
      onDone?.();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const reject = useMutation({
    mutationFn: () => post(`/ai/proposals/${proposal.id}/reject`),
    onSuccess: () => { toast("Proposal discarded"); onDone?.(); },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (result) {
    return (
      <div className="rounded-lg border border-success/40 bg-success/5 p-3 text-sm">
        <p className="flex items-center gap-1.5 font-medium"><Check className="size-4 text-success" /> Applied</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {result.map((k) => <Link key={k} href={`${base}/issues/${k}`} className="rounded border px-1.5 py-0.5 font-mono text-xs hover:bg-accent">{k}</Link>)}
        </div>
      </div>
    );
  }
  const update = (idx: number, patch: Partial<DraftIssue & { include: boolean }>) =>
    setItems((xs) => xs.map((x, i) => (i === idx ? { ...x, ...patch } : x)));
  const count = items.filter((i) => i.include).length + (includeEpic ? 1 : 0);

  return (
    <div className="grid gap-3">
      <p className="flex items-start gap-2 rounded-md bg-primary/8 px-3 py-2 text-xs text-muted-foreground">
        <ShieldCheck className="mt-0.5 size-3.5 shrink-0 text-primary" />
        Review and edit the draft. Nothing is created until you confirm — changes are recorded as AI-assisted in the activity log.
      </p>
      {proposal.kind === "acceptance_criteria" ? (
        <ul className="grid gap-1.5">
          {criteria.map((c, i) => (
            <li key={i} className="flex gap-1.5">
              <Input value={c} onChange={(e) => setCriteria(criteria.map((x, j) => (j === i ? e.target.value : x)))} aria-label={`Criterion ${i + 1}`} />
              <Button size="icon-sm" variant="ghost" aria-label="Remove criterion" onClick={() => setCriteria(criteria.filter((_, j) => j !== i))}><Trash2 /></Button>
            </li>
          ))}
        </ul>
      ) : (
        <>
          {epic && (
            <label className={cn("flex items-start gap-2 rounded-lg border p-2.5", !includeEpic && "opacity-50")}>
              <input type="checkbox" checked={includeEpic} onChange={(e) => setIncludeEpic(e.target.checked)} className="mt-1" />
              <div className="min-w-0 flex-1">
                <Badge className="mb-1 bg-violet-500/12 text-violet-600 dark:text-violet-300">Epic</Badge>
                <Input value={epic.summary} onChange={(e) => setEpic({ ...epic, summary: e.target.value })} aria-label="Epic title" />
              </div>
            </label>
          )}
          <ul className="grid gap-2">
            {items.map((it, idx) => (
              <li key={idx} className={cn("rounded-lg border p-2.5", !it.include && "opacity-50")}>
                <div className="flex items-start gap-2">
                  <input type="checkbox" checked={it.include} onChange={(e) => update(idx, { include: e.target.checked })} className="mt-2" aria-label="Include" />
                  <div className="grid min-w-0 flex-1 gap-1.5">
                    <Input value={it.summary} onChange={(e) => update(idx, { summary: e.target.value })} aria-label="Title" />
                    <div className="flex flex-wrap items-center gap-1.5 text-xs">
                      <select value={it.kind} onChange={(e) => update(idx, { kind: e.target.value as DraftIssue["kind"] })} className="h-6 rounded border bg-card px-1 capitalize" aria-label="Type">
                        {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
                      </select>
                      <select value={it.priority} onChange={(e) => update(idx, { priority: e.target.value as DraftIssue["priority"] })} className="h-6 rounded border bg-card px-1 capitalize" aria-label="Priority">
                        {PRIORITIES.map((k) => <option key={k} value={k}>{k}</option>)}
                      </select>
                      <label className="flex items-center gap-1 text-muted-foreground">
                        pts
                        <input type="number" min={0} max={21} value={it.story_points ?? ""} aria-label="Story points"
                          onChange={(e) => update(idx, { story_points: e.target.value === "" ? null : Number(e.target.value) })}
                          className="h-6 w-12 rounded border bg-card px-1 text-foreground" />
                      </label>
                      {it.acceptance_criteria.length > 0 && <span className="text-muted-foreground">· {it.acceptance_criteria.length} acceptance criteria</span>}
                    </div>
                    {it.acceptance_criteria.length > 0 && (
                      <details className="text-xs text-muted-foreground">
                        <summary className="cursor-pointer select-none">Show criteria</summary>
                        <ul className="mt-1 list-disc pl-4">{it.acceptance_criteria.map((c, j) => <li key={j}>{c}</li>)}</ul>
                      </details>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {sprints && sprints.length > 0 && (
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              Add to
              <select value={sprintId} onChange={(e) => setSprintId(e.target.value)} className="h-7 rounded-md border bg-card px-2 text-foreground">
                <option value="">Backlog</option>
                {sprints.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
          )}
        </>
      )}
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1 text-[11px] text-muted-foreground"><Sparkles className="size-3" /> {proposal.model}</span>
        <div className="flex gap-2">
          <Button size="sm" variant="ghost" onClick={() => reject.mutate()} loading={reject.isPending}><X /> Discard</Button>
          <Button size="sm" onClick={() => apply.mutate()} loading={apply.isPending}
            disabled={proposal.kind === "acceptance_criteria" ? !criteria.some((c) => c.trim()) : count === 0}>
            <Check /> {proposal.kind === "acceptance_criteria" ? "Add to description" : `Create ${count} issue${count === 1 ? "" : "s"}`}
          </Button>
        </div>
      </div>
    </div>
  );
}

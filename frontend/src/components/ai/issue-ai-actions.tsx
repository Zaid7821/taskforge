"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { ListChecks, MessagesSquare, Sparkles, Split } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader } from "@/components/ui/dialog";
import { ProposalReview } from "@/components/ai/proposal-review";
import { InsightView } from "@/components/ai/insight-view";
import { errorMessage, get, post } from "@/lib/api";
import type { AIInsight, AIProposal, IssueDetail, ProjectConfig } from "@/lib/types";

export function IssueAIActions({ issue, config }: { issue: IssueDetail; config: ProjectConfig }) {
  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => get<{ generation_enabled: boolean }>("/ai/status"), staleTime: 300_000 });
  const [proposal, setProposal] = useState<AIProposal | null>(null);
  const [summary, setSummary] = useState<AIInsight | null>(null);
  const kind = config.types.find((t) => t.id === issue.type_id)?.kind;
  const canEdit = config.role !== "viewer" && config.project.status === "active";
  const onError = (e: unknown) => toast.error(errorMessage(e));
  const breakdown = useMutation({ mutationFn: () => post<AIProposal>(`/ai/issues/${issue.id}/breakdown`, {}), onSuccess: setProposal, onError });
  const criteria = useMutation({ mutationFn: () => post<AIProposal>(`/ai/issues/${issue.id}/acceptance-criteria`), onSuccess: setProposal, onError });
  const summarize = useMutation({ mutationFn: () => post<AIInsight>(`/ai/issues/${issue.id}/summarize`), onSuccess: setSummary, onError });
  const enabled = !!status.data?.generation_enabled;

  return (
    <div className="rounded-xl border bg-card p-3">
      <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold"><Sparkles className="size-3.5 text-primary" /> AI assist</p>
      {!enabled ? (
        <p className="text-xs text-muted-foreground">AI generation isn’t configured for this workspace.</p>
      ) : (
        <div className="grid gap-1">
          {kind === "epic" && canEdit && (
            <Button size="sm" variant="ghost" className="justify-start" onClick={() => breakdown.mutate()} loading={breakdown.isPending}><Split /> Break into stories</Button>
          )}
          {kind !== "epic" && canEdit && (
            <Button size="sm" variant="ghost" className="justify-start" onClick={() => criteria.mutate()} loading={criteria.isPending}><ListChecks /> Draft acceptance criteria</Button>
          )}
          <Button size="sm" variant="ghost" className="justify-start" onClick={() => summarize.mutate()} loading={summarize.isPending} disabled={issue.comment_count === 0}>
            <MessagesSquare /> Summarize discussion
          </Button>
        </div>
      )}
      <Dialog open={!!proposal} onOpenChange={(o) => !o && setProposal(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader title={proposal?.kind === "breakdown_epic" ? `Stories for ${issue.key}` : `Acceptance criteria for ${issue.key}`} />
          <div className="max-h-[65vh] overflow-y-auto pr-1">
            {proposal && <ProposalReview proposal={proposal} sprints={config.sprints} onDone={() => setTimeout(() => setProposal(null), 900)} />}
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={!!summary} onOpenChange={(o) => !o && setSummary(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader title={`Discussion summary · ${issue.key}`} />
          {summary && <InsightView insight={summary} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}

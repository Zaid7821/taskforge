"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Dialog as D } from "radix-ui";
import { toast } from "sonner";
import { AlarmClock, HeartPulse, ListOrdered, Loader2, MessagesSquare, Sparkles, Timer, Wand2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ProposalReview } from "@/components/ai/proposal-review";
import { InsightView } from "@/components/ai/insight-view";
import { ApiError, errorMessage, get, post } from "@/lib/api";
import { useConfig, useProjects, useSprints } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import type { AIInsight, AIProposal } from "@/lib/types";
import { useUI } from "@/stores/ui";

const EXAMPLES = [
  "Build a login system with Google authentication.",
  "Add CSV export to the reports page, with filters applied.",
  "Fix flaky checkout: payments sometimes time out on slow networks.",
];

type InsightKind = "sprint-summary" | "overdue" | "health" | "prioritize" | "retrospective";

export function AIAssistantPanel() {
  const { aiOpen, setAiOpen } = useUI();
  const { ws } = useWorkspace();
  const params = useParams<{ key?: string }>();
  const projects = useProjects(ws.id);
  const fromRoute = projects.data?.find((p) => p.key === params.key)?.id;
  const [picked, setPicked] = useState<string | undefined>();
  const projectId = picked ?? fromRoute ?? projects.data?.[0]?.id;
  const project = projects.data?.find((p) => p.id === projectId);
  const config = useConfig(projectId);
  const sprints = useSprints(projectId);
  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => get<{ generation_enabled: boolean; model: string | null }>("/ai/status"), staleTime: 300_000 });
  const [prompt, setPrompt] = useState("");
  const [proposal, setProposal] = useState<AIProposal | null>(null);
  const [insight, setInsight] = useState<{ kind: InsightKind; data: AIInsight } | null>(null);
  const [retroSprint, setRetroSprint] = useState("");

  const generate = useMutation({
    mutationFn: () => post<AIProposal>(`/ai/projects/${projectId}/generate-tasks`, { prompt }),
    onSuccess: setProposal,
    onError: (e) => toast.error(errorMessage(e)),
  });
  const runInsight = useMutation({
    mutationFn: async (kind: InsightKind) => {
      const url = kind === "retrospective" ? `/ai/sprints/${retroSprint}/retrospective` : `/ai/projects/${projectId}/${kind}`;
      return { kind, data: await get<AIInsight>(url) };
    },
    onSuccess: setInsight,
    onError: (e) => toast.error(e instanceof ApiError && e.code === "no_active_sprint" ? "This project has no active sprint." : errorMessage(e)),
  });
  const completed = (sprints.data ?? []).filter((s) => s.state !== "planned");
  const canWrite = project && project.role !== "viewer" && project.status === "active";

  const insights: { kind: InsightKind; label: string; icon: typeof Timer; scrum?: boolean }[] = [
    { kind: "sprint-summary", label: "Summarize sprint progress", icon: Timer, scrum: true },
    { kind: "overdue", label: "Find overdue work", icon: AlarmClock },
    { kind: "health", label: "Explain project health", icon: HeartPulse },
    { kind: "prioritize", label: "Suggest what to work on next", icon: ListOrdered },
  ];

  return (
    <D.Root open={aiOpen} onOpenChange={setAiOpen}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 bg-black/20" />
        <D.Content className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l bg-popover shadow-2xl outline-none data-[state=open]:animate-in" aria-describedby={undefined}>
          <header className="flex items-center gap-2 border-b px-4 py-3">
            <Sparkles className="size-4 text-primary" />
            <D.Title className="text-sm font-semibold">aionos AI</D.Title>
            <select value={projectId ?? ""} onChange={(e) => { setPicked(e.target.value); setProposal(null); setInsight(null); }}
              className="ml-auto h-7 max-w-44 rounded-md border bg-card px-2 text-xs" aria-label="Project">
              {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <D.Close className="rounded p-1 text-muted-foreground hover:bg-accent" aria-label="Close"><X className="size-4" /></D.Close>
          </header>
          {!projectId ? (
            <p className="p-6 text-sm text-muted-foreground">Create a project to use the assistant.</p>
          ) : (
            <Tabs defaultValue="plan" className="flex min-h-0 flex-1 flex-col">
              <TabsList className="mx-4 mt-3 self-start">
                <TabsTrigger value="plan"><Wand2 className="mr-1 inline size-3" /> Plan work</TabsTrigger>
                <TabsTrigger value="insights"><MessagesSquare className="mr-1 inline size-3" /> Insights</TabsTrigger>
              </TabsList>
              <TabsContent value="plan" className="min-h-0 flex-1 overflow-y-auto p-4">
                {!status.data?.generation_enabled ? (
                  <div className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
                    <p className="font-medium text-foreground">AI generation isn’t configured</p>
                    <p className="mt-1">An administrator can enable it by setting <code>AI_PROVIDER=groq</code> (or <code>openai</code>) and <code>AI_API_KEY</code>. Insights still work without it.</p>
                  </div>
                ) : proposal ? (
                  <div className="grid gap-3">
                    <p className="text-xs text-muted-foreground">Draft for: “{proposal.prompt}”</p>
                    <ProposalReview proposal={proposal} sprints={config.data?.sprints} onDone={() => undefined} />
                    <Button variant="ghost" size="sm" onClick={() => { setProposal(null); setPrompt(""); }}>Start another</Button>
                  </div>
                ) : (
                  <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); generate.mutate(); }}>
                    <label className="text-sm font-medium" htmlFor="ai-prompt">Describe the work in plain language</label>
                    <Textarea id="ai-prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} className="min-h-28"
                      placeholder="e.g. Build a login system with Google authentication." disabled={!canWrite} />
                    <div className="flex flex-wrap gap-1.5">
                      {EXAMPLES.map((ex) => (
                        <button type="button" key={ex} onClick={() => setPrompt(ex)} className="rounded-full border px-2.5 py-1 text-left text-xs text-muted-foreground hover:bg-accent">{ex}</button>
                      ))}
                    </div>
                    <Button disabled={!canWrite || prompt.trim().length < 5} loading={generate.isPending}>
                      <Sparkles /> Draft epic, stories & tasks
                    </Button>
                    {!canWrite && <p className="text-xs text-muted-foreground">You need edit access to {project?.name} to create issues.</p>}
                  </form>
                )}
              </TabsContent>
              <TabsContent value="insights" className="min-h-0 flex-1 overflow-y-auto p-4">
                <div className="grid gap-1.5">
                  {insights.filter((i) => !i.scrum || project?.template === "scrum").map((i) => (
                    <Button key={i.kind} variant="secondary" className="justify-start" onClick={() => runInsight.mutate(i.kind)}
                      loading={runInsight.isPending && runInsight.variables === i.kind}>
                      <i.icon /> {i.label}
                    </Button>
                  ))}
                  {project?.template === "scrum" && completed.length > 0 && (
                    <div className="flex gap-1.5">
                      <select value={retroSprint} onChange={(e) => setRetroSprint(e.target.value)} className="h-8 min-w-0 flex-1 rounded-md border bg-card px-2 text-sm" aria-label="Sprint for retrospective">
                        <option value="">Retrospective for…</option>
                        {[...completed].reverse().map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                      </select>
                      <Button variant="secondary" disabled={!retroSprint} onClick={() => runInsight.mutate("retrospective")}
                        loading={runInsight.isPending && runInsight.variables === "retrospective"}>Generate</Button>
                    </div>
                  )}
                </div>
                <div className="mt-4">
                  {runInsight.isPending && <Loader2 className="size-5 animate-spin text-muted-foreground" />}
                  {insight && !runInsight.isPending && <InsightView insight={insight.data} />}
                </div>
              </TabsContent>
            </Tabs>
          )}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { KanbanSquare, Repeat } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { errorMessage, post } from "@/lib/api";
import { useWorkspace } from "@/lib/session";
import type { Project, ProjectTemplate } from "@/lib/types";
import { cn } from "@/lib/utils";

const COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"];

function suggestKey(name: string) {
  const words = name.toUpperCase().replace(/[^A-Z0-9 ]/g, "").split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  const key = words.length > 1 ? words.map((w) => w[0]).join("") : words[0].slice(0, 4);
  return /^[A-Z]/.test(key) ? key.slice(0, 10) : `P${key}`.slice(0, 10);
}

export function CreateProjectDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { ws, base } = useWorkspace();
  const router = useRouter();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [keyEdited, setKeyEdited] = useState(false);
  const [template, setTemplate] = useState<ProjectTemplate>("scrum");
  const [description, setDescription] = useState("");
  const [color, setColor] = useState(COLORS[0]);
  const [visibility, setVisibility] = useState<"workspace" | "private">("workspace");
  const [targetDate, setTargetDate] = useState("");

  const create = useMutation({
    mutationFn: () =>
      post<Project>(`/workspaces/${ws.id}/projects`, {
        name, key, template, description: description || null, color, visibility, target_date: targetDate || null,
      }),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast.success(`Project ${p.key} created`);
      onOpenChange(false);
      router.push(`${base}/projects/${p.key}/board`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const templates = [
    { id: "scrum" as const, icon: Repeat, title: "Scrum", text: "Plan sprints from a backlog, track velocity and burndown." },
    { id: "kanban" as const, icon: KanbanSquare, title: "Kanban", text: "Continuous flow with WIP limits on a single board." },
  ];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader title="Create project" description="Projects hold issues, a workflow and (for Scrum) sprints." />
        <form onSubmit={(e) => { e.preventDefault(); create.mutate(); }} className="grid gap-4">
          <div className="grid grid-cols-2 gap-2">
            {templates.map((t) => (
              <button
                type="button"
                key={t.id}
                onClick={() => setTemplate(t.id)}
                aria-pressed={template === t.id}
                className={cn("rounded-lg border p-3 text-left transition-colors hover:bg-accent", template === t.id && "border-primary bg-primary/5 ring-1 ring-primary")}
              >
                <t.icon className="size-4 text-primary" />
                <div className="mt-2 text-sm font-medium">{t.title}</div>
                <div className="mt-0.5 text-xs text-muted-foreground">{t.text}</div>
              </button>
            ))}
          </div>
          <div className="grid grid-cols-[1fr_8rem] gap-3">
            <Field label="Name" htmlFor="p-name">
              <Input id="p-name" required minLength={2} value={name} autoFocus
                onChange={(e) => { setName(e.target.value); if (!keyEdited) setKey(suggestKey(e.target.value)); }} />
            </Field>
            <Field label="Key" htmlFor="p-key" hint="Prefix for issue IDs">
              <Input id="p-key" required value={key} pattern="[A-Z][A-Z0-9]{1,9}" maxLength={10} className="font-mono uppercase"
                onChange={(e) => { setKey(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "")); setKeyEdited(true); }} />
            </Field>
          </div>
          <Field label="Description" htmlFor="p-desc">
            <Textarea id="p-desc" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What is this project about?" />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Target date" htmlFor="p-target">
              <Input id="p-target" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
            </Field>
            <Field label="Access" htmlFor="p-vis">
              <select id="p-vis" value={visibility} onChange={(e) => setVisibility(e.target.value as "workspace" | "private")}
                className="h-8 rounded-md border border-input bg-card px-2 text-sm">
                <option value="workspace">Everyone in workspace</option>
                <option value="private">Private (members only)</option>
              </select>
            </Field>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-muted-foreground">Color</span>
            {COLORS.map((c) => (
              <button type="button" key={c} onClick={() => setColor(c)} aria-label={`Color ${c}`}
                className={cn("size-5 rounded-full ring-offset-2 ring-offset-popover", color === c && "ring-2 ring-ring")} style={{ background: c }} />
            ))}
          </div>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={create.isPending}>Create project</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

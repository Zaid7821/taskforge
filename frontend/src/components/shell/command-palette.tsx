"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { Dialog as D } from "radix-ui";
import { BarChart3, CircleUser, FolderKanban, Home, Inbox, ListTodo, Plus, Settings, Sparkles, Target, Users } from "lucide-react";
import { useTheme } from "next-themes";
import { useIssueSearch, useProjects } from "@/lib/hooks";
import { useWorkspace } from "@/lib/session";
import { useUI } from "@/stores/ui";

function useDebounced<T>(value: T, ms = 200) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

const itemCls =
  "flex cursor-default items-center gap-2.5 rounded-md px-2.5 py-2 text-sm aria-selected:bg-accent [&_svg]:size-4 [&_svg]:text-muted-foreground";

export function CommandPalette() {
  const { commandOpen, setCommandOpen, openQuickCreate, setAiOpen } = useUI();
  const { base, ws } = useWorkspace();
  const router = useRouter();
  const { setTheme } = useTheme();
  const [q, setQ] = useState("");
  const query = useDebounced(q.trim());
  const projects = useProjects(ws.id);
  const issues = useIssueSearch(
    { workspaceId: ws.id },
    { filter: { field: "text", op: "contains", value: query }, limit: 8, sort: [{ field: "updated_at", direction: "desc" }] },
    commandOpen && query.length >= 2,
  );

  function go(path: string) {
    setCommandOpen(false);
    setQ("");
    router.push(path);
  }
  function run(fn: () => void) {
    setCommandOpen(false);
    setQ("");
    fn();
  }

  const nav = [
    ["Home", "home", Home],
    ["My Work", "my-work", CircleUser],
    ["Inbox", "inbox", Inbox],
    ["All issues", "issues", ListTodo],
    ["Projects", "projects", FolderKanban],
    ["Teams", "teams", Users],
    ["Goals", "goals", Target],
    ["Reports", "reports", BarChart3],
    ["Settings", "settings", Settings],
  ] as const;

  return (
    <D.Root open={commandOpen} onOpenChange={(o) => { setCommandOpen(o); if (!o) setQ(""); }}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-black/30" />
        <D.Content className="fixed left-1/2 top-[14vh] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border bg-popover shadow-2xl data-[state=open]:animate-in">
          <D.Title className="sr-only">Command palette</D.Title>
          <D.Description className="sr-only">Search issues, projects and actions</D.Description>
          <Command label="Command palette" shouldFilter={false}>
            <Command.Input
              value={q}
              onValueChange={setQ}
              placeholder="Search issues by key or text, jump to a page, or run a command…"
              className="h-12 w-full border-b bg-transparent px-4 text-sm outline-none placeholder:text-muted-foreground"
            />
            <Command.List className="max-h-[60vh] overflow-y-auto p-2">
              <Command.Empty className="py-6 text-center text-sm text-muted-foreground">No results.</Command.Empty>
              {query.length >= 2 && (issues.data?.items.length ?? 0) > 0 && (
                <Command.Group heading="Issues" className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                  {issues.data!.items.map((i) => (
                    <Command.Item key={i.id} value={`issue-${i.id}`} onSelect={() => go(`${base}/issues/${i.key}`)} className={itemCls}>
                      <span className="w-16 shrink-0 font-mono text-xs text-muted-foreground">{i.key}</span>
                      <span className="truncate text-foreground">{i.summary}</span>
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
              <Command.Group heading="Actions" className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {[
                  ["Create issue", () => openQuickCreate(), Plus],
                  ["Ask aionos AI", () => setAiOpen(true), Sparkles],
                  ["New project", () => router.push(`${base}/projects?new=1`), FolderKanban],
                  ["Switch to dark theme", () => setTheme("dark"), Settings],
                  ["Switch to light theme", () => setTheme("light"), Settings],
                ]
                  .filter(([label]) => !query || (label as string).toLowerCase().includes(query.toLowerCase()))
                  .map(([label, fn, Icon]) => {
                    const I = Icon as typeof Plus;
                    return (
                      <Command.Item key={label as string} value={label as string} onSelect={() => run(fn as () => void)} className={itemCls}>
                        <I /> <span className="text-foreground">{label as string}</span>
                      </Command.Item>
                    );
                  })}
              </Command.Group>
              <Command.Group heading="Projects" className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {projects.data
                  ?.filter((p) => !query || `${p.key} ${p.name}`.toLowerCase().includes(query.toLowerCase()))
                  .map((p) => (
                    <Command.Item key={p.id} value={`project-${p.id}`} onSelect={() => go(`${base}/projects/${p.key}/board`)} className={itemCls}>
                      <span className="size-2.5 rounded-sm" style={{ background: p.color }} />
                      <span className="text-foreground">{p.name}</span>
                      <span className="ml-auto font-mono text-xs">{p.key}</span>
                    </Command.Item>
                  ))}
              </Command.Group>
              <Command.Group heading="Navigation" className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {nav
                  .filter(([label]) => !query || label.toLowerCase().includes(query.toLowerCase()))
                  .map(([label, path, Icon]) => (
                    <Command.Item key={path} value={`nav-${path}`} onSelect={() => go(`${base}/${path}`)} className={itemCls}>
                      <Icon /> <span className="text-foreground">{label}</span>
                    </Command.Item>
                  ))}
              </Command.Group>
            </Command.List>
          </Command>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

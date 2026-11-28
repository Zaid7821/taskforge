"use client";

import { useEffect } from "react";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { CommandPalette } from "@/components/shell/command-palette";
import { QuickCreateDialog } from "@/components/issues/quick-create";
import { AIAssistantPanel } from "@/components/ai/assistant-panel";
import { useRealtime } from "@/lib/realtime";
import { useUI } from "@/stores/ui";

function isTyping(e: KeyboardEvent) {
  const el = e.target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { setCommandOpen, openQuickCreate, setAiOpen } = useUI();
  useRealtime();

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen(true);
        return;
      }
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "c") {
        e.preventDefault();
        openQuickCreate();
      } else if (e.key === "/") {
        e.preventDefault();
        setCommandOpen(true);
      } else if (e.key.toLowerCase() === "a" && e.shiftKey) {
        e.preventDefault();
        setAiOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setCommandOpen, openQuickCreate, setAiOpen]);

  return (
    <div className="flex h-dvh overflow-hidden">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main className="min-h-0 flex-1 overflow-y-auto">{children}</main>
      </div>
      <CommandPalette />
      <QuickCreateDialog />
      <AIAssistantPanel />
    </div>
  );
}

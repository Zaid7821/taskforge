"use client";

import { createContext, useContext } from "react";
import { useQuery } from "@tanstack/react-query";
import { get } from "@/lib/api";
import type { OrgSummary, SessionInfo, Workspace } from "@/lib/types";

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => get<SessionInfo>("/auth/session"),
    retry: false,
    staleTime: 60_000,
  });
}

export interface WorkspaceContextValue {
  org: OrgSummary;
  ws: Workspace;
  /** Base path for links inside this workspace, e.g. /acme/engineering */
  base: string;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside a workspace route");
  return ctx;
}

export function canEditWorkspace(ws: Workspace) {
  return ws.role === "admin" || ws.role === "member";
}

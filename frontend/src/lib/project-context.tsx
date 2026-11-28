"use client";

import { createContext, useContext } from "react";
import type { Project, ProjectConfig } from "@/lib/types";

export interface ProjectContextValue {
  project: Project;
  config: ProjectConfig;
  base: string; // /org/ws/projects/KEY
  canEdit: boolean;
  isAdmin: boolean;
}

export const ProjectContext = createContext<ProjectContextValue | null>(null);

export function useProjectCtx() {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error("useProjectCtx must be used inside a project route");
  return ctx;
}

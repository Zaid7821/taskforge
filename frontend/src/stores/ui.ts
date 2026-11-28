import { create } from "zustand";
import type { UUID } from "@/lib/types";

export interface QuickCreateDefaults {
  projectId?: UUID;
  statusId?: UUID;
  sprintId?: UUID | null;
  parentId?: UUID;
  typeKind?: string;
}

interface UIState {
  commandOpen: boolean;
  setCommandOpen: (open: boolean) => void;
  quickCreate: { open: boolean; defaults: QuickCreateDefaults };
  openQuickCreate: (defaults?: QuickCreateDefaults) => void;
  closeQuickCreate: () => void;
  aiOpen: boolean;
  setAiOpen: (open: boolean) => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
}

export const useUI = create<UIState>((set) => ({
  commandOpen: false,
  setCommandOpen: (commandOpen) => set({ commandOpen }),
  quickCreate: { open: false, defaults: {} },
  openQuickCreate: (defaults = {}) => set({ quickCreate: { open: true, defaults } }),
  closeQuickCreate: () => set((s) => ({ quickCreate: { ...s.quickCreate, open: false } })),
  aiOpen: false,
  setAiOpen: (aiOpen) => set({ aiOpen }),
  sidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
}));

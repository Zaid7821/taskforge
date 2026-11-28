import type { FilterNode } from "@/lib/types";

export interface BoardFilterState {
  text: string;
  assignees: string[]; // user ids or "none"
  types: string[];
  priorities: string[];
  labels: string[];
}

export const emptyFilters: BoardFilterState = { text: "", assignees: [], types: [], priorities: [], labels: [] };

export function isEmptyFilter(f: BoardFilterState) {
  return !f.text && !f.assignees.length && !f.types.length && !f.priorities.length && !f.labels.length;
}

/** Translate UI filter chips into the backend's structured filter AST. */
export function toFilterNode(f: BoardFilterState): FilterNode | null {
  const conditions: FilterNode[] = [];
  if (f.text.trim()) conditions.push({ field: "text", op: "contains", value: f.text.trim() });
  if (f.assignees.length) {
    const ids = f.assignees.filter((a) => a !== "none");
    const parts: FilterNode[] = [];
    if (ids.length) parts.push({ field: "assignee", op: "in", value: ids });
    if (f.assignees.includes("none")) parts.push({ field: "assignee", op: "is_empty" });
    conditions.push(parts.length === 1 ? parts[0] : { op: "or", conditions: parts });
  }
  if (f.types.length) conditions.push({ field: "type", op: "in", value: f.types });
  if (f.priorities.length) conditions.push({ field: "priority", op: "in", value: f.priorities.map(Number) });
  if (f.labels.length) conditions.push({ field: "label", op: "in", value: f.labels });
  return conditions.length ? { op: "and", conditions } : null;
}

/** Best-effort reverse mapping so saved views made in this UI can be re-opened as chips. */
export function fromFilterNode(node: FilterNode | null | undefined): BoardFilterState {
  const state: BoardFilterState = { ...emptyFilters };
  if (!node || !("conditions" in node)) return state;
  for (const c of node.conditions) {
    if ("field" in c) {
      if (c.field === "text") state.text = String(c.value ?? "");
      if (c.field === "assignee" && c.op === "in") state.assignees = c.value as string[];
      if (c.field === "assignee" && c.op === "is_empty") state.assignees = ["none"];
      if (c.field === "type") state.types = c.value as string[];
      if (c.field === "priority") state.priorities = (c.value as number[]).map(String);
      if (c.field === "label") state.labels = c.value as string[];
    } else if (c.op === "or") {
      for (const inner of c.conditions) {
        if ("field" in inner && inner.field === "assignee") {
          if (inner.op === "in") state.assignees = [...state.assignees, ...(inner.value as string[])];
          if (inner.op === "is_empty") state.assignees = [...state.assignees, "none"];
        }
      }
    }
  }
  return state;
}

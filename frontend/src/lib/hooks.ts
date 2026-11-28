"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { del, errorMessage, get, patch, post } from "@/lib/api";
import type {
  Activity,
  Backlog,
  Board,
  FilterNode,
  IssueDetail,
  IssueSummary,
  Page,
  Project,
  ProjectConfig,
  Sprint,
  UUID,
} from "@/lib/types";

export const qk = {
  projects: (wsId: UUID) => ["projects", wsId] as const,
  project: (id: UUID) => ["project", id] as const,
  config: (id: UUID) => ["config", id] as const,
  board: (id: UUID, filter?: unknown) => ["board", id, filter ?? null] as const,
  backlog: (id: UUID) => ["backlog", id] as const,
  sprints: (id: UUID) => ["sprints", id] as const,
  issue: (id: UUID) => ["issue", id] as const,
  activity: (id: UUID) => ["activity", id] as const,
};

export function useProjects(wsId: UUID | undefined, includeArchived = false) {
  return useQuery({
    queryKey: [...qk.projects(wsId ?? ""), includeArchived],
    queryFn: () => get<Project[]>(`/workspaces/${wsId}/projects`, { include_archived: includeArchived }),
    enabled: !!wsId,
  });
}

export function useProjectByKey(wsId: UUID, key: string) {
  return useQuery({
    queryKey: ["project-key", wsId, key],
    queryFn: () => get<Project>(`/workspaces/${wsId}/projects/by-key/${key}`),
  });
}

export function useConfig(projectId: UUID | undefined) {
  return useQuery({
    queryKey: qk.config(projectId ?? ""),
    queryFn: () => get<ProjectConfig>(`/projects/${projectId}/config`),
    enabled: !!projectId,
    staleTime: 60_000,
  });
}

export function useBoard(projectId: UUID, filter?: FilterNode | null) {
  return useQuery({
    queryKey: qk.board(projectId, filter),
    queryFn: () => get<Board>(`/projects/${projectId}/board`, { filter: filter ? JSON.stringify(filter) : undefined }),
  });
}

export function useBacklog(projectId: UUID) {
  return useQuery({ queryKey: qk.backlog(projectId), queryFn: () => get<Backlog>(`/projects/${projectId}/backlog`) });
}

export function useSprints(projectId: UUID | undefined) {
  return useQuery({
    queryKey: qk.sprints(projectId ?? ""),
    queryFn: () => get<Sprint[]>(`/projects/${projectId}/sprints`),
    enabled: !!projectId,
  });
}

export function useIssue(issueId: UUID | undefined) {
  return useQuery({
    queryKey: qk.issue(issueId ?? ""),
    queryFn: () => get<IssueDetail>(`/issues/${issueId}`),
    enabled: !!issueId,
  });
}

export function useActivity(issueId: UUID) {
  return useQuery({ queryKey: qk.activity(issueId), queryFn: () => get<Activity[]>(`/issues/${issueId}/activity`) });
}

export function useIssueSearch(
  scope: { projectId?: UUID; workspaceId?: UUID },
  body: { filter?: FilterNode | null; sort?: { field: string; direction?: "asc" | "desc" }[]; limit?: number; offset?: number },
  enabled = true,
) {
  const url = scope.projectId ? `/projects/${scope.projectId}/issues/search` : `/workspaces/${scope.workspaceId}/issues/search`;
  return useQuery({
    queryKey: ["issue-search", url, body],
    queryFn: () => post<Page<IssueSummary>>(url, body),
    enabled: enabled && !!(scope.projectId || scope.workspaceId),
    placeholderData: (prev) => prev,
  });
}

/** Invalidate every query that may display issue data for a project. */
export function useInvalidateProject() {
  const qc = useQueryClient();
  return (projectId?: UUID) => {
    qc.invalidateQueries({ queryKey: ["board", ...(projectId ? [projectId] : [])] });
    qc.invalidateQueries({ queryKey: ["backlog", ...(projectId ? [projectId] : [])] });
    qc.invalidateQueries({ queryKey: ["sprints", ...(projectId ? [projectId] : [])] });
    qc.invalidateQueries({ queryKey: ["issue-search"] });
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["analytics"] });
  };
}

export function useUpdateIssue(issueId: UUID, projectId?: UUID) {
  const qc = useQueryClient();
  const invalidate = useInvalidateProject();
  return useMutation({
    mutationFn: (changes: Record<string, unknown>) => patch<IssueDetail>(`/issues/${issueId}`, changes),
    onSuccess: (data) => {
      qc.setQueryData(qk.issue(issueId), data);
      qc.invalidateQueries({ queryKey: qk.activity(issueId) });
      if (data.parent) qc.invalidateQueries({ queryKey: qk.issue(data.parent.id) });
      invalidate(projectId ?? data.project_id);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
}

export function useCreateIssue(projectId: UUID) {
  const invalidate = useInvalidateProject();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => post<IssueDetail>(`/projects/${projectId}/issues`, body),
    onSuccess: () => invalidate(projectId),
    onError: (err) => toast.error(errorMessage(err)),
  });
}

export function useDeleteIssue() {
  const invalidate = useInvalidateProject();
  return useMutation({
    mutationFn: (issue: { id: UUID; project_id: UUID }) => del(`/issues/${issue.id}`).then(() => issue),
    onSuccess: (issue) => {
      invalidate(issue.project_id);
      toast.success("Issue deleted");
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
}

export interface WorkspaceMeta {
  projects: { id: UUID; key: string; name: string; color: string }[];
  statuses: import("@/lib/types").Status[];
  types: import("@/lib/types").IssueTypeDef[];
  priorities: import("@/lib/types").Priority[];
}

export function useWorkspaceMeta(wsId: UUID) {
  return useQuery({ queryKey: ["ws-meta", wsId], queryFn: () => get<WorkspaceMeta>(`/workspaces/${wsId}/issue-meta`), staleTime: 60_000 });
}

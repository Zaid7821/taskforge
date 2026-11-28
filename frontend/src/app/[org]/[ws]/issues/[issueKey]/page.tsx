"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { IssueDetailView } from "@/components/issues/issue-detail";
import { get } from "@/lib/api";
import { useConfig } from "@/lib/hooks";
import { useProjectChannel } from "@/lib/realtime";
import { useWorkspace } from "@/lib/session";
import type { IssueDetail } from "@/lib/types";

export default function IssuePage() {
  const { issueKey } = useParams<{ issueKey: string }>();
  const { org } = useWorkspace();
  const byKey = useQuery({
    queryKey: ["issue-key", org.id, issueKey],
    queryFn: () => get<IssueDetail>(`/orgs/${org.id}/issues/by-key/${issueKey}`),
  });
  // Subsequent edits update the ["issue", id] cache; read from there once we know the id.
  const issue = useQuery({
    queryKey: ["issue", byKey.data?.id ?? ""],
    queryFn: () => get<IssueDetail>(`/issues/${byKey.data!.id}`),
    enabled: !!byKey.data,
    initialData: byKey.data,
  });
  const config = useConfig(byKey.data?.project_id);
  useProjectChannel(byKey.data?.project_id);

  if (byKey.isError) {
    return <div className="p-10 text-center text-sm text-muted-foreground">Issue not found or you don’t have access.</div>;
  }
  if (!issue.data || !config.data) {
    return <div className="flex h-full items-center justify-center text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>;
  }
  return <IssueDetailView issue={issue.data} config={config.data} />;
}

"use client";

import { useState } from "react";
import { CheckCheck, Inbox } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/misc";
import { NotificationItem, useMarkRead, useNotifications } from "@/components/shell/notifications";

export default function InboxPage() {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const list = useNotifications(unreadOnly);
  const mark = useMarkRead();
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Inbox</h1>
          <p className="text-sm text-muted-foreground">Assignments, mentions, comments and status changes on issues you watch.</p>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} /> Unread only
          </label>
          <Button size="sm" variant="secondary" onClick={() => mark.mutate({ all: true })}><CheckCheck /> Mark all read</Button>
        </div>
      </div>
      {list.data?.length === 0 ? (
        <EmptyState icon={<Inbox />} title="Inbox zero" description="New activity on issues you’re involved in will show up here." />
      ) : (
        <div className="divide-y rounded-xl border bg-card p-1">
          {list.data?.map((n) => <NotificationItem key={n.id} n={n} />)}
        </div>
      )}
    </div>
  );
}

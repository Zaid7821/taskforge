"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Avatar } from "@/components/ui/misc";
import { get, post } from "@/lib/api";
import { useWorkspace } from "@/lib/session";
import type { Notification } from "@/lib/types";
import { cn, fromNow } from "@/lib/utils";

export function useNotifications(unreadOnly = false) {
  return useQuery({
    queryKey: ["notifications", "list", unreadOnly],
    queryFn: () => get<Notification[]>("/notifications", { unread_only: unreadOnly, limit: 50 }),
  });
}

export function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { ids?: string[]; all?: boolean }) => post("/notifications/read", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

export function NotificationItem({ n, onOpen }: { n: Notification; onOpen?: () => void }) {
  const { base } = useWorkspace();
  const mark = useMarkRead();
  return (
    <Link
      href={n.issue_key ? `${base}/issues/${n.issue_key}` : "#"}
      onClick={() => {
        if (!n.read_at) mark.mutate({ ids: [n.id] });
        onOpen?.();
      }}
      className={cn("flex gap-3 rounded-md px-3 py-2.5 hover:bg-accent", !n.read_at && "bg-primary/5")}
    >
      <Avatar name={n.actor?.full_name ?? "aionos"} color={n.actor?.avatar_color} size={28} />
      <div className="min-w-0 flex-1">
        <p className={cn("text-sm leading-snug", !n.read_at && "font-medium")}>{n.title}</p>
        {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{n.body}</p>}
        <p className="mt-1 text-[11px] text-muted-foreground">{fromNow(n.created_at)}</p>
      </div>
      {!n.read_at && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-primary" aria-label="Unread" />}
    </Link>
  );
}

export function NotificationsButton() {
  const { base } = useWorkspace();
  const list = useNotifications();
  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => get<{ count: number }>("/notifications/unread-count"),
  });
  const mark = useMarkRead();
  const count = unread.data?.count ?? 0;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon-sm" className="relative" aria-label={`Notifications${count ? `, ${count} unread` : ""}`}>
          <Bell />
          {count > 0 && <span className="absolute right-1 top-1 size-2 rounded-full bg-primary ring-2 ring-background" />}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 p-0">
        <div className="flex items-center justify-between border-b px-3 py-2">
          <span className="text-sm font-semibold">Notifications</span>
          <Button variant="ghost" size="sm" onClick={() => mark.mutate({ all: true })} disabled={!count}>
            <CheckCheck /> Mark all read
          </Button>
        </div>
        <div className="max-h-96 overflow-y-auto p-1">
          {list.data?.length ? (
            list.data.slice(0, 12).map((n) => <NotificationItem key={n.id} n={n} />)
          ) : (
            <p className="px-3 py-8 text-center text-sm text-muted-foreground">You’re all caught up.</p>
          )}
        </div>
        <div className="border-t p-1">
          <Link href={`${base}/inbox`} className="block rounded-md px-3 py-2 text-center text-xs text-muted-foreground hover:bg-accent">
            Open inbox
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  );
}

"use client";

import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { post } from "@/lib/api";

type Listener = (event: Record<string, unknown>) => void;

/**
 * One WebSocket per tab. Events are invalidation hints: affected queries refetch over REST,
 * so the socket never carries data the user couldn't fetch themselves.
 */
class RealtimeClient {
  private ws: WebSocket | null = null;
  private projects = new Set<string>();
  private listeners = new Set<Listener>();
  private retry = 0;
  private stopped = false;
  private timer: ReturnType<typeof setTimeout> | null = null;

  async connect() {
    this.stopped = false;
    try {
      const { ticket } = await post<{ ticket: string }>("/auth/ws-ticket");
      const base =
        process.env.NEXT_PUBLIC_WS_URL ??
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.hostname}:8000`;
      const ws = new WebSocket(`${base}/api/v1/ws?ticket=${encodeURIComponent(ticket)}`);
      this.ws = ws;
      ws.onopen = () => {
        this.retry = 0;
        this.projects.forEach((id) => this.send({ action: "subscribe", project_id: id }));
      };
      ws.onmessage = (m) => {
        try {
          const data = JSON.parse(m.data);
          this.listeners.forEach((l) => l(data));
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => this.scheduleReconnect();
    } catch {
      this.scheduleReconnect();
    }
  }

  private scheduleReconnect() {
    if (this.stopped) return;
    const delay = Math.min(30_000, 1000 * 2 ** this.retry++);
    this.timer = setTimeout(() => this.connect(), delay);
  }

  private send(msg: unknown) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg));
  }

  subscribe(projectId: string) {
    this.projects.add(projectId);
    this.send({ action: "subscribe", project_id: projectId });
  }

  unsubscribe(projectId: string) {
    this.projects.delete(projectId);
    this.send({ action: "unsubscribe", project_id: projectId });
  }

  on(l: Listener) {
    this.listeners.add(l);
    return () => this.listeners.delete(l);
  }

  close() {
    this.stopped = true;
    if (this.timer) clearTimeout(this.timer);
    this.ws?.close();
  }
}

let client: RealtimeClient | null = null;
export function realtime() {
  if (!client) client = new RealtimeClient();
  return client;
}

/** Mount once in the app shell: connects and maps events to query invalidations. */
export function useRealtime() {
  const qc = useQueryClient();
  useEffect(() => {
    const rt = realtime();
    rt.connect();
    const off = rt.on((e) => {
      const type = String(e.type ?? "");
      const projectId = e.project_id as string | undefined;
      if (type === "notification") {
        qc.invalidateQueries({ queryKey: ["notifications"] });
        return;
      }
      if (projectId) {
        qc.invalidateQueries({ queryKey: ["board", projectId] });
        qc.invalidateQueries({ queryKey: ["backlog", projectId] });
        qc.invalidateQueries({ queryKey: ["sprints", projectId] });
        qc.invalidateQueries({ queryKey: ["issue-search"] });
        if (type === "config.changed") qc.invalidateQueries({ queryKey: ["config", projectId] });
      }
      if (e.issue_id) {
        qc.invalidateQueries({ queryKey: ["issue", e.issue_id] });
        qc.invalidateQueries({ queryKey: ["activity", e.issue_id] });
        qc.invalidateQueries({ queryKey: ["comments", e.issue_id] });
      }
    });
    return () => {
      off();
      rt.close();
      client = null;
    };
  }, [qc]);
}

/** Subscribe the current tab to a project's channel while a component is mounted. */
export function useProjectChannel(projectId: string | undefined) {
  useEffect(() => {
    if (!projectId) return;
    const rt = realtime();
    rt.subscribe(projectId);
    return () => rt.unsubscribe(projectId);
  }, [projectId]);
}

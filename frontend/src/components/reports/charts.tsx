"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Loader2 } from "lucide-react";
import { get } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

const axis = { stroke: "var(--muted-foreground)", fontSize: 11, tickLine: false, axisLine: false } as const;
const grid = <CartesianGrid stroke="var(--border)" strokeDasharray="0" vertical={false} />;
const tooltipStyle = {
  contentStyle: {
    background: "var(--popover)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12, color: "var(--foreground)",
    boxShadow: "0 8px 24px rgb(0 0 0 / 0.12)",
  },
  labelStyle: { color: "var(--muted-foreground)", marginBottom: 4 },
  itemStyle: { color: "var(--foreground)", padding: 0 },
  cursor: { stroke: "var(--border)", fill: "var(--accent)" },
};
const legend = <Legend iconType="plainline" wrapperStyle={{ fontSize: 12, color: "var(--muted-foreground)" }} />;

function Loading({ height = 240 }: { height?: number }) {
  return <div className="flex items-center justify-center text-muted-foreground" style={{ height }}><Loader2 className="size-5 animate-spin" /></div>;
}

export interface BurndownDay { date: string; remaining: number | null; scope: number | null; ideal: number }

export function BurndownChart({ sprintId, height = 260 }: { sprintId: string; height?: number }) {
  const q = useQuery({ queryKey: ["analytics", "burndown", sprintId], queryFn: () => get<{ days: BurndownDay[] }>(`/sprints/${sprintId}/burndown`) });
  if (!q.data) return <Loading height={height} />;
  if (!q.data.days.length) return <p className="py-8 text-center text-sm text-muted-foreground">Burndown starts once the sprint is started.</p>;
  return (
    <div role="img" aria-label="Sprint burndown chart: remaining story points per day versus the ideal line">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={q.data.days} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          {grid}
          <XAxis dataKey="date" {...axis} tickFormatter={(d) => fmtDate(d)} minTickGap={24} />
          <YAxis {...axis} allowDecimals={false} />
          <Tooltip {...tooltipStyle} labelFormatter={(d) => fmtDate(String(d), "EEE, MMM d")} />
          {legend}
          <Line name="Ideal" dataKey="ideal" stroke="var(--series-ref)" strokeDasharray="4 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
          <Line name="Scope" dataKey="scope" stroke="var(--series-2)" strokeWidth={2} dot={false} connectNulls={false} type="stepAfter" />
          <Line name="Remaining" dataKey="remaining" stroke="var(--series-1)" strokeWidth={2} type="stepAfter"
            dot={{ r: 3, strokeWidth: 2, stroke: "var(--card)", fill: "var(--series-1)" }} activeDot={{ r: 5 }} connectNulls={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export interface VelocitySprint { name: string; committed: number; completed: number }

export function VelocityChart({ projectId, height = 260 }: { projectId: string; height?: number }) {
  const q = useQuery({
    queryKey: ["analytics", "velocity", projectId],
    queryFn: () => get<{ sprints: VelocitySprint[]; average: number }>(`/projects/${projectId}/analytics/velocity`),
  });
  if (!q.data) return <Loading height={height} />;
  if (!q.data.sprints.length) return <p className="py-8 text-center text-sm text-muted-foreground">Velocity appears after the first completed sprint.</p>;
  return (
    <div>
      <p className="mb-2 text-xs text-muted-foreground">Average completed: <span className="font-semibold text-foreground">{q.data.average} pts</span> per sprint</p>
      <div role="img" aria-label="Velocity chart: committed versus completed story points per sprint">
        <ResponsiveContainer width="100%" height={height}>
          <BarChart data={q.data.sprints} margin={{ top: 8, right: 12, bottom: 0, left: -12 }} barGap={2} barCategoryGap="28%">
            {grid}
            <XAxis dataKey="name" {...axis} tickFormatter={(n: string) => n.replace(/^.* Sprint /, "S")} />
            <YAxis {...axis} allowDecimals={false} />
            <Tooltip {...tooltipStyle} />
            {legend}
            <Bar name="Committed" dataKey="committed" fill="var(--series-ref)" radius={[4, 4, 0, 0]} maxBarSize={28} />
            <Bar name="Completed" dataKey="completed" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={28} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export interface TrendPoint { date: string; created: number; resolved: number; open: number }

export function CreatedResolvedChart({ data, height = 220 }: { data: TrendPoint[]; height?: number }) {
  return (
    <div role="img" aria-label="Issues created versus resolved per day">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
          {grid}
          <XAxis dataKey="date" {...axis} tickFormatter={(d) => fmtDate(d)} minTickGap={28} />
          <YAxis {...axis} allowDecimals={false} />
          <Tooltip {...tooltipStyle} labelFormatter={(d) => fmtDate(String(d), "EEE, MMM d")} />
          {legend}
          <Line name="Created" dataKey="created" stroke="var(--series-2)" strokeWidth={2} dot={false} />
          <Line name="Resolved" dataKey="resolved" stroke="var(--series-1)" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function OpenIssuesChart({ data, height = 160 }: { data: TrendPoint[]; height?: number }) {
  return (
    <div role="img" aria-label="Open issues over time">
      <ResponsiveContainer width="100%" height={height}>
        <AreaChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
          {grid}
          <XAxis dataKey="date" {...axis} tickFormatter={(d) => fmtDate(d)} minTickGap={28} />
          <YAxis {...axis} allowDecimals={false} />
          <Tooltip {...tooltipStyle} labelFormatter={(d) => fmtDate(String(d), "EEE, MMM d")} />
          <Area name="Open issues" dataKey="open" stroke="var(--series-1)" strokeWidth={2} fill="var(--series-1)" fillOpacity={0.12} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Horizontal bars for a categorical breakdown; each row is labelled, colour is identity only. */
export function BreakdownBars({ rows, unit = "issues" }: { rows: { name: string; color: string; count: number }[]; unit?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  const total = rows.reduce((a, r) => a + r.count, 0);
  return (
    <ul className="space-y-2" aria-label="Breakdown">
      {rows.map((r) => (
        <li key={r.name} className="group grid grid-cols-[7rem_1fr_3rem] items-center gap-3 text-sm" title={`${r.name}: ${r.count} ${unit} (${total ? Math.round((100 * r.count) / total) : 0}%)`}>
          <span className="flex items-center gap-2 truncate text-muted-foreground">
            <span className="size-2 shrink-0 rounded-full" style={{ background: r.color }} />{r.name}
          </span>
          <span className="h-2 rounded-full bg-muted">
            <span className="block h-2 rounded-full transition-[width] duration-500 group-hover:opacity-80" style={{ width: `${(100 * r.count) / max}%`, background: r.color }} />
          </span>
          <span className="text-right tabular-nums">{r.count}</span>
        </li>
      ))}
    </ul>
  );
}

export interface WorkloadRow { user_id: string; name: string; avatar_color: string; open: number; open_points: number; in_progress: number; done: number }

export function WorkloadChart({ rows, height }: { rows: WorkloadRow[]; height?: number }) {
  if (!rows.length) return <p className="py-6 text-center text-sm text-muted-foreground">No assigned work yet.</p>;
  const h = height ?? Math.max(120, rows.length * 36 + 40);
  return (
    <div role="img" aria-label="Open story points per assignee">
      <ResponsiveContainer width="100%" height={h}>
        <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 8 }} barCategoryGap="30%">
          <CartesianGrid stroke="var(--border)" horizontal={false} />
          <XAxis type="number" {...axis} allowDecimals={false} />
          <YAxis type="category" dataKey="name" {...axis} width={110} />
          <Tooltip {...tooltipStyle}
            formatter={(v, n) => [v, n]}
            labelFormatter={(name) => {
              const r = rows.find((x) => x.name === name);
              return r ? `${name} · ${r.open} open, ${r.in_progress} in progress` : String(name);
            }} />
          <Bar name="Open points" dataKey="open_points" radius={[0, 4, 4, 0]} maxBarSize={18}>
            {rows.map((r) => <Cell key={r.user_id} fill="var(--series-1)" />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

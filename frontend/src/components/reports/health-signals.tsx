import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import type { HealthSignal } from "@/lib/types";

const ICON = {
  good: <CheckCircle2 className="size-4 text-success" aria-label="Good" />,
  warn: <AlertTriangle className="size-4 text-warning" aria-label="Warning" />,
  bad: <XCircle className="size-4 text-destructive" aria-label="Problem" />,
};

export function HealthSignals({ signals }: { signals: HealthSignal[] }) {
  if (!signals.length) return <p className="text-sm text-muted-foreground">Not enough data yet (set project dates and plan a sprint).</p>;
  return (
    <ul className="space-y-2.5">
      {signals.map((s) => (
        <li key={s.title} className="flex gap-2.5">
          <span className="mt-0.5">{ICON[s.level]}</span>
          <div>
            <p className="text-sm font-medium">{s.title}</p>
            <p className="text-xs text-muted-foreground">{s.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

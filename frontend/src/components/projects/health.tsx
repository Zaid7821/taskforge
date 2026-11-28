import { Badge } from "@/components/ui/misc";
import type { Health } from "@/lib/types";

const MAP: Record<Health, { label: string; variant: "success" | "warning" | "destructive" }> = {
  on_track: { label: "On track", variant: "success" },
  at_risk: { label: "At risk", variant: "warning" },
  off_track: { label: "Off track", variant: "destructive" },
};

export function HealthBadge({ health }: { health: Health }) {
  const h = MAP[health];
  return (
    <Badge variant={h.variant}>
      <span className="size-1.5 rounded-full bg-current" /> {h.label}
    </Badge>
  );
}

export const HEALTH_OPTIONS = Object.entries(MAP).map(([value, v]) => ({ value: value as Health, label: v.label }));

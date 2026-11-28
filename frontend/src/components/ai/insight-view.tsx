import { Calculator, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/misc";
import { Markdown } from "@/components/issues/markdown";
import type { AIInsight } from "@/lib/types";

export function InsightView({ insight }: { insight: AIInsight }) {
  return (
    <div className="grid gap-2">
      <Badge variant={insight.mode === "llm" ? "primary" : "outline"} className="w-fit">
        {insight.mode === "llm" ? <><Sparkles className="size-3" /> AI narrative over computed facts</> : <><Calculator className="size-3" /> Computed from project data</>}
      </Badge>
      <Markdown className="text-[13px]">{insight.narrative}</Markdown>
    </div>
  );
}

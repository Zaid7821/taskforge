"use client";

import Link from "next/link";
import { useState } from "react";
import { CalendarRange, Loader2 } from "lucide-react";
import { KanbanBoard } from "@/components/board/kanban-board";
import { FilterBar } from "@/components/board/filter-bar";
import { emptyFilters, toFilterNode } from "@/components/board/filters";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/misc";
import { useBoard } from "@/lib/hooks";
import { useProjectCtx } from "@/lib/project-context";
import { useWorkspace } from "@/lib/session";
import { fmtDate } from "@/lib/utils";

export default function BoardPage() {
  const { project, config, base } = useProjectCtx();
  const { base: wsBase } = useWorkspace();
  const [filters, setFilters] = useState(emptyFilters);
  const board = useBoard(project.id, toFilterNode(filters));

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-3 px-4 pt-3 md:px-6">
        {board.data?.sprint && (
          <div className="flex items-center gap-2 text-sm">
            <CalendarRange className="size-4 text-muted-foreground" />
            <span className="font-medium">{board.data.sprint.name}</span>
            <span className="text-muted-foreground">
              {fmtDate(board.data.sprint.start_date)} – {fmtDate(board.data.sprint.end_date)}
            </span>
            {board.data.sprint.goal && <span className="hidden text-muted-foreground lg:inline">· {board.data.sprint.goal}</span>}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <FilterBar config={config} value={filters} onChange={setFilters} view="board" />
        </div>
      </div>
      {board.data?.truncated && (
        <p className="mx-6 mt-2 rounded-md bg-warning/15 px-3 py-1.5 text-xs">Showing the first 500 issues. Narrow the filters to see the rest.</p>
      )}
      <div className="min-h-0 flex-1">
        {board.isLoading ? (
          <div className="flex h-full items-center justify-center text-muted-foreground"><Loader2 className="size-5 animate-spin" /></div>
        ) : project.template === "scrum" && !board.data?.sprint ? (
          <EmptyState
            className="m-6"
            icon={<CalendarRange />}
            title="No active sprint"
            description="Plan a sprint from the backlog and start it to see its issues here."
            action={<Button asChild><Link href={`${base}/backlog`}>Go to backlog</Link></Button>}
          />
        ) : board.data ? (
          <KanbanBoard board={board.data} config={config} hrefFor={(key) => `${wsBase}/issues/${key}`} />
        ) : null}
      </div>
    </div>
  );
}

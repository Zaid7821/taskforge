"use client";

import { useState } from "react";
import { Check, Search } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Avatar } from "@/components/ui/misc";
import { PriorityIcon, StatusIcon, TypeIcon } from "@/components/issues/meta";
import type { IssueTypeDef, Label, Priority, ProjectMember, SprintBrief, Status, UUID } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Item {
  id: string;
  label: string;
  icon?: React.ReactNode;
  disabled?: boolean;
  hint?: string;
}

/** Searchable single/multi-select menu in a popover. */
export function PickerMenu({
  items,
  selected,
  onSelect,
  multi,
  children,
  placeholder = "Search…",
  disabled,
  align = "start",
}: {
  items: Item[];
  selected: string[];
  onSelect: (id: string) => void;
  multi?: boolean;
  children: React.ReactNode;
  placeholder?: string;
  disabled?: boolean;
  align?: "start" | "end";
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const filtered = items.filter((i) => i.label.toLowerCase().includes(q.toLowerCase()));

  function choose(item: Item) {
    if (item.disabled) return;
    onSelect(item.id);
    if (!multi) setOpen(false);
  }

  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); setQ(""); setActive(0); }}>
      <PopoverTrigger asChild disabled={disabled}>
        {children}
      </PopoverTrigger>
      <PopoverContent align={align} className="w-60 p-0" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b px-2.5">
          <Search className="size-3.5 text-muted-foreground" />
          <input
            autoFocus
            value={q}
            onChange={(e) => { setQ(e.target.value); setActive(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, filtered.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
              if (e.key === "Enter" && filtered[active]) { e.preventDefault(); choose(filtered[active]); }
            }}
            placeholder={placeholder}
            className="h-8 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
        </div>
        <div className="max-h-64 overflow-y-auto p-1" role="listbox">
          {filtered.length === 0 && <p className="px-2 py-3 text-center text-xs text-muted-foreground">No matches</p>}
          {filtered.map((item, idx) => (
            <button
              type="button"
              role="option"
              aria-selected={selected.includes(item.id)}
              key={item.id}
              disabled={item.disabled}
              onMouseEnter={() => setActive(idx)}
              onClick={() => choose(item)}
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm disabled:opacity-40",
                idx === active && "bg-accent",
              )}
            >
              {item.icon}
              <span className="flex-1 truncate">{item.label}</span>
              {item.hint && <span className="text-[11px] text-muted-foreground">{item.hint}</span>}
              {selected.includes(item.id) && <Check className="size-3.5 text-primary" />}
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

const triggerCls =
  "inline-flex h-7 max-w-full items-center gap-1.5 rounded-md px-1.5 text-sm hover:bg-accent disabled:cursor-default disabled:hover:bg-transparent";

export function StatusPicker({ statuses, value, onChange, allowed, disabled, compact }: {
  statuses: Status[]; value: UUID; onChange: (id: UUID) => void; allowed?: UUID[]; disabled?: boolean; compact?: boolean;
}) {
  const current = statuses.find((s) => s.id === value);
  return (
    <PickerMenu
      disabled={disabled}
      selected={[value]}
      onSelect={(id) => id !== value && onChange(id)}
      items={statuses.map((s) => ({
        id: s.id,
        label: s.name,
        icon: <StatusIcon status={s} />,
        disabled: allowed ? s.id !== value && !allowed.includes(s.id) : false,
        hint: allowed && s.id !== value && !allowed.includes(s.id) ? "not allowed" : undefined,
      }))}
    >
      <button type="button" className={triggerCls} aria-label={`Status: ${current?.name}`}>
        <StatusIcon status={current} />
        {!compact && <span className="truncate">{current?.name}</span>}
      </button>
    </PickerMenu>
  );
}

export function PriorityPicker({ priorities, value, onChange, disabled, compact }: {
  priorities: Priority[]; value: UUID; onChange: (id: UUID) => void; disabled?: boolean; compact?: boolean;
}) {
  const current = priorities.find((p) => p.id === value);
  return (
    <PickerMenu
      disabled={disabled}
      selected={[value]}
      onSelect={(id) => id !== value && onChange(id)}
      items={priorities.map((p) => ({ id: p.id, label: p.name, icon: <PriorityIcon priority={p} /> }))}
    >
      <button type="button" className={triggerCls} aria-label={`Priority: ${current?.name}`}>
        <PriorityIcon priority={current} />
        {!compact && <span className="truncate">{current?.name}</span>}
      </button>
    </PickerMenu>
  );
}

export function TypePicker({ types, value, onChange, disabled }: {
  types: IssueTypeDef[]; value: UUID; onChange: (id: UUID) => void; disabled?: boolean;
}) {
  const current = types.find((t) => t.id === value);
  return (
    <PickerMenu
      disabled={disabled}
      selected={[value]}
      onSelect={(id) => id !== value && onChange(id)}
      items={types.map((t) => ({ id: t.id, label: t.name, icon: <TypeIcon type={t} /> }))}
    >
      <button type="button" className={triggerCls} aria-label={`Type: ${current?.name}`}>
        <TypeIcon type={current} />
        <span className="truncate">{current?.name}</span>
      </button>
    </PickerMenu>
  );
}

export function AssigneePicker({ members, value, onChange, disabled, compact }: {
  members: ProjectMember[]; value: UUID | null; onChange: (id: UUID | null) => void; disabled?: boolean; compact?: boolean;
}) {
  const current = members.find((m) => m.user.id === value)?.user;
  const assignable = members.filter((m) => m.role !== "viewer");
  return (
    <PickerMenu
      disabled={disabled}
      selected={[value ?? "none"]}
      onSelect={(id) => onChange(id === "none" ? null : id)}
      placeholder="Assign to…"
      items={[
        { id: "none", label: "Unassigned", icon: <Avatar name={null} size={18} /> },
        ...assignable.map((m) => ({ id: m.user.id, label: m.user.full_name, icon: <Avatar name={m.user.full_name} color={m.user.avatar_color} size={18} /> })),
      ]}
    >
      <button type="button" className={triggerCls} aria-label={`Assignee: ${current?.full_name ?? "Unassigned"}`}>
        <Avatar name={current?.full_name} color={current?.avatar_color} size={compact ? 22 : 20} />
        {!compact && <span className={cn("truncate", !current && "text-muted-foreground")}>{current?.full_name ?? "Unassigned"}</span>}
      </button>
    </PickerMenu>
  );
}

export function LabelPicker({ labels, value, onChange, disabled }: {
  labels: Label[]; value: UUID[]; onChange: (ids: UUID[]) => void; disabled?: boolean;
}) {
  const current = labels.filter((l) => value.includes(l.id));
  return (
    <PickerMenu
      multi
      disabled={disabled}
      selected={value}
      onSelect={(id) => onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id])}
      items={labels.map((l) => ({ id: l.id, label: l.name, icon: <span className="size-2 rounded-full" style={{ background: l.color }} /> }))}
    >
      <button type="button" className={cn(triggerCls, "h-auto min-h-7 flex-wrap py-1")}>
        {current.length === 0 ? (
          <span className="text-muted-foreground">Add labels</span>
        ) : (
          current.map((l) => (
            <span key={l.id} className="inline-flex items-center gap-1 rounded-full border px-1.5 text-xs">
              <span className="size-1.5 rounded-full" style={{ background: l.color }} />
              {l.name}
            </span>
          ))
        )}
      </button>
    </PickerMenu>
  );
}

export function SprintPicker({ sprints, value, onChange, disabled }: {
  sprints: SprintBrief[]; value: UUID | null; onChange: (id: UUID | null) => void; disabled?: boolean;
}) {
  const current = sprints.find((s) => s.id === value);
  return (
    <PickerMenu
      disabled={disabled}
      selected={[value ?? "none"]}
      onSelect={(id) => onChange(id === "none" ? null : id)}
      items={[
        { id: "none", label: "Backlog" },
        ...sprints.map((s) => ({ id: s.id, label: s.name, hint: s.state === "active" ? "active" : undefined })),
      ]}
    >
      <button type="button" className={triggerCls}>
        <span className={cn("truncate", !current && "text-muted-foreground")}>{current?.name ?? "Backlog"}</span>
      </button>
    </PickerMenu>
  );
}

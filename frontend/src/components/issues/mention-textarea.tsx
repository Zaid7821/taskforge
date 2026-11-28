"use client";

import { useRef, useState } from "react";
import { Avatar } from "@/components/ui/misc";
import type { ProjectMember } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Textarea with @-mention autocomplete. Inserts `@[Full Name](user-id)` tokens. */
export function MentionTextarea({
  value,
  onChange,
  members,
  placeholder,
  onSubmit,
  className,
  autoFocus,
}: {
  value: string;
  onChange: (v: string) => void;
  members: ProjectMember[];
  placeholder?: string;
  onSubmit?: () => void;
  className?: string;
  autoFocus?: boolean;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [query, setQuery] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const matches = query === null ? [] : members.filter((m) => m.user.full_name.toLowerCase().includes(query.toLowerCase())).slice(0, 6);

  function detect(text: string, caret: number) {
    const before = text.slice(0, caret);
    const m = before.match(/(?:^|\s)@([\w .-]{0,30})$/);
    setQuery(m ? m[1] : null);
    setActive(0);
  }

  function insert(member: ProjectMember) {
    const el = ref.current;
    if (!el) return;
    const caret = el.selectionStart;
    const before = value.slice(0, caret).replace(/@([\w .-]{0,30})$/, "");
    const token = `@[${member.user.full_name}](${member.user.id}) `;
    const next = before + token + value.slice(caret);
    onChange(next);
    setQuery(null);
    requestAnimationFrame(() => {
      el.focus();
      const pos = (before + token).length;
      el.setSelectionRange(pos, pos);
    });
  }

  return (
    <div className="relative">
      <textarea
        ref={ref}
        autoFocus={autoFocus}
        value={value}
        placeholder={placeholder}
        onChange={(e) => { onChange(e.target.value); detect(e.target.value, e.target.selectionStart); }}
        onKeyDown={(e) => {
          if (matches.length) {
            if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % matches.length); return; }
            if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a - 1 + matches.length) % matches.length); return; }
            if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); insert(matches[active]); return; }
            if (e.key === "Escape") { setQuery(null); return; }
          }
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && onSubmit) {
            e.preventDefault();
            onSubmit();
          }
        }}
        className={cn("min-h-20 w-full resize-y rounded-md border border-input bg-card px-3 py-2 text-sm placeholder:text-muted-foreground focus-visible:border-ring", className)}
      />
      {matches.length > 0 && (
        <div className="absolute bottom-full left-2 z-20 mb-1 w-56 rounded-lg border bg-popover p-1 shadow-lg" role="listbox">
          {matches.map((m, i) => (
            <button
              key={m.user.id}
              type="button"
              onMouseDown={(e) => { e.preventDefault(); insert(m); }}
              className={cn("flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm", i === active && "bg-accent")}
            >
              <Avatar name={m.user.full_name} color={m.user.avatar_color} size={18} /> {m.user.full_name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

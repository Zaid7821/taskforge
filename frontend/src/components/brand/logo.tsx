import { cn } from "@/lib/utils";

export function Logo({ className, withText = true }: { className?: string; withText?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2" />
        <path d="M12 2a10 10 0 0 1 10 10" fill="none" stroke="var(--primary)" strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="12" cy="12" r="3.5" fill="var(--primary)" />
      </svg>
      {withText && <span>Orbit</span>}
    </span>
  );
}

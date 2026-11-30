import { Logo } from "@/components/brand/logo";
import { CheckCircle2 } from "lucide-react";

const points = [
  "Issues, boards, sprints and backlogs in one fast workspace",
  "Configurable workflows enforced by the server, not just the UI",
  "AI that drafts tasks and summaries — and never changes work without your OK",
];

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <Logo />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">{children}</div>
        <p className="text-xs text-muted-foreground">© aionos. Built for teams that ship.</p>
      </div>
      <div className="relative hidden overflow-hidden border-l bg-sidebar lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,color-mix(in_oklch,var(--primary)_18%,transparent),transparent_60%)]" />
        <div className="relative flex h-full flex-col justify-center px-14">
          <h2 className="max-w-md text-3xl font-semibold tracking-tight">Plan less. Ship more.</h2>
          <p className="mt-3 max-w-md text-muted-foreground">
            aionos combines the depth of an enterprise tracker with the speed of a keyboard-first tool.
          </p>
          <ul className="mt-8 space-y-3">
            {points.map((p) => (
              <li key={p} className="flex items-start gap-2.5 text-sm">
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" />
                {p}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { ChevronRight, LogOut, Menu, Monitor, Moon, Plus, Search, Sparkles, Sun, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Avatar, Kbd } from "@/components/ui/misc";
import { Tooltip } from "@/components/ui/tooltip";
import { NotificationsButton } from "@/components/shell/notifications";
import { post } from "@/lib/api";
import { useSession, useWorkspace } from "@/lib/session";
import { useUI } from "@/stores/ui";

const SECTION_LABELS: Record<string, string> = {
  home: "Home",
  "my-work": "My Work",
  inbox: "Inbox",
  issues: "Issues",
  projects: "Projects",
  teams: "Teams",
  goals: "Goals",
  reports: "Reports",
  settings: "Settings",
  board: "Board",
  backlog: "Backlog",
  sprints: "Sprints",
  overview: "Overview",
};

function Breadcrumbs() {
  const pathname = usePathname();
  const { base, ws } = useWorkspace();
  const parts = pathname.slice(base.length).split("/").filter(Boolean);
  const crumbs: { label: string; href: string }[] = [{ label: ws.name, href: `${base}/home` }];
  let href = base;
  parts.forEach((part) => {
    href += `/${part}`;
    crumbs.push({ label: SECTION_LABELS[part] ?? decodeURIComponent(part), href });
  });
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1 text-[13px]">
      {crumbs.map((c, i) => (
        <span key={c.href} className="flex min-w-0 items-center gap-1">
          {i > 0 && <ChevronRight className="size-3.5 shrink-0 text-muted-foreground" />}
          {i === crumbs.length - 1 ? (
            <span className="truncate font-medium" aria-current="page">{c.label}</span>
          ) : (
            <Link href={c.href} className="truncate text-muted-foreground hover:text-foreground">{c.label}</Link>
          )}
        </span>
      ))}
    </nav>
  );
}

function UserMenu() {
  const session = useSession();
  const { theme, setTheme } = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { base } = useWorkspace();
  const user = session.data?.user;

  async function signOut() {
    await post("/auth/logout").catch(() => undefined);
    qc.clear();
    router.replace("/login");
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="rounded-full" aria-label="Account menu">
          <Avatar name={user?.full_name} color={user?.avatar_color} size={28} />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="text-foreground">
          <div className="font-medium">{user?.full_name}</div>
          <div className="truncate text-xs font-normal text-muted-foreground">{user?.email}</div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => router.push(`${base}/settings?tab=profile`)}>
          <User /> Profile
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Theme</DropdownMenuLabel>
        {([["light", Sun, "Light"], ["dark", Moon, "Dark"], ["system", Monitor, "System"]] as const).map(([t, Icon, label]) => (
          <DropdownMenuItem key={t} onSelect={() => setTheme(t)}>
            <Icon /> {label} {theme === t && <span className="ml-auto text-xs text-primary">●</span>}
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={signOut}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Topbar() {
  const { setCommandOpen, openQuickCreate, setAiOpen, toggleSidebar } = useUI();
  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b bg-background/80 px-3 backdrop-blur md:px-4">
      <Button variant="ghost" size="icon-sm" className="md:hidden" onClick={toggleSidebar} aria-label="Open navigation">
        <Menu />
      </Button>
      <div className="min-w-0 flex-1">
        <Breadcrumbs />
      </div>
      <button
        onClick={() => setCommandOpen(true)}
        className="hidden h-8 w-64 items-center gap-2 rounded-md border bg-card px-2.5 text-sm text-muted-foreground shadow-xs hover:bg-accent lg:flex"
      >
        <Search className="size-3.5" />
        <span className="flex-1 text-left">Search or jump to…</span>
        <Kbd>⌘K</Kbd>
      </button>
      <Button variant="ghost" size="icon-sm" className="lg:hidden" onClick={() => setCommandOpen(true)} aria-label="Search">
        <Search />
      </Button>
      <Tooltip content="Ask aionos AI (Shift+A)">
        <Button variant="ghost" size="icon-sm" onClick={() => setAiOpen(true)} aria-label="Open AI assistant">
          <Sparkles className="text-primary" />
        </Button>
      </Tooltip>
      <Tooltip content="New issue (C)">
        <Button size="sm" onClick={() => openQuickCreate()} aria-label="Create issue">
          <Plus /> <span className="hidden sm:inline">Create</span>
        </Button>
      </Tooltip>
      <NotificationsButton />
      <UserMenu />
    </header>
  );
}

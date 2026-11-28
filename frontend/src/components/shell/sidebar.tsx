"use client";

import Link from "next/link";
import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Check,
  ChevronsUpDown,
  CircleUser,
  FolderKanban,
  Home,
  Inbox,
  ListTodo,
  Plus,
  Settings,
  Target,
  Users,
} from "lucide-react";
import { Logo } from "@/components/brand/logo";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { get } from "@/lib/api";
import { useProjects } from "@/lib/hooks";
import { useSession, useWorkspace } from "@/lib/session";
import type { Workspace } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useUI } from "@/stores/ui";

function NavItem({ href, icon: Icon, label, badge, exact }: {
  href: string; icon: typeof Home; label: string; badge?: number; exact?: boolean;
}) {
  const pathname = usePathname();
  const active = exact ? pathname === href : pathname === href || pathname.startsWith(href + "/");
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] text-sidebar-foreground transition-colors hover:bg-sidebar-active hover:text-foreground",
        active && "bg-sidebar-active font-medium text-foreground",
      )}
    >
      <Icon className="size-4 shrink-0 opacity-80" />
      <span className="flex-1 truncate">{label}</span>
      {!!badge && (
        <span className="rounded-full bg-primary px-1.5 text-[10px] font-semibold leading-4 text-primary-foreground">{badge > 99 ? "99+" : badge}</span>
      )}
    </Link>
  );
}

function WorkspaceSwitcher() {
  const { org, ws } = useWorkspace();
  const router = useRouter();
  const session = useSession();
  const orgs = session.data?.organizations ?? [];
  const workspaces = useQuery({
    queryKey: ["workspaces", org.id],
    queryFn: () => get<Workspace[]>(`/orgs/${org.id}/workspaces`),
  });

  async function switchOrg(orgId: string, slug: string) {
    const list = await get<Workspace[]>(`/orgs/${orgId}/workspaces`);
    if (list[0]) router.push(`/${slug}/${list[0].slug}/home`);
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-sidebar-active">
          <span className="flex size-6 shrink-0 items-center justify-center rounded-md bg-primary text-[11px] font-bold text-primary-foreground">
            {org.name.slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-semibold">{org.name}</span>
            <span className="block truncate text-[11px] text-muted-foreground">{ws.name}</span>
          </span>
          <ChevronsUpDown className="size-3.5 text-muted-foreground" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60" align="start">
        <DropdownMenuLabel>Workspaces in {org.name}</DropdownMenuLabel>
        {workspaces.data?.map((w) => (
          <DropdownMenuItem key={w.id} onSelect={() => router.push(`/${org.slug}/${w.slug}/home`)}>
            <span className="flex-1">{w.name}</span>
            {w.id === ws.id && <Check className="text-primary" />}
          </DropdownMenuItem>
        ))}
        {orgs.length > 1 && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuLabel>Organizations</DropdownMenuLabel>
            {orgs.map((o) => (
              <DropdownMenuItem key={o.id} onSelect={() => o.id !== org.id && switchOrg(o.id, o.slug)}>
                <span className="flex-1">{o.name}</span>
                {o.id === org.id && <Check className="text-primary" />}
              </DropdownMenuItem>
            ))}
          </>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => router.push("/onboarding")}>
          <Plus /> New organization
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Sidebar() {
  const { base, ws } = useWorkspace();
  const projects = useProjects(ws.id);
  const pathname = usePathname();
  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => get<{ count: number }>("/notifications/unread-count"),
    refetchInterval: 60_000,
  });
  const openQuickCreate = useUI((s) => s.openQuickCreate);
  const mobileOpen = useUI((s) => s.sidebarCollapsed);
  const toggle = useUI((s) => s.toggleSidebar);

  // Close the mobile drawer whenever the route changes.
  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    if (mobileOpen) toggle();
  }

  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-40 bg-black/40 md:hidden" onClick={toggle} aria-hidden />}
    <aside
      className={cn(
        "w-60 shrink-0 flex-col border-r bg-sidebar md:flex",
        mobileOpen ? "fixed inset-y-0 left-0 z-50 flex shadow-2xl" : "hidden",
      )}
      aria-label="Main navigation"
    >
      <div className="flex h-12 items-center px-3">
        <Logo className="text-[15px]" />
      </div>
      <div className="px-2">
        <WorkspaceSwitcher />
      </div>
      <nav className="mt-2 flex-1 space-y-0.5 overflow-y-auto px-2 pb-4">
        <NavItem href={`${base}/home`} icon={Home} label="Home" />
        <NavItem href={`${base}/my-work`} icon={CircleUser} label="My Work" />
        <NavItem href={`${base}/inbox`} icon={Inbox} label="Inbox" badge={unread.data?.count} />
        <NavItem href={`${base}/issues`} icon={ListTodo} label="Issues" />
        <NavItem href={`${base}/projects`} icon={FolderKanban} label="Projects" exact />
        <div className="ml-3 space-y-0.5 border-l pl-2">
          {projects.data?.map((p) => {
            const href = `${base}/projects/${p.key}`;
            const active = pathname.startsWith(href + "/") || pathname === href;
            return (
              <Link
                key={p.id}
                href={`${href}/${p.template === "scrum" ? "board" : "board"}`}
                className={cn(
                  "flex h-7 items-center gap-2 rounded-md px-2 text-[13px] text-sidebar-foreground hover:bg-sidebar-active hover:text-foreground",
                  active && "bg-sidebar-active font-medium text-foreground",
                )}
              >
                <span className="size-2 shrink-0 rounded-sm" style={{ background: p.color }} />
                <span className="truncate">{p.name}</span>
              </Link>
            );
          })}
          <Link href={`${base}/projects?new=1`} className="flex h-7 items-center gap-2 rounded-md px-2 text-[13px] text-muted-foreground hover:bg-sidebar-active hover:text-foreground">
            <Plus className="size-3.5" /> New project
          </Link>
        </div>
        <NavItem href={`${base}/teams`} icon={Users} label="Teams" />
        <NavItem href={`${base}/goals`} icon={Target} label="Goals" />
        <NavItem href={`${base}/reports`} icon={BarChart3} label="Reports" />
        <NavItem href={`${base}/settings`} icon={Settings} label="Settings" />
      </nav>
      <div className="border-t p-2">
        <button
          onClick={() => openQuickCreate()}
          className="flex h-8 w-full items-center justify-center gap-2 rounded-md bg-primary text-[13px] font-medium text-primary-foreground hover:bg-primary/90"
        >
          <Plus className="size-4" /> New issue
          <kbd className="ml-1 rounded bg-white/20 px-1 text-[10px]">C</kbd>
        </button>
      </div>
    </aside>
    </>
  );
}

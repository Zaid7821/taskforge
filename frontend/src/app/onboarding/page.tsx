"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, Copy, Sparkles } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Card } from "@/components/ui/misc";
import { errorMessage, get, post } from "@/lib/api";
import type { Invitation, OrgSummary, Workspace } from "@/lib/types";
import { cn } from "@/lib/utils";

type Step = "org" | "sample" | "invite";

export default function OnboardingPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [step, setStep] = useState<Step>("org");
  const [orgName, setOrgName] = useState("");
  const [wsName, setWsName] = useState("Engineering");
  const [org, setOrg] = useState<OrgSummary | null>(null);
  const [ws, setWs] = useState<Workspace | null>(null);
  const [emails, setEmails] = useState("");
  const [links, setLinks] = useState<{ email: string; url: string }[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function createOrg(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const created = await post<OrgSummary>("/orgs", { name: orgName, workspace_name: wsName });
      const [first] = await get<Workspace[]>(`/orgs/${created.id}/workspaces`);
      setOrg(created);
      setWs(first);
      await qc.invalidateQueries({ queryKey: ["session"] });
      setStep("sample");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function loadSample(load: boolean) {
    if (load && ws) {
      setLoading(true);
      try {
        await post(`/workspaces/${ws.id}/sample-project`);
        toast.success("Sample project created");
      } catch (err) {
        toast.error(errorMessage(err));
      } finally {
        setLoading(false);
      }
    }
    setStep("invite");
  }

  async function sendInvites(e: React.FormEvent) {
    e.preventDefault();
    if (!org || !ws) return;
    const list = emails.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean);
    setLoading(true);
    const created: { email: string; url: string }[] = [];
    for (const email of list) {
      try {
        const inv = await post<Invitation>(`/orgs/${org.id}/invitations`, { email, role: "member", workspace_id: ws.id });
        created.push({ email, url: `${window.location.origin}${inv.accept_path}` });
      } catch (err) {
        toast.error(`${email}: ${errorMessage(err)}`);
      }
    }
    setLinks(created);
    setLoading(false);
    if (!created.length) finish();
  }

  function finish() {
    if (org && ws) router.replace(`/${org.slug}/${ws.slug}/home`);
  }

  const steps: Step[] = ["org", "sample", "invite"];
  return (
    <div className="min-h-dvh bg-sidebar px-4 py-10">
      <div className="mx-auto max-w-lg">
        <Logo />
        <ol className="mt-8 flex gap-2" aria-label="Progress">
          {steps.map((s, i) => (
            <li key={s} className={cn("h-1 flex-1 rounded-full", steps.indexOf(step) >= i ? "bg-primary" : "bg-border")} />
          ))}
        </ol>
        <Card className="mt-6 p-6">
          {step === "org" && (
            <form onSubmit={createOrg} className="grid gap-4">
              <div>
                <h1 className="text-xl font-semibold">Set up your organization</h1>
                <p className="mt-1 text-sm text-muted-foreground">Organizations hold your workspaces, members and billing boundary.</p>
              </div>
              <Field label="Organization name" htmlFor="org">
                <Input id="org" required minLength={2} value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Acme Inc." autoFocus />
              </Field>
              <Field label="First workspace" htmlFor="ws" hint="Workspaces group related projects and teams.">
                <Input id="ws" required minLength={2} value={wsName} onChange={(e) => setWsName(e.target.value)} />
              </Field>
              {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
              <Button type="submit" loading={loading}>Continue</Button>
            </form>
          )}
          {step === "sample" && (
            <div className="grid gap-4">
              <div>
                <h1 className="flex items-center gap-2 text-xl font-semibold">
                  <Sparkles className="size-5 text-primary" /> Start with a sample project?
                </h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  We’ll create a fully editable Scrum project with epics, stories, bugs, a sprint in progress and history,
                  so boards and reports have something to show. You can archive it any time.
                </p>
              </div>
              <div className="flex gap-2">
                <Button onClick={() => loadSample(true)} loading={loading}>Create sample project</Button>
                <Button variant="ghost" onClick={() => loadSample(false)} disabled={loading}>Start empty</Button>
              </div>
            </div>
          )}
          {step === "invite" && (
            <div className="grid gap-4">
              <div>
                <h1 className="text-xl font-semibold">Invite your team</h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  aionos generates a secure, single-use invite link for each person. Share it with them directly.
                </p>
              </div>
              {links.length === 0 ? (
                <form onSubmit={sendInvites} className="grid gap-3">
                  <Field label="Email addresses" htmlFor="emails" hint="Separate with commas or spaces.">
                    <Input id="emails" value={emails} onChange={(e) => setEmails(e.target.value)} placeholder="sam@acme.com, lee@acme.com" />
                  </Field>
                  <div className="flex gap-2">
                    <Button type="submit" loading={loading} disabled={!emails.trim()}>Create invites</Button>
                    <Button type="button" variant="ghost" onClick={finish}>Skip for now</Button>
                  </div>
                </form>
              ) : (
                <div className="grid gap-2">
                  {links.map((l) => (
                    <div key={l.email} className="flex items-center gap-2 rounded-md border px-3 py-2">
                      <Check className="size-4 text-success" />
                      <span className="flex-1 truncate text-sm">{l.email}</span>
                      <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard.writeText(l.url); toast.success("Link copied"); }}>
                        <Copy /> Copy link
                      </Button>
                    </div>
                  ))}
                  <Button className="mt-2" onClick={finish}>Go to workspace</Button>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

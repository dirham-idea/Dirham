import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { BuildingsIcon, CircleNotchIcon, UserPlusIcon, XIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { AuthLayout, AuthField } from "@/components/auth/auth-layout";
import { organizationsActions } from "@/actions/organizations";
import { extractErrorMessage } from "@/actions/api";

export const Route = createFileRoute("/onboarding")({
  component: OnboardingPage,
});

type Step = "org" | "invite";

function OnboardingPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>("org");
  const [orgName, setOrgName] = useState("");
  const [emailInput, setEmailInput] = useState("");
  const [emails, setEmails] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const createOrgMutation = useMutation({
    mutationFn: () => organizationsActions.createOrg(orgName),
    onSuccess: () => setStep("invite"),
    onError: (err) => setError(extractErrorMessage(err)),
  });

  const inviteMutation = useMutation({
    mutationFn: () => organizationsActions.inviteTeam(emails),
    onSuccess: () => navigate({ to: "/dashboard" }),
    onError: (err) => setError(extractErrorMessage(err)),
  });

  const addEmail = () => {
    const email = emailInput.trim().toLowerCase();
    if (!email || emails.includes(email)) return;
    setEmails((prev) => [...prev, email]);
    setEmailInput("");
  };

  if (step === "org") {
    return (
      <AuthLayout
        title="Create your organization"
        subtitle="Step 1 of 2 — you can rename this later"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setError(null);
            createOrgMutation.mutate();
          }}
          className="space-y-4"
        >
          <AuthField
            id="org_name"
            label="Organization name"
            icon={BuildingsIcon}
            placeholder="Acme Legal Team"
            required
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            autoFocus
          />

          {error && (
            <p className="text-sm text-destructive bg-destructive/10 rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          <Button
            type="submit"
            size="lg"
            className="w-full h-11 rounded-xl font-bold text-black"
            disabled={createOrgMutation.isPending}
          >
            {createOrgMutation.isPending && <CircleNotchIcon className="animate-spin" />}
            Continue
          </Button>
        </form>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Invite your team"
      subtitle="Step 2 of 2 — optional, you can invite people later from Settings"
    >
      <div className="space-y-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addEmail();
          }}
          className="flex gap-2"
        >
          <div className="flex-1">
            <AuthField
              id="invite_email"
              label="Teammate's email"
              icon={UserPlusIcon}
              type="email"
              placeholder="teammate@company.com"
              value={emailInput}
              onChange={(e) => setEmailInput(e.target.value)}
            />
          </div>
          <Button type="submit" variant="outline" className="self-end h-11">
            Add
          </Button>
        </form>

        {emails.length > 0 && (
          <ul className="space-y-1.5">
            {emails.map((email) => (
              <li
                key={email}
                className="flex items-center justify-between rounded-lg bg-muted px-3 py-2 text-sm"
              >
                {email}
                <button
                  type="button"
                  onClick={() => setEmails((prev) => prev.filter((e) => e !== email))}
                  className="text-muted-foreground hover:text-foreground"
                >
                  <XIcon className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        )}

        {error && (
          <p className="text-sm text-destructive bg-destructive/10 rounded-lg px-3 py-2">
            {error}
          </p>
        )}

        <div className="flex gap-3">
          <Button
            type="button"
            variant="outline"
            className="flex-1 h-11 rounded-xl"
            onClick={() => navigate({ to: "/dashboard" })}
            disabled={inviteMutation.isPending}
          >
            Skip for now
          </Button>
          <Button
            type="button"
            className="flex-1 h-11 rounded-xl font-bold text-black"
            onClick={() => inviteMutation.mutate()}
            disabled={inviteMutation.isPending || emails.length === 0}
          >
            {inviteMutation.isPending && <CircleNotchIcon className="animate-spin" />}
            Send invites
          </Button>
        </div>
      </div>
    </AuthLayout>
  );
}

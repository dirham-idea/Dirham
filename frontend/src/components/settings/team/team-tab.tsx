import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleNotchIcon, EnvelopeIcon, UserPlusIcon, UsersIcon, XIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { AuthField } from "@/components/auth/auth-layout";
import { organizationsActions, type OrgRole } from "@/actions/organizations";
import { extractErrorMessage } from "@/actions/api";

const ROLE_LABELS: Record<OrgRole, string> = {
  admin: "Admin",
  editor: "Editor",
  viewer: "Viewer",
};

function InviteDialog({ onInvited }: { onInvited: () => void }) {
  const [open, setOpen] = useState(false);
  const [emailInput, setEmailInput] = useState("");
  const [emails, setEmails] = useState<string[]>([]);
  const [role, setRole] = useState<OrgRole>("editor");

  const inviteMutation = useMutation({
    mutationFn: () => organizationsActions.inviteTeam(emails, role),
    onSuccess: (data) => {
      const added = data.results.filter((r) => r.status === "added").length;
      const invited = data.results.filter((r) => r.status === "invited").length;
      toast.success(
        [
          added > 0 && `${added} added directly`,
          invited > 0 && `${invited} invited`,
        ]
          .filter(Boolean)
          .join(", ") || "Invites sent"
      );
      setEmails([]);
      setEmailInput("");
      setOpen(false);
      onInvited();
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const addEmail = () => {
    const email = emailInput.trim().toLowerCase();
    if (!email || emails.includes(email)) return;
    setEmails((prev) => [...prev, email]);
    setEmailInput("");
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <UserPlusIcon className="size-4 mr-1.5" />
          Invite Member
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Invite team members</DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addEmail();
            }}
            className="flex gap-2 items-end"
          >
            <div className="flex-1">
              <AuthField
                id="invite_email"
                label="Email"
                icon={EnvelopeIcon}
                type="email"
                placeholder="teammate@company.com"
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
              />
            </div>
            <Button type="submit" variant="outline">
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

          <div>
            <Label className="mb-2 block">Role</Label>
            <Select value={role} onValueChange={(v) => setRole(v as OrgRole)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="admin">Admin</SelectItem>
                <SelectItem value="editor">Editor</SelectItem>
                <SelectItem value="viewer">Viewer</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button
            onClick={() => inviteMutation.mutate()}
            disabled={emails.length === 0 || inviteMutation.isPending}
          >
            {inviteMutation.isPending && <CircleNotchIcon className="size-4 mr-1.5 animate-spin" />}
            Send invites
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function TeamTab() {
  const queryClient = useQueryClient();

  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });

  const { data: members, isLoading: membersLoading } = useQuery({
    queryKey: ["org", "members"],
    queryFn: organizationsActions.getMembers,
  });

  const { data: invites, isLoading: invitesLoading } = useQuery({
    queryKey: ["org", "invites"],
    queryFn: organizationsActions.getPendingInvites,
  });

  const isAdmin = org?.role === "admin";

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["org"] });
  };

  const changeRoleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: OrgRole }) =>
      organizationsActions.changeMemberRole(userId, role),
    onSuccess: invalidate,
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const removeMutation = useMutation({
    mutationFn: (userId: string) => organizationsActions.removeMember(userId),
    onSuccess: () => {
      toast.success("Member removed");
      invalidate();
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const cancelInviteMutation = useMutation({
    mutationFn: (inviteId: string) => organizationsActions.cancelInvite(inviteId),
    onSuccess: () => {
      toast.success("Invite cancelled");
      invalidate();
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  return (
    <div className="space-y-6">
      <div className="p-6 border rounded-xl shadow-island bg-card">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <UsersIcon className="size-5" />
            <h3 className="text-lg font-semibold">
              {org?.name || "Team Members"}
            </h3>
          </div>
          {isAdmin && <InviteDialog onInvited={invalidate} />}
        </div>

        <div className="space-y-3">
          {membersLoading && (
            <p className="text-sm text-muted-foreground">Loading members...</p>
          )}

          {members?.map((member) => (
            <div
              key={member.user_id}
              className="flex items-center justify-between p-4 border rounded-lg"
            >
              <div>
                <div className="font-medium">{member.full_name || "Unknown"}</div>
                <p className="text-sm text-muted-foreground">{member.email}</p>
              </div>
              <div className="flex items-center gap-3">
                {isAdmin ? (
                  <Select
                    value={member.role}
                    onValueChange={(v) =>
                      changeRoleMutation.mutate({ userId: member.user_id, role: v as OrgRole })
                    }
                  >
                    <SelectTrigger className="w-28 h-8">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="admin">Admin</SelectItem>
                      <SelectItem value="editor">Editor</SelectItem>
                      <SelectItem value="viewer">Viewer</SelectItem>
                    </SelectContent>
                  </Select>
                ) : (
                  <span className="text-sm px-3 py-1 rounded-full bg-primary/10 text-primary">
                    {ROLE_LABELS[member.role]}
                  </span>
                )}
                {isAdmin && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => removeMutation.mutate(member.user_id)}
                    disabled={removeMutation.isPending}
                  >
                    Remove
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {isAdmin && !invitesLoading && invites && invites.length > 0 && (
        <div className="p-6 border rounded-xl shadow-island bg-card">
          <h3 className="text-lg font-semibold mb-4">Pending Invites</h3>
          <div className="space-y-3">
            {invites.map((invite) => (
              <div
                key={invite.id}
                className="flex items-center justify-between p-4 border rounded-lg"
              >
                <div>
                  <div className="font-medium">{invite.email}</div>
                  <p className="text-sm text-muted-foreground">Invited</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-sm px-3 py-1 rounded-full bg-muted text-muted-foreground">
                    {ROLE_LABELS[invite.role]}
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => cancelInviteMutation.mutate(invite.id)}
                    disabled={cancelInviteMutation.isPending}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

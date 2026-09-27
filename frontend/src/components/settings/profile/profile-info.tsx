import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { BriefcaseIcon, BuildingsIcon } from "@phosphor-icons/react";
import { updateProfile } from "@/actions/auth";
import { extractErrorMessage } from "@/actions/api";
import { organizationsActions } from "@/actions/organizations";
import { currentUserQueryOptions } from "@/routes/(app)/route";

export function ProfileInfo() {
  const queryClient = useQueryClient();
  const { data: user } = useQuery(currentUserQueryOptions);
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });

  const [fullName, setFullName] = useState("");
  useEffect(() => {
    if (user) setFullName(user.full_name);
  }, [user]);
  const dirty = !!user && fullName.trim() !== user.full_name;

  const mutation = useMutation({
    mutationFn: () => updateProfile(fullName.trim()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: currentUserQueryOptions.queryKey });
      toast.success("Profile updated");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't update profile");
    },
  });

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h3 className="text-lg font-semibold mb-6">Profile Information</h3>
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-6">
          <div>
            <Label className="mb-2 block">Full Name</Label>
            <Input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div>
            <Label className="mb-2 block">Email Address</Label>
            {/* Not editable here — it's the unique login identifier and
                changing it would need re-verification we don't have. */}
            <Input value={user?.email ?? ""} type="email" disabled />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-6">
          <div>
            <Label className="mb-2 block">Role</Label>
            <div className="flex items-center gap-2 px-3 py-2 border rounded-md bg-muted/50">
              <BriefcaseIcon className="size-4 text-muted-foreground" />
              <span className="capitalize">{org?.role ?? "—"}</span>
            </div>
          </div>
          <div>
            <Label className="mb-2 block">Organization</Label>
            <div className="flex items-center gap-2 px-3 py-2 border rounded-md bg-muted/50">
              <BuildingsIcon className="size-4 text-muted-foreground" />
              <span>{org?.name ?? "—"}</span>
            </div>
          </div>
        </div>

        <div className="flex gap-3 justify-end pt-4">
          <Button
            variant="outline"
            disabled={!dirty}
            onClick={() => user && setFullName(user.full_name)}
          >
            Cancel
          </Button>
          <Button
            disabled={!dirty || !fullName.trim() || mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            {mutation.isPending ? "Saving…" : "Save Changes"}
          </Button>
        </div>
      </div>
    </div>
  );
}

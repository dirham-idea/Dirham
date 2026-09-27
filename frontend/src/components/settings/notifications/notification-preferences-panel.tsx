import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellIcon } from "@phosphor-icons/react";
import {
  notificationsActions,
  type NotificationPreferences,
} from "@/actions/notifications";

const ITEMS: { key: keyof NotificationPreferences; title: string; description: string }[] = [
  {
    key: "contract_updates",
    title: "Contract Updates",
    description: "Mentions, status changes, and processing results on contracts",
  },
  {
    key: "policy_changes",
    title: "Policy Changes",
    description: "Get notified when policies are created or modified",
  },
  {
    key: "approval_requests",
    title: "Approval Requests",
    description: "Reviewer assignments and approval decisions",
  },
  {
    key: "weekly_summary",
    title: "Weekly Summary",
    description: "Get a weekly digest of your contract activity",
  },
];

export function NotificationPreferencesPanel() {
  const queryClient = useQueryClient();

  const { data: prefs, isLoading } = useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: notificationsActions.getPreferences,
  });

  const updateMutation = useMutation({
    mutationFn: (patch: Partial<NotificationPreferences>) =>
      notificationsActions.updatePreferences(patch),
    onSuccess: (updated) => {
      queryClient.setQueryData(["notifications", "preferences"], updated);
    },
  });

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex items-center gap-3 mb-6">
        <BellIcon className="size-5" />
        <h3 className="text-lg font-semibold">Notifications</h3>
      </div>

      {isLoading && <p className="text-sm text-muted-foreground">Loading preferences...</p>}

      <div className="space-y-4">
        {prefs &&
          ITEMS.map((item) => (
            <div
              key={item.key}
              className="flex items-start justify-between p-4 border rounded-lg"
            >
              <div>
                <div className="font-medium">{item.title}</div>
                <p className="text-sm text-muted-foreground mt-1">{item.description}</p>
              </div>
              <input
                type="checkbox"
                checked={prefs[item.key]}
                onChange={(e) => updateMutation.mutate({ [item.key]: e.target.checked })}
                className="mt-1 size-4 cursor-pointer"
              />
            </div>
          ))}
      </div>
    </div>
  );
}

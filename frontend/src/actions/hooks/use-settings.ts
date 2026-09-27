import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import { settingsActions, type OrgSettings, type UserSettings } from "../settings";

export const settingsKeys = {
  user: ["settings", "me"] as const,
  org: ["settings", "org"] as const,
};

export function useUserSettings() {
  return useQuery({
    queryKey: settingsKeys.user,
    queryFn: settingsActions.getUserSettings,
  });
}

export function useUpdateUserSettings() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<UserSettings>) =>
      settingsActions.updateUserSettings(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: settingsKeys.user });
      toast.success("Preferences saved");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't save preferences");
    },
  });
}

export function useOrgSettings() {
  return useQuery({
    queryKey: settingsKeys.org,
    queryFn: settingsActions.getOrgSettings,
  });
}

export function useUpdateOrgSettings() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<OrgSettings>) =>
      settingsActions.updateOrgSettings(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: settingsKeys.org });
      toast.success("Defaults saved");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't save defaults");
    },
  });
}

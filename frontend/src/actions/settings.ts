import { api } from "./api";

export interface UserSettings {
  language: string;
  timezone: string;
}

export interface OrgSettings {
  default_policy_id: string | null;
  approval_workflow: string;
  retention_days: number;
  require_decisions_on_critical: boolean;
}

export const settingsActions = {
  getUserSettings(): Promise<UserSettings> {
    return api.get<UserSettings>("/settings/me");
  },

  updateUserSettings(data: Partial<UserSettings>): Promise<UserSettings> {
    return api.patch<UserSettings>("/settings/me", data);
  },

  getOrgSettings(): Promise<OrgSettings> {
    return api.get<OrgSettings>("/settings/org");
  },

  // Admin-only on the server — a non-admin PATCH gets a 403.
  updateOrgSettings(data: Partial<OrgSettings>): Promise<OrgSettings> {
    return api.patch<OrgSettings>("/settings/org", data);
  },
};

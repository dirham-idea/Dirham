import { api } from "./api";

export interface NotificationEntry {
  id: string;
  type: string;
  body: string;
  link: string | null;
  read: boolean;
  created_at: string;
}

export interface NotificationInbox {
  notifications: NotificationEntry[];
  unread_count: number;
}

export interface NotificationPreferences {
  contract_updates: boolean;
  policy_changes: boolean;
  approval_requests: boolean;
  weekly_summary: boolean;
}

export const notificationsActions = {
  getInbox(): Promise<NotificationInbox> {
    return api.get<NotificationInbox>("/notifications/");
  },

  markRead(id: string): Promise<NotificationEntry> {
    return api.put<NotificationEntry>(`/notifications/${id}/read`, {});
  },

  markAllRead(): Promise<{ marked_read: number }> {
    return api.put<{ marked_read: number }>("/notifications/read-all", {});
  },

  getPreferences(): Promise<NotificationPreferences> {
    return api.get<NotificationPreferences>("/notifications/preferences");
  },

  updatePreferences(
    prefs: Partial<NotificationPreferences>
  ): Promise<NotificationPreferences> {
    return api.put<NotificationPreferences>("/notifications/preferences", prefs);
  },
};

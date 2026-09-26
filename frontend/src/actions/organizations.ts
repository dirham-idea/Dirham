import { api } from "./api";

export type OrgRole = "admin" | "editor" | "viewer";

export interface Organization {
  id: string;
  name: string;
  role: OrgRole;
}

export interface InviteResult {
  email: string;
  status: "invited" | "added" | "already_member" | "already_invited";
}

export interface Member {
  user_id: string;
  role: OrgRole;
  email: string | null;
  full_name: string | null;
}

export interface PendingInvite {
  id: string;
  email: string;
  role: OrgRole;
  invited_by: string;
}

export const organizationsActions = {
  getMyOrg(): Promise<Organization> {
    return api.get<Organization>("/organizations/me");
  },

  createOrg(name: string): Promise<Organization> {
    return api.post<Organization>("/organizations", { name });
  },

  inviteTeam(
    emails: string[],
    role: OrgRole = "editor"
  ): Promise<{ org_id: string; results: InviteResult[] }> {
    return api.post("/organizations/invites", { emails, role });
  },

  getMembers(): Promise<Member[]> {
    return api.get<Member[]>("/organizations/members");
  },

  changeMemberRole(userId: string, role: OrgRole): Promise<Member> {
    return api.put<Member>(`/organizations/members/${userId}`, { role });
  },

  removeMember(userId: string): Promise<{ status: string }> {
    return api.delete<{ status: string }>(`/organizations/members/${userId}`);
  },

  getPendingInvites(): Promise<PendingInvite[]> {
    return api.get<PendingInvite[]>("/organizations/invites");
  },

  cancelInvite(inviteId: string): Promise<{ status: string }> {
    return api.delete<{ status: string }>(`/organizations/invites/${inviteId}`);
  },
};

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
};

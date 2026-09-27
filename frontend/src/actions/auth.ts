import { api } from "./api";

export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
  // True when registration auto-joined an existing org via a pending
  // invite — used to skip onboarding's "create your organization" step.
  joined_org?: boolean;
}

export interface RegisterPayload {
  email: string;
  password: string;
  full_name: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export function register(payload: RegisterPayload): Promise<User> {
  return api.post<User>("/auth/register", payload);
}

export function login(payload: LoginPayload): Promise<User> {
  return api.post<User>("/auth/login", payload);
}

export function logout(): Promise<{ status: string }> {
  return api.post<{ status: string }>("/auth/logout");
}

export function me(): Promise<User> {
  return api.get<User>("/auth/me");
}

export function updateProfile(fullName: string): Promise<User> {
  return api.patch<User>("/auth/me", { full_name: fullName });
}

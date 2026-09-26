import { api } from "./api";

export interface Comment {
  id: string;
  contract_id: string;
  author_id: string;
  text: string;
  clause_id: string | null;
  resolved: boolean;
  created_at: string;
}

export const commentsActions = {
  list(contractId: string): Promise<Comment[]> {
    return api.get<Comment[]>(`/contract/${contractId}/comments`);
  },

  create(contractId: string, text: string, clauseId?: string): Promise<Comment> {
    return api.post<Comment>(`/contract/${contractId}/comments`, {
      text,
      clause_id: clauseId ?? null,
    });
  },

  resolve(commentId: string): Promise<Comment> {
    return api.put<Comment>(`/comments/${commentId}/resolve`, {});
  },

  remove(commentId: string): Promise<{ status: string }> {
    return api.delete<{ status: string }>(`/comments/${commentId}`);
  },
};

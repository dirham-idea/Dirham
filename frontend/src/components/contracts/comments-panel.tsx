import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ChatIcon, CheckCircleIcon, PaperPlaneTiltIcon, TrashIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useConfirm } from "@/components/ui/confirm";
import { commentsActions } from "@/actions/comments";
import { extractErrorMessage } from "@/actions/api";
import { currentUserQueryOptions } from "@/routes/(app)/route";

interface CommentsPanelProps {
  contractId: string;
}

export function CommentsPanel({ contractId }: CommentsPanelProps) {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");

  const { data: currentUser } = useQuery(currentUserQueryOptions);

  const { data: comments, isLoading } = useQuery({
    queryKey: ["comments", contractId],
    queryFn: () => commentsActions.list(contractId),
  });

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["comments", contractId] });

  const createMutation = useMutation({
    mutationFn: () => commentsActions.create(contractId, text.trim()),
    onSuccess: () => {
      setText("");
      invalidate();
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const resolveMutation = useMutation({
    mutationFn: (commentId: string) => commentsActions.resolve(commentId),
    onSuccess: invalidate,
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: (commentId: string) => commentsActions.remove(commentId),
    onSuccess: invalidate,
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const { confirm, confirmDialog } = useConfirm({
    title: "Delete this comment?",
    description: "It is removed for everyone on the contract. This can't be undone.",
    confirmLabel: "Delete comment",
    destructive: true,
  });

  const askDelete = async (commentId: string) => {
    if (await confirm()) deleteMutation.mutate(commentId);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    createMutation.mutate();
  };

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      {confirmDialog}
      <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
        <ChatIcon className="size-5 text-primary" />
        Comments
        {comments && (
          <span className="text-sm font-normal text-muted-foreground">
            ({comments.length})
          </span>
        )}
      </h3>

      <form onSubmit={handleSubmit} className="flex gap-2 items-end mb-6">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Add a comment..."
          className="min-h-[44px]"
        />
        <Button type="submit" disabled={!text.trim() || createMutation.isPending}>
          <PaperPlaneTiltIcon className="size-4" />
        </Button>
      </form>

      {isLoading && (
        <p className="text-sm text-muted-foreground">Loading comments...</p>
      )}

      {!isLoading && comments?.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No comments yet. Start the discussion.
        </p>
      )}

      <div className="space-y-3">
        {comments?.map((comment) => (
          <div
            key={comment.id}
            className={`p-4 border rounded-lg ${
              comment.resolved ? "bg-muted/40 opacity-70" : "bg-card"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <p className="text-sm flex-1 whitespace-pre-wrap">{comment.text}</p>
              <div className="flex items-center gap-1 shrink-0">
                {!comment.resolved && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7"
                    title="Resolve"
                    onClick={() => resolveMutation.mutate(comment.id)}
                    disabled={resolveMutation.isPending}
                  >
                    <CheckCircleIcon className="size-4" />
                  </Button>
                )}
                {currentUser?.id === comment.author_id && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7 text-destructive"
                    title="Delete"
                    onClick={() => askDelete(comment.id)}
                    disabled={deleteMutation.isPending}
                  >
                    <TrashIcon className="size-4" />
                  </Button>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2 mt-2 text-xs text-muted-foreground">
              <span>{format(new Date(comment.created_at), "MMM d, yyyy 'at' h:mm a")}</span>
              {comment.resolved && (
                <span className="text-green-600 flex items-center gap-1">
                  <CheckCircleIcon className="size-3" /> Resolved
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

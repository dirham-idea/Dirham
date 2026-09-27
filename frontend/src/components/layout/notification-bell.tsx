import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { BellIcon, ChecksIcon } from "@phosphor-icons/react";
import { formatDistanceToNow } from "date-fns";
import { notificationsActions } from "@/actions/notifications";

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const { data } = useQuery({
    queryKey: ["notifications", "inbox"],
    queryFn: notificationsActions.getInbox,
    refetchInterval: 30_000,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => notificationsActions.markRead(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications", "inbox"] }),
  });

  const markAllReadMutation = useMutation({
    mutationFn: () => notificationsActions.markAllRead(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications", "inbox"] }),
  });

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const unreadCount = data?.unread_count ?? 0;

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((prev) => !prev)}
        className="relative flex items-center justify-center size-9 rounded-lg hover:bg-muted transition-colors"
      >
        <BellIcon className="size-4.5" />
        {unreadCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-1 rounded-full bg-destructive text-destructive-foreground text-[10px] font-medium flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-2 w-80 max-h-96 overflow-y-auto border rounded-xl shadow-island bg-card z-50">
          <div className="flex items-center justify-between p-3 border-b">
            <span className="text-sm font-semibold">Notifications</span>
            {unreadCount > 0 && (
              <button
                onClick={() => markAllReadMutation.mutate()}
                className="text-xs text-muted-foreground hover:text-foreground flex items-center gap-1"
              >
                <ChecksIcon className="size-3.5" />
                Mark all read
              </button>
            )}
          </div>

          {(!data || data.notifications.length === 0) && (
            <p className="p-4 text-sm text-muted-foreground text-center">No notifications yet.</p>
          )}

          <div className="divide-y">
            {data?.notifications.map((n) => (
              <button
                key={n.id}
                onClick={() => {
                  if (!n.read) markReadMutation.mutate(n.id);
                  setOpen(false);
                  if (n.link) navigate({ to: n.link });
                }}
                className={`w-full text-left p-3 text-sm hover:bg-muted/50 transition-colors ${
                  !n.read ? "bg-primary/5" : ""
                }`}
              >
                <p>{n.body}</p>
                <span className="text-xs text-muted-foreground">
                  {formatDistanceToNow(new Date(n.created_at), { addSuffix: true })}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

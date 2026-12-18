import { useCurrentHeader } from "@/stores/header";
import { Link } from "@tanstack/react-router";
import { CaretLeftIcon } from "@phosphor-icons/react";
import { NotificationBell } from "@/components/layout/notification-bell";

export function Header() {
  const title = useCurrentHeader();

  if (!title) return null;
  return (
    <header className="sticky top-0 left-0 right-0 pb-4 mb-2 z-10">
      <div className="flex items-center justify-between gap-4">
        {title.type === "back" ? (
          <Link
            to={title.backPath}
            className="flex items-center gap-1 mb-2 text-muted-foreground font-medium"
          >
            <CaretLeftIcon className="size-4 translate-y-px" />
            {title.back}
          </Link>
        ) : (
          <h1 className="text-xl font-title font-bold text-foreground mb-1 min-w-0 truncate" title={title.text}>
            {title.text}
          </h1>
        )}
        <NotificationBell />
      </div>
      <hr className="border-muted-foreground/20" />
      <div className="absolute inset-0 -bottom-4 bg-linear-to-b from-background to-transparent from-60% -z-10" />
    </header>
  );
}

import { createFileRoute, redirect } from "@tanstack/react-router";

// The law assistant is now part of the one assistant on /ai-chat; this
// address stays so old links and bookmarks still land somewhere.
export const Route = createFileRoute("/(app)/law-assistant")({
  beforeLoad: () => {
    throw redirect({ to: "/ai-chat", replace: true });
  },
});

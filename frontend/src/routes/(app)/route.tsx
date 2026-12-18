import { createFileRoute, Outlet, redirect } from "@tanstack/react-router";
import { queryOptions } from "@tanstack/react-query";
import { Navigation } from "@/components/layout/navigation";
import { Header } from "@/components/layout/Header";
import { me } from "@/actions/auth";

export const currentUserQueryOptions = queryOptions({
  queryKey: ["auth", "me"],
  queryFn: me,
  staleTime: 60_000,
  retry: false,
});

export const Route = createFileRoute("/(app)")({
  beforeLoad: async ({ context, location }) => {
    try {
      await context.queryClient.ensureQueryData(currentUserQueryOptions);
    } catch {
      throw redirect({
        to: "/login",
        search: { redirect: location.href },
      });
    }
  },
  component: RouteComponent,
});

function RouteComponent() {
  return (
    <div className="grid grid-cols-1 md:grid-cols-[auto_1fr] p-3 md:p-6 gap-6 h-dvh overflow-hidden max-w-[1600px] mx-auto">
      <Navigation />
      {/* bottom padding on phones keeps content clear of the tab bar */}
      <div className="overflow-y-auto relative min-w-0 md:pe-3 pb-24 md:pb-0">
        <Header />
        <Outlet />
      </div>
    </div>
  );
}

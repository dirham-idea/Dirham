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
    <div className="grid grid-cols-[auto_1fr] p-6 gap-6 h-screen overflow-hidden max-w-[1600px] mx-auto">
      <Navigation />
      <div className="overflow-y-auto relative pe-3">
        <Header />
        <Outlet />
      </div>
    </div>
  );
}

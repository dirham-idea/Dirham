import { Outlet, createRootRouteWithContext } from "@tanstack/react-router";
import { TanStackRouterDevtoolsPanel } from "@tanstack/react-router-devtools";
import { TanStackDevtools } from "@tanstack/react-devtools";
import { IconContext } from "@phosphor-icons/react";

import TanStackQueryDevtools from "../integrations/tanstack-query/devtools";
import { NotFound } from "./not-found";
import { RouteError } from "./error";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

import type { QueryClient } from "@tanstack/react-query";

interface MyRouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<MyRouterContext>()({
  component: () => (
    // App-wide Phosphor defaults (DESIGN.md → Iconography): 24px so unsized
    // icons keep the previous icon set's size (`size-*` classes still win), and
    // decorative by default — a meaningful icon passes `alt` + aria-hidden={false}.
    <IconContext.Provider
      value={{ size: 24, weight: "regular", mirrored: false, "aria-hidden": true }}
    >
      <TooltipProvider>
      <Outlet />
      <Toaster />
      <TanStackDevtools
        config={{
          position: "bottom-right",
          hideUntilHover: true,
        }}
        plugins={[
          {
            name: "Tanstack Router",
            render: <TanStackRouterDevtoolsPanel />,
          },
          TanStackQueryDevtools,
        ]}
      />
      </TooltipProvider>
    </IconContext.Provider>
  ),
  notFoundComponent: NotFound,
  errorComponent: RouteError,
});

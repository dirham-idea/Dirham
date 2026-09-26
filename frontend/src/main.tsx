import { StrictMode, useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider, createRouter } from "@tanstack/react-router";

import * as TanStackQueryProvider from "./integrations/tanstack-query/root-provider.tsx";
import { SplashScreen } from "./components/splash-screen.tsx";

// Import the generated route tree
import { routeTree } from "./routeTree.gen";

import "./styles.css";

// Create a new router instance

const TanStackQueryProviderContext = TanStackQueryProvider.getContext();
const router = createRouter({
  routeTree,
  context: {
    ...TanStackQueryProviderContext,
  },
  defaultPreload: "intent",
  scrollRestoration: true,
  defaultStructuralSharing: true,
  defaultPreloadStaleTime: 0,
});

// Register the router instance for type safety
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

const MIN_SPLASH_MS = 900;

function AppShell() {
  const [showSplash, setShowSplash] = useState(true);
  const [appReady, setAppReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const minDisplay = new Promise((resolve) => setTimeout(resolve, MIN_SPLASH_MS));

    Promise.all([router.load(), minDisplay]).then(() => {
      if (!cancelled) setAppReady(true);
    });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <RouterProvider router={router} />
      {showSplash && (
        <SplashScreen
          ready={appReady}
          onExitComplete={() => setShowSplash(false)}
        />
      )}
    </>
  );
}

// Render the app
const rootElement = document.getElementById("app");
if (rootElement && !rootElement.innerHTML) {
  const root = ReactDOM.createRoot(rootElement);
  root.render(
    <StrictMode>
      <TanStackQueryProvider.Provider {...TanStackQueryProviderContext}>
        <AppShell />
      </TanStackQueryProvider.Provider>
    </StrictMode>
  );
}

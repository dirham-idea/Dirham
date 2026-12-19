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

// A deploy replaces every hashed bundle, so a tab opened before it fails to
// load the next page it visits. Reload once to pick up the new build; the
// session flag stops a loop if the bundle is really missing.
window.addEventListener("vite:preloadError", (event) => {
  const KEY = "derham:reloaded-for-new-build";
  if (sessionStorage.getItem(KEY)) return;
  sessionStorage.setItem(KEY, "1");
  event.preventDefault();
  window.location.reload();
});
window.addEventListener("load", () => {
  // Loaded cleanly: a later deploy may reload again.
  setTimeout(() => sessionStorage.removeItem("derham:reloaded-for-new-build"), 10_000);
});

// Register the router instance for type safety
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

const MIN_SPLASH_MS = 900;
const SPLASH_SEEN_KEY = "derham:splash-seen";

// The splash plays once per browser session, never on every reload or
// deep link, and not at all for people who ask for reduced motion.
function shouldShowSplash() {
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
    return sessionStorage.getItem(SPLASH_SEEN_KEY) !== "1";
  } catch {
    return true;
  }
}

function AppShell() {
  const [showSplash, setShowSplash] = useState(shouldShowSplash);
  const [appReady, setAppReady] = useState(false);

  useEffect(() => {
    if (!showSplash) return;
    let cancelled = false;
    const minDisplay = new Promise((resolve) => setTimeout(resolve, MIN_SPLASH_MS));

    Promise.all([router.load(), minDisplay]).then(() => {
      if (!cancelled) setAppReady(true);
    });

    return () => {
      cancelled = true;
    };
    // run once on mount: showSplash only flips to false after this effect
  }, []);

  return (
    <>
      <RouterProvider router={router} />
      {showSplash && (
        <SplashScreen
          ready={appReady}
          onExitComplete={() => {
            try {
              sessionStorage.setItem(SPLASH_SEEN_KEY, "1");
            } catch {
              /* private mode: the splash simply plays again next load */
            }
            setShowSplash(false);
          }}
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

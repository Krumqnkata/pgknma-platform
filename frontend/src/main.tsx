import "./lib/storage-fallback"; // before everything that reads from the storage
import { createRoot } from "react-dom/client";
// Only families that switch to the Bulgarian letterforms under lang="bg" (the `locl` feature).
import "@fontsource-variable/commissioner/wght.css";
import "@fontsource-variable/sofia-sans/wght.css";
import "@fontsource-variable/sofia-sans/wght-italic.css";
import "@fontsource-variable/source-serif-4/wght.css";
import "@fontsource-variable/source-serif-4/wght-italic.css";
import App from "./App.tsx";
import "./index.css";
import "./styles/atom-one-dark.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { shouldRetry } from "./lib/query-retry";
import { keepPreviewStill } from "./lib/preview-frame";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Without internet the service worker still has the last answers, so the question is asked all the same.
      networkMode: "always",
      refetchOnReconnect: true,
      retry: shouldRetry,
    },
  },
});
keepPreviewStill();

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <App />
  </QueryClientProvider>
);

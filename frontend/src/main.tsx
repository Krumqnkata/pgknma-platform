import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import "./index.css";
import "./styles/atom-one-dark.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { keepPreviewStill } from "./lib/preview-frame";

const queryClient = new QueryClient();
keepPreviewStill();

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <App />
  </QueryClientProvider>
);

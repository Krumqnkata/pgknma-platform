import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { readFileSync } from "fs";

/** Packages that many pages share are kept in files of their own, so a new version of the site does not change them. */
const SHARED: Record<string, RegExp> = {
  "vendor-react": /node_modules\/(react|react-dom|react-router|react-router-dom|scheduler)\//,
  "vendor-query": /node_modules\/@tanstack\//,
  "vendor-icons": /node_modules\/lucide-react\//,
};

const CONTENT = path.resolve(import.meta.dirname, "../backend/blog/site_content.json");

/** robots.txt is changed in the admin and Django gives it. This file is for the time when Django does not answer. */
const robotsFile = (): Plugin => ({
  name: "robots-file",
  apply: "build",
  generateBundle() {
    this.emitFile({ type: "asset", fileName: "robots.txt", source: `${JSON.parse(readFileSync(CONTENT, "utf8")).robots.text}\n` });
  },
});

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendUrl = env.VITE_DEV_BACKEND_URL || "http://127.0.0.1:8000";

  return {
    server: {
      // Only this computer: a development server that the whole network can open can be made to run code.
      // Not "localhost": on Windows that is only the IPv6 address, and 127.0.0.1:5173 does not open.
      host: "127.0.0.1",
      // Django uses port 8000 locally. Keeping Vite on a separate port prevents
      // the frontend dev server from intercepting requests intended for the API.
      port: 5173,
      // The texts of the site are in backend/blog/site_content.json, which Django reads too.
      fs: { allow: [".."] },
      proxy: {
        "/api": { target: backendUrl, changeOrigin: true },
        "/files": { target: backendUrl, changeOrigin: true },
        "/valentines": { target: backendUrl, changeOrigin: true },
      },
    },
    plugins: [react(), robotsFile()],
    build: {
      // Phones from the last four or five years.
      target: ["es2020", "chrome87", "safari14", "firefox78", "edge88"],
      rollupOptions: {
        output: {
          manualChunks: (id: string) => Object.keys(SHARED).find((name) => SHARED[name].test(id)),
        },
      },
    },
    resolve: {
      alias: {
        "@site-content": CONTENT,
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
  };
});

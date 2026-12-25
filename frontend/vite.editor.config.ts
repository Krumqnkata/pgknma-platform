import { defineConfig } from "vite";
import path from "path";

/** The text editor of the admin, in two files that Django serves: `npm run build:editor`. */
export default defineConfig({
  publicDir: false,
  build: {
    outDir: "../backend/static/admin",
    emptyOutDir: false,
    target: "es2020",
    lib: { entry: path.resolve(__dirname, "src/admin-editor/admin.ts"), formats: ["iife"], name: "textEditorAdmin", fileName: () => "js/text_editor.js" },
    rollupOptions: { output: { assetFileNames: "css/text_editor[extname]" } },
  },
  define: { "process.env.NODE_ENV": '"production"' },
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Local-first: the dev server proxies /api to the FastAPI backend on 127.0.0.1.
// In production, FastAPI serves the built files in dist/ directly.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    chunkSizeWarningLimit: 4000, // Mol* is a large dependency; silence the warning.
  },
});

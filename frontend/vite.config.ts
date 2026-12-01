import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The UI talks to the FastAPI backend through /api (proxied in dev, so no CORS surprises).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Unit tests only; e2e/ holds the Playwright browser suite (`npm run e2e`).
  test: { include: ["src/**/*.test.{ts,tsx}"] },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});

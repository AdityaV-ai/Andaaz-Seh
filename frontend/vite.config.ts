/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const apiTarget = process.env.ANDAAZ_API_PROXY ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // In development the API is proxied, so the app can call /api/... on its own origin.
    proxy: { "/api": { target: apiTarget, changeOrigin: false } },
  },
  build: { target: "es2022", sourcemap: true },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});

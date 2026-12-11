import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vitest/config";

// In development the API runs separately (uvicorn on :8000) and Vite proxies /api to it.
export default defineConfig({
  plugins: [tailwindcss()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "es2022",
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
});

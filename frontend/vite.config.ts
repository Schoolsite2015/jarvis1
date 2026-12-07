/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import path from "path";

function resolveSessionToken(): string {
  if (process.env.VITE_JARVIS_SESSION_TOKEN) {
    return process.env.VITE_JARVIS_SESSION_TOKEN.trim();
  }
  const localAppData = process.env.LOCALAPPDATA || "";
  if (localAppData) {
    const tokenFile = path.join(localAppData, "JARVIS", "secrets", "session_token.txt");
    if (fs.existsSync(tokenFile)) {
      try {
        return fs.readFileSync(tokenFile, "utf-8").trim();
      } catch {
        // Fall back gracefully
      }
    }
  }
  return "";
}

export default defineConfig(({ command }) => ({
  plugins: [react()],
  define: {
    // Security Rule: Token is injected strictly into the local dev server in-memory,
    // and is NEVER baked into static production build bundles (frontend/dist).
    "import.meta.env.VITE_JARVIS_SESSION_TOKEN": JSON.stringify(
      command === "serve" ? resolveSessionToken() : ""
    ),
    "import.meta.env.VITE_API_BASE_URL": JSON.stringify(
      process.env.VITE_API_BASE_URL || ""
    ),
    "import.meta.env.VITE_WS_URL": JSON.stringify(
      process.env.VITE_WS_URL || ""
    ),
  },
  server: {
    host: "127.0.0.1",
    port: process.env.VITE_PORT ? parseInt(process.env.VITE_PORT, 10) : 5173,
    strictPort: true,
    allowedHosts: ["127.0.0.1", "localhost"],
  },
  build: {
    chunkSizeWarningLimit: 1000,
  },
  test: {
    maxWorkers: 1,
    fileParallelism: false,
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/setupTests.ts",
  },
}));

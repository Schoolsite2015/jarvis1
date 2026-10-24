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

export default defineConfig({
  plugins: [react()],
  define: {
    "import.meta.env.VITE_JARVIS_SESSION_TOKEN": JSON.stringify(resolveSessionToken()),
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    allowedHosts: ["127.0.0.1", "localhost"],
  },
  build: {
    chunkSizeWarningLimit: 1000,
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/setupTests.ts",
  },
});

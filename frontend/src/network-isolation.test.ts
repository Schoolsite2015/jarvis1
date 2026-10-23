import { describe, it, expect } from "vitest";
import * as fs from "node:fs";
import * as path from "node:path";

describe("Frontend Network Isolation (A8 Security Guarantee)", () => {
  it("ensures index.html contains ZERO external URLs (no CDN, fonts, or external resources)", () => {
    const indexPath = path.resolve(__dirname, "../index.html");
    const html = fs.readFileSync(indexPath, "utf-8");

    // Extract all src and href attributes
    const srcMatches = Array.from(html.matchAll(/src=["'](.*?)["']/g)).map(m => m[1]);
    const hrefMatches = Array.from(html.matchAll(/href=["'](.*?)["']/g)).map(m => m[1]);
    const allUrls = [...srcMatches, ...hrefMatches];

    for (const url of allUrls) {
      if (url.startsWith("http://") || url.startsWith("https://")) {
        const parsed = new URL(url);
        expect(["127.0.0.1", "localhost"]).toContain(parsed.hostname);
      }
    }

    // Verify CSP meta tag exists and restricts connections
    expect(html).toContain('http-equiv="Content-Security-Policy"');
    expect(html).toContain("default-src 'self'");
    expect(html).not.toContain("cdn.tailwindcss.com");
    expect(html).not.toContain("fonts.googleapis.com");
  });

  it("proves session token NEVER lands in localStorage or on window object", async () => {
    const { setSessionToken, getSessionToken, clearSessionToken } = await import("./api/client");

    // Clean slate
    localStorage.clear();
    sessionStorage.clear();
    delete (window as any).__JARVIS_SESSION_TOKEN;

    const testSecret = "sec_test_token_12345678901234567890123456789012";
    setSessionToken(testSecret);

    // 1. Must be retrievable via memory / sessionStorage
    expect(getSessionToken()).toBe(testSecret);

    // 2. Strict negative guarantee: NEVER in localStorage
    expect(localStorage.getItem("jarvis_session_token")).toBeNull();
    expect(localStorage.getItem("token")).toBeNull();
    expect(localStorage.length).toBe(0);

    // 3. Strict negative guarantee: NEVER on window.__JARVIS_SESSION_TOKEN or any window token property
    expect((window as any).__JARVIS_SESSION_TOKEN).toBeUndefined();
    expect((window as any).jarvis_session_token).toBeUndefined();

    // 4. Clear token wipes it from memory and sessionStorage
    clearSessionToken();
    expect(sessionStorage.getItem("jarvis_session_token")).toBeNull();

    // 5. Static AST / source check: Ensure no file in frontend/src writes token to localStorage or window
    const srcDir = path.resolve(__dirname);
    const readFilesRecursively = (dir: string): string[] => {
      let results: string[] = [];
      const list = fs.readdirSync(dir);
      for (const file of list) {
        const fullPath = path.join(dir, file);
        const stat = fs.statSync(fullPath);
        if (stat && stat.isDirectory()) {
          results = results.concat(readFilesRecursively(fullPath));
        } else if (file.endsWith(".ts") || file.endsWith(".tsx")) {
          results.push(fullPath);
        }
      }
      return results;
    };

    const allFiles = readFilesRecursively(srcDir);
    for (const f of allFiles) {
      if (f.endsWith("network-isolation.test.ts")) continue;
      const content = fs.readFileSync(f, "utf-8");
      expect(content).not.toContain("localStorage.setItem('jarvis_session_token'");
      expect(content).not.toContain('localStorage.setItem("jarvis_session_token"');
      expect(content).not.toContain("__JARVIS_SESSION_TOKEN =");
      expect(content).not.toContain(".__JARVIS_SESSION_TOKEN");
    }
  });

  it("proves jarvis_api_port sessionStorage override is ignored in production builds", async () => {
    const { getBaseUrl, isPortOverrideAllowed } = await import("./api/client");
    const { getWsUrl } = await import("./hooks/useJarvisWebSocket");

    sessionStorage.setItem("jarvis_api_port", "9999");

    // 1. In test environment, override is permitted
    expect(isPortOverrideAllowed()).toBe(true);
    expect(getBaseUrl()).toBe("http://127.0.0.1:9999");
    expect(getWsUrl()).toBe("ws://127.0.0.1:9999/ws");

    // 2. Simulate production build environment (no test build flag)
    const origProd = import.meta.env.PROD;
    const origMode = import.meta.env.MODE;
    const origTestBuild = (import.meta.env as any).VITE_TEST_BUILD;
    const origAllowOverride = (import.meta.env as any).VITE_ALLOW_PORT_OVERRIDE;
    try {
      (import.meta.env as any).PROD = true;
      (import.meta.env as any).MODE = "production";
      delete (import.meta.env as any).VITE_TEST_BUILD;
      delete (import.meta.env as any).VITE_ALLOW_PORT_OVERRIDE;

      // Production must strictly ignore the sessionStorage port override
      expect(isPortOverrideAllowed()).toBe(false);
      expect(getBaseUrl()).not.toContain("9999");
      expect(getBaseUrl()).toBe("http://127.0.0.1:8000");
      expect(getWsUrl()).not.toContain("9999");
      expect(getWsUrl()).toBe("ws://127.0.0.1:8000/ws");
    } finally {
      (import.meta.env as any).PROD = origProd;
      (import.meta.env as any).MODE = origMode;
      (import.meta.env as any).VITE_TEST_BUILD = origTestBuild;
      (import.meta.env as any).VITE_ALLOW_PORT_OVERRIDE = origAllowOverride;
      sessionStorage.removeItem("jarvis_api_port");
    }
  });
});

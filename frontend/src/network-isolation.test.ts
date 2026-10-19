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
});

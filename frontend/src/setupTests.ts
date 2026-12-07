import "@testing-library/jest-dom";
import { vi } from "vitest";

// Unit tests must never contact a running personal assistant or mutate live data.
vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network is disabled in unit tests")));

function createMemoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.has(String(key)) ? store.get(String(key))! : null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(String(key));
    },
    setItem(key: string, value: string) {
      store.set(String(key), String(value));
    },
  };
}

// Node 26 defines experimental Web Storage getters returning undefined without
// --localstorage-file, which prevents jsdom storage from binding to globals.
if (typeof window !== "undefined") {
  for (const key of ["localStorage", "sessionStorage"] as const) {
    if (typeof globalThis[key] === "undefined") {
      const impl = typeof window[key] !== "undefined" ? window[key] : createMemoryStorage();
      for (const target of [globalThis, window]) {
        Object.defineProperty(target, key, {
          configurable: true,
          enumerable: true,
          value: impl,
          writable: true,
        });
      }
    }
  }
}

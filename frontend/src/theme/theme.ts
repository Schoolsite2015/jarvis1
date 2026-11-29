import { useEffect, useState } from "react";

export type ThemePreference = "night" | "day" | "system";
export type ResolvedTheme = "night" | "day";
export type AccentChoice = "volt" | "bone" | "peach" | "mint";

export const THEME_KEY = "jarvis-theme";
export const ACCENT_KEY = "jarvis-accent";
export const SIDEBAR_KEY = "jarvis-sidebar-collapsed";

export const ACCENT_OPTIONS: { id: AccentChoice; label: string; swatch: string }[] = [
  { id: "volt", label: "Volt", swatch: "#C8F25C" },
  { id: "bone", label: "Bone", swatch: "#E8E2D0" },
  { id: "peach", label: "Peach", swatch: "#FFB59E" },
  { id: "mint", label: "Mint", swatch: "#7FE3C0" },
];

export function readStoredString(key: string): string | null {
  try {
    if (typeof window !== "undefined" && window.localStorage && typeof window.localStorage.getItem === "function") {
      return window.localStorage.getItem(key);
    }
  } catch {
    // Ignore storage unavailability (e.g. sandboxed environments)
  }
  return null;
}

export function writeStoredString(key: string, value: string): void {
  try {
    if (typeof window !== "undefined" && window.localStorage && typeof window.localStorage.setItem === "function") {
      window.localStorage.setItem(key, value);
    }
  } catch {
    // Ignore storage unavailability
  }
}

export function resolveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === "night" || pref === "day") return pref;
  if (typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) {
    return "day";
  }
  return "night";
}

export function getInitialThemePreference(): ThemePreference {
  const saved = readStoredString(THEME_KEY);
  return saved === "day" || saved === "night" || saved === "system" ? saved : "night";
}

export function getInitialAccent(): AccentChoice {
  const saved = readStoredString(ACCENT_KEY);
  return saved === "volt" || saved === "bone" || saved === "peach" || saved === "mint" ? saved : "volt";
}

export function applyThemeDom(themePref: ThemePreference, accent: AccentChoice): ResolvedTheme {
  const resolved = resolveTheme(themePref);
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", resolved);
    document.documentElement.setAttribute("data-accent", accent);
  }
  return resolved;
}

export function useTheme() {
  const [themePref, setThemePrefState] = useState<ThemePreference>(getInitialThemePreference);
  const [accent, setAccentState] = useState<AccentChoice>(getInitialAccent);
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() => resolveTheme(getInitialThemePreference()));

  useEffect(() => {
    setResolvedTheme(applyThemeDom(themePref, accent));
  }, [themePref, accent]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onSync = () => {
      setThemePrefState(getInitialThemePreference());
      setAccentState(getInitialAccent());
    };
    window.addEventListener("jarvis-theme-sync", onSync);
    return () => window.removeEventListener("jarvis-theme-sync", onSync);
  }, []);

  useEffect(() => {
    if (themePref !== "system" || typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const listener = () => setResolvedTheme(applyThemeDom("system", accent));
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, [themePref, accent]);

  const setThemePref = (next: ThemePreference) => {
    writeStoredString(THEME_KEY, next);
    applyThemeDom(next, accent);
    setThemePrefState(next);
    if (typeof window !== "undefined") window.dispatchEvent(new Event("jarvis-theme-sync"));
  };

  const setAccent = (next: AccentChoice) => {
    writeStoredString(ACCENT_KEY, next);
    applyThemeDom(themePref, next);
    setAccentState(next);
    if (typeof window !== "undefined") window.dispatchEvent(new Event("jarvis-theme-sync"));
  };

  return { themePref, resolvedTheme, setThemePref, accent, setAccent };
}

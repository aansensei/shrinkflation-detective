"use client";

import { useEffect, useState } from "react";

export type ThemeMode = "light" | "dark";

export const THEME_STORAGE_KEY = "sd-theme";
export const THEME_CHANGE_EVENT = "sd-theme-change";

/** Reads the active theme attribute set before first paint, defaulting to light. */
export function readTheme(): ThemeMode {
  if (typeof document === "undefined") return "light";
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

/** Applies the selected theme immediately, persists it, and notifies listeners. */
export function setTheme(mode: ThemeMode, animate = true): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (animate) {
    // Briefly cross-fade surface tokens on manual toggles without delaying initial paint.
    root.classList.add("theme-switching");
    window.setTimeout(() => root.classList.remove("theme-switching"), 260);
  }
  root.setAttribute("data-theme", mode);
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    "content", mode === "dark" ? "#070B0C" : "#F7FCFA",
  );
  try {
    localStorage.setItem(THEME_STORAGE_KEY, mode);
  } catch {
    // Private browsing or blocked storage falls back to in-memory state for the session.
  }
  window.dispatchEvent(new CustomEvent<ThemeMode>(THEME_CHANGE_EVENT, { detail: mode }));
}

export function useTheme(): [ThemeMode, (mode: ThemeMode) => void] {
  const [theme, setThemeState] = useState<ThemeMode>("light");

  useEffect(() => {
    const initial = readTheme();
    setThemeState(initial);
    document.querySelector('meta[name="theme-color"]')?.setAttribute(
      "content", initial === "dark" ? "#070B0C" : "#F7FCFA",
    );
    const onThemeEvent = () => setThemeState(readTheme());
    window.addEventListener(THEME_CHANGE_EVENT, onThemeEvent);
    return () => window.removeEventListener(THEME_CHANGE_EVENT, onThemeEvent);
  }, []);

  return [theme, setTheme];
}

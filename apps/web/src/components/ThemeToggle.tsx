"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { useTheme } from "@/lib/theme";

/**
 * Single-button light/dark theme switcher with a 44x44px touch target.
 * Renders neutral until mount so SSR HTML matches the pre-paint inline script.
 */
export function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  const { t } = useI18n();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isDark = mounted && theme === "dark";
  const nextTheme = isDark ? "light" : "dark";
  const label = t(isDark ? "theme.toLight" : "theme.toDark");

  return (
    <button
      type="button"
      onClick={() => setTheme(nextTheme)}
      className="btn-flat min-h-[44px] min-w-[44px] px-2.5"
      aria-label={label}
      aria-pressed={isDark}
      title={label}
    >
      <Icon name={isDark ? "sun" : "moon"} size={18} />
    </button>
  );
}

"use client";
// Light, dark or the system setting; next-themes keeps one choice for the whole site and sets it before the first paint.
import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";

const NEXT = { system: "light", light: "dark", dark: "system" } as const;
const LABEL = { system: "◐ System", light: "☀ Light", dark: "☾ Dark" } as const;

export function ThemeToggle() {
  const { theme = "system", setTheme } = useTheme();
  const mounted = useSyncExternalStore(() => () => {}, () => true, () => false); // the stored choice is only known in the browser
  const t = (mounted ? theme : "system") as keyof typeof NEXT;
  return (
    <button type="button" className="pill" onClick={() => setTheme(NEXT[t])} aria-label="Colour theme">
      {LABEL[t]}
    </button>
  );
}

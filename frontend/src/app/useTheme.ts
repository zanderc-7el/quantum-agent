import { useEffect, useState } from "react";
import { loadPreferences, persistPreferences } from "../lib/preferences";

/** Theme preference, mirrored onto the document root so the tokens switch. */
export function useTheme() {
  const [preferences, setPreferences] = useState(loadPreferences);
  useEffect(() => {
    document.documentElement.dataset.theme = preferences.theme;
    document.documentElement.style.colorScheme = preferences.theme;
  }, [preferences.theme]);
  const toggleTheme = () => {
    const next = { ...preferences, theme: preferences.theme === "dark" ? ("light" as const) : ("dark" as const) };
    setPreferences(next);
    persistPreferences(next);
  };
  return { theme: preferences.theme, toggleTheme };
}

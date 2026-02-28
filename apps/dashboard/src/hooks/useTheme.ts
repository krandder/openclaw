import { useCallback, useEffect, useState } from "react";
import { getPrefs, putPrefs } from "@/api/dashboard";
import type { Theme } from "@/types/prefs";

function applyThemeClass(theme: Theme) {
  if (theme === "dark") {
    document.documentElement.classList.add("dark");
  } else {
    document.documentElement.classList.remove("dark");
  }
}

export function useTheme() {
  const [theme, setThemeState] = useState<Theme>("dark");
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    getPrefs()
      .then((prefs) => {
        const saved = prefs.theme === "light" ? "light" : "dark";
        setThemeState(saved);
        applyThemeClass(saved);
      })
      .catch(() => {
        applyThemeClass("dark");
      })
      .finally(() => setLoaded(true));
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      applyThemeClass(next);
      getPrefs()
        .then((prefs) => putPrefs({ ...prefs, theme: next }))
        .catch(() => {});
      return next;
    });
  }, []);

  return { theme, toggleTheme, loaded };
}

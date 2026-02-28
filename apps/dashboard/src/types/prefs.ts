export type Theme = "light" | "dark";

export interface UserPrefs {
  dismissedWorkstreams?: string[];
  theme?: Theme;
}

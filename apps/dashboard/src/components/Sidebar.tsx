import type { ReactNode } from "react";
import { NavLink } from "react-router";
import type { Theme } from "@/types/prefs";

interface SidebarProps {
  user: string | null;
  theme: Theme;
  onToggleTheme: () => void;
  onNavigate?: () => void;
}

interface NavItem {
  label: string;
  path: string;
  icon: ReactNode;
  color: string;
}

/* Each icon is a 20x20 SVG using stroke style, similar to Heroicons mini/outline */
const icons = {
  overview: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <rect x="2" y="2" width="7" height="7" rx="1.5" />
      <rect x="11" y="2" width="7" height="7" rx="1.5" />
      <rect x="2" y="11" width="7" height="7" rx="1.5" />
      <rect x="11" y="11" width="7" height="7" rx="1.5" />
    </svg>
  ),
  tasks: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <rect x="2" y="2" width="16" height="16" rx="2" />
      <path d="M6 7h8M6 10h8M6 13h5" />
    </svg>
  ),
  live: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <circle cx="10" cy="10" r="3" />
      <path d="M5.5 5.5a6.5 6.5 0 0 1 9 0M14.5 14.5a6.5 6.5 0 0 1-9 0" />
      <path d="M3 3a10 10 0 0 1 14 0M17 17a10 10 0 0 1-14 0" />
    </svg>
  ),
  sessions: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <rect x="3" y="2" width="14" height="12" rx="2" />
      <path d="M3 6h14M7 18v-4M13 18v-4M5 18h10" />
    </svg>
  ),
  incidents: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <path d="M10 3 L18 16 H2 Z" strokeLinejoin="round" />
      <path d="M10 8v3M10 13.5v.5" />
    </svg>
  ),
  models: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <circle cx="10" cy="6" r="3" />
      <circle cx="5" cy="15" r="2.5" />
      <circle cx="15" cy="15" r="2.5" />
      <path d="M10 9v2.5M8 13l-2 1M12 13l2 1" />
    </svg>
  ),
  comms: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
      <path d="M4 4h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H8l-4 3v-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />
      <path d="M7 8h6M7 11h4" />
    </svg>
  ),
  sun: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-4 w-4">
      <circle cx="10" cy="10" r="3.5" />
      <path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.93 4.93l1.41 1.41M13.66 13.66l1.41 1.41M4.93 15.07l1.41-1.41M13.66 6.34l1.41-1.41" />
    </svg>
  ),
  moon: (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-4 w-4">
      <path d="M17 10a7 7 0 1 1-7-7 5.5 5.5 0 0 0 7 7Z" />
    </svg>
  ),
};

const NAV_ITEMS: NavItem[] = [
  { label: "Overview", path: "/", icon: icons.overview, color: "text-sky-500" },
  { label: "Tasks", path: "/tasks", icon: icons.tasks, color: "text-violet-500" },
  { label: "Live", path: "/live", icon: icons.live, color: "text-emerald-500" },
  { label: "Sessions", path: "/sessions", icon: icons.sessions, color: "text-amber-500" },
  { label: "Incidents", path: "/incidents", icon: icons.incidents, color: "text-rose-500" },
  { label: "Models", path: "/models", icon: icons.models, color: "text-cyan-500" },
  { label: "Comms", path: "/comms", icon: icons.comms, color: "text-indigo-500" },
];

export default function Sidebar({ user, theme, onToggleTheme, onNavigate }: SidebarProps) {
  return (
    <aside className="flex h-full w-56 flex-col border-r border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200">
      <div className="border-b border-slate-200 px-4 py-4 dark:border-slate-700">
        <h1 className="text-sm font-semibold uppercase tracking-wide text-sky-600 dark:text-sky-400">TaskCore</h1>
      </div>

      <nav className="flex-1 space-y-1 px-2 py-3">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              [
                "flex items-center gap-3 rounded px-3 py-2 text-sm transition",
                isActive
                  ? "bg-slate-100 font-medium text-slate-900 dark:bg-slate-800 dark:text-white"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-white",
              ].join(" ")
            }
          >
            <span className={`flex-shrink-0 ${item.color}`}>{item.icon}</span>
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-700">
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium text-slate-600 dark:text-slate-300">{user ?? "guest"}</p>
          <button
            type="button"
            onClick={onToggleTheme}
            className="rounded p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Light mode" : "Dark mode"}
          >
            {theme === "dark" ? icons.sun : icons.moon}
          </button>
        </div>
      </div>
    </aside>
  );
}

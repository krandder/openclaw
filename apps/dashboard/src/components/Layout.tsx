import { useMemo, useState } from "react";
import { Outlet, useLocation } from "react-router";
import Sidebar from "@/components/Sidebar";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/hooks/useTheme";

const TITLES: Array<{ match: RegExp; title: string }> = [
  { match: /^\/$/, title: "Overview" },
  { match: /^\/tasks$/, title: "Tasks" },
  { match: /^\/tasks\//, title: "Task Detail" },
  { match: /^\/live/, title: "Live" },
  { match: /^\/sessions$/, title: "Sessions" },
  { match: /^\/sessions\//, title: "Session View" },
  { match: /^\/incidents/, title: "Incidents" },
  { match: /^\/models/, title: "Models" },
  { match: /^\/comms/, title: "Comms" },
];

function titleForPath(pathname: string): string {
  const match = TITLES.find((entry) => entry.match.test(pathname));
  return match?.title ?? "Dashboard";
}

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();

  const pageTitle = useMemo(() => titleForPath(location.pathname), [location.pathname]);

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 dark:bg-slate-900 dark:text-slate-100">
      <div className="flex min-h-screen">
        <div
          className={[
            "fixed inset-y-0 left-0 z-40 transform transition-transform md:static md:translate-x-0",
            sidebarOpen ? "translate-x-0" : "-translate-x-full",
          ].join(" ")}
        >
          <Sidebar user={user} theme={theme} onToggleTheme={toggleTheme} onNavigate={() => setSidebarOpen(false)} />
        </div>

        {sidebarOpen ? (
          <button
            type="button"
            className="fixed inset-0 z-30 bg-black/40 md:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          />
        ) : null}

        <div className="flex min-h-screen flex-1 flex-col md:ml-0">
          <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur dark:border-slate-700 dark:bg-slate-800/95 md:px-6">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  className="rounded border border-slate-300 px-2 py-1 text-sm text-slate-700 dark:border-slate-600 dark:text-slate-300 md:hidden"
                  onClick={() => setSidebarOpen((prev) => !prev)}
                >
                  Menu
                </button>
                <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">{pageTitle}</h2>
              </div>
              <p className="text-sm text-slate-500 dark:text-slate-400">{user ? `Signed in as ${user}` : "Not signed in"}</p>
            </div>
          </header>

          <main className="flex-1 p-4 md:p-6">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}

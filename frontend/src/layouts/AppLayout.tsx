import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bot,
  FileCode2,
  FolderGit2,
  GitCompareArrows,
  LayoutDashboard,
  LogOut,
  Menu,
  ScrollText,
  Settings,
  ShieldCheck,
  TestTube2,
  X,
} from "lucide-react";
import clsx from "clsx";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/projects", label: "Projects", icon: FolderGit2 },
  { to: "/repositories", label: "Repo Explorer", icon: FileCode2 },
  { to: "/assistant", label: "Coding Assistant", icon: Bot },
  { to: "/diffs", label: "Patch & Diffs", icon: GitCompareArrows },
  { to: "/tests", label: "Test Results", icon: TestTube2 },
  { to: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  { to: "/traces", label: "Execution Traces", icon: ScrollText },
  { to: "/sandbox", label: "Sandbox Monitor", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const AppLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 border-b border-borderline px-5 py-4">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
          <Activity className="h-4 w-4" />
        </div>
        <div>
          <p className="text-sm font-semibold text-white">Topic 9 Agent</p>
          <p className="text-[11px] text-slate-400">Coding Assistant Platform</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                clsx(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
                  isActive
                    ? "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30"
                    : "text-slate-400 hover:bg-panel hover:text-slate-100"
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-borderline p-4">
        <div className="mb-3 rounded-lg bg-panel px-3 py-2">
          <p className="truncate text-xs font-medium text-white">{user?.username}</p>
          <p className="truncate text-[11px] text-slate-400">{user?.email}</p>
        </div>
        <button onClick={logout} className="btn-secondary w-full justify-center py-1.5 text-xs">
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas">
      <aside className="hidden w-64 shrink-0 border-r border-borderline bg-surface lg:block">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 border-r border-borderline bg-surface">{sidebarContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-borderline bg-surface/80 px-4 py-3 backdrop-blur lg:hidden">
          <span className="text-sm font-semibold text-white">Topic 9 Coding Assistant</span>
          <button
            onClick={() => setMobileOpen((v) => !v)}
            className="rounded-lg border border-borderline p-1.5 text-slate-300"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </header>

        <main className="flex-1 overflow-x-hidden p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
};

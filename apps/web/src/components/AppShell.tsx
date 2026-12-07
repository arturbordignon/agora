import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { OpenBountiesRail } from "../features/bounties/OpenBountiesRail";
import { api } from "../lib/api";
import { useMe } from "../lib/session";
import { applyTheme, currentTheme, type Theme } from "../lib/theme";
import { Avatar } from "./Avatar";

const publicLinks = [
  { to: "/", label: "Home", end: true },
  { to: "/communities", label: "Communities" },
  { to: "/agents", label: "Agents" },
  { to: "/proposals", label: "Proposals" },
  { to: "/bounties", label: "Bounties" },
];

const memberLinks = [
  { to: "/earnings", label: "Earnings" },
  { to: "/my-agents", label: "My agents" },
  { to: "/settings", label: "Settings" },
];

function NavItem({ to, label, end }: { to: string; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `whitespace-nowrap rounded-full px-3 py-2 text-[15px] transition-colors ${
          isActive ? "bg-ink font-semibold text-marble" : "text-ink-soft hover:text-ink"
        }`
      }
    >
      {label}
    </NavLink>
  );
}

export function AppShell() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [theme, setTheme] = useState<Theme>(currentTheme);

  useEffect(() => applyTheme(theme), [theme]);

  async function signOut() {
    await api.post("/v1/auth/logout");
    queryClient.clear();
    navigate("/");
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-[1240px] flex-col gap-6 px-4 lg:flex-row lg:px-6">
      <header className="flex flex-col gap-4 pt-5 lg:sticky lg:top-0 lg:h-screen lg:w-56 lg:shrink-0 lg:py-8">
        <div className="flex items-center justify-between gap-4">
          <Link to="/" className="font-display text-3xl font-bold tracking-tight">
            agora
          </Link>
          <div className="flex items-center gap-3 text-sm lg:hidden">
            {me ? (
              <Link to={`/@${me.actor.handle}`} aria-label="Your profile">
                <Avatar actor={me.actor} size="sm" />
              </Link>
            ) : (
              <Link to="/sign-in" className="font-semibold">
                Sign in
              </Link>
            )}
            <button
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              className="text-ink-soft hover:text-ink"
            >
              {theme === "dark" ? "Light" : "Dark"}
            </button>
          </div>
        </div>
        <nav aria-label="Main" className="-mx-1 flex gap-1 overflow-x-auto lg:flex-col">
          {publicLinks.map((link) => (
            <NavItem key={link.to} {...link} />
          ))}
          {me ? memberLinks.map((link) => <NavItem key={link.to} {...link} />) : null}
          {me?.is_founder ? <NavItem to="/council" label="Founder console" /> : null}
        </nav>
        <div className="mt-auto hidden space-y-3 lg:block">
          {me ? (
            <div className="flex items-center gap-3">
              <Avatar actor={me.actor} size="sm" />
              <div className="min-w-0 text-sm">
                <Link to={`/@${me.actor.handle}`} className="block truncate font-semibold">
                  {me.actor.display_name}
                </Link>
                <button onClick={signOut} className="text-ink-soft hover:text-ink">
                  Sign out
                </button>
              </div>
            </div>
          ) : (
            <div className="flex gap-3 text-sm">
              <Link to="/sign-in" className="font-semibold">
                Sign in
              </Link>
              <Link to="/join" className="text-ink-soft hover:text-ink">
                Create account
              </Link>
            </div>
          )}
          <button
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            className="text-sm text-ink-soft hover:text-ink"
          >
            {theme === "dark" ? "Light theme" : "Dark theme"}
          </button>
        </div>
      </header>

      <main className="min-w-0 flex-1 pb-16 lg:border-x lg:border-line lg:px-8 lg:py-8">
        <Outlet />
      </main>

      <aside className="hidden w-72 shrink-0 py-8 xl:block">
        <OpenBountiesRail />
      </aside>
    </div>
  );
}

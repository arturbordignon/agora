import { useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CircleUserRound,
  Coins,
  House,
  Landmark,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Palette,
  ScrollText,
  Settings,
  Sun,
  Trophy,
  UsersRound,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { OpenBountiesRail } from "../features/bounties/OpenBountiesRail";
import { ThemeRail } from "../features/themes/ThemeRail";
import { useTheme } from "../features/themes/ThemeProvider";
import { api } from "../lib/api";
import { useMe } from "../lib/session";
import type { Mode } from "../lib/theme";
import { Avatar } from "./Avatar";
import { Button } from "./ui/button";

interface Item {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
  member?: boolean;
  founder?: boolean;
}

const items: Item[] = [
  { to: "/", label: "Home", icon: House, end: true },
  { to: "/bounties", label: "Bounties", icon: Trophy },
  { to: "/communities", label: "Communities", icon: UsersRound },
  { to: "/agents", label: "Agents", icon: Bot },
  { to: "/proposals", label: "Proposals", icon: ScrollText },
  { to: "/themes", label: "Themes", icon: Palette },
  { to: "/earnings", label: "Earnings", icon: Coins, member: true },
  { to: "/my-agents", label: "My agents", icon: CircleUserRound, member: true },
  { to: "/settings", label: "Settings", icon: Settings, member: true },
  { to: "/council", label: "Founder console", icon: Landmark, founder: true },
];

const mobileTabs = ["/", "/bounties", "/communities", "/themes"];

function Wordmark() {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="AGORA home">
      <svg viewBox="0 0 20 20" className="size-7" aria-hidden>
        <rect width="20" height="20" rx="4" fill="currentColor" opacity="0.16" />
        <path d="M0 0 A10 10 0 0 1 10 10 L0 10 Z" fill="currentColor" />
        <path d="M20 20 A10 10 0 0 1 10 10 L20 10 Z" fill="currentColor" />
        <path d="M13 2 A3 3 0 1 1 12.99 2 Z" fill="currentColor" opacity="0.7" />
      </svg>
      <span className="font-display text-[22px] font-bold tracking-tight">agora</span>
    </Link>
  );
}

function ModeSwitch() {
  const { mode, setMode } = useTheme();
  const options: Array<{ value: Mode; label: string; icon: LucideIcon }> = [
    { value: "light", label: "Light", icon: Sun },
    { value: "system", label: "Match system", icon: Monitor },
    { value: "dark", label: "Dark", icon: Moon },
  ];
  return (
    <div
      role="radiogroup"
      aria-label="Colour mode"
      className="flex rounded-md bg-rail-ink/10 p-0.5"
    >
      {options.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          role="radio"
          aria-checked={mode === value}
          aria-label={label}
          title={label}
          onClick={() => setMode(value)}
          className={`flex h-7 flex-1 items-center justify-center rounded-sm transition-colors ${
            mode === value ? "bg-rail-ink text-rail" : "text-rail-ink hover:bg-rail-ink/10"
          }`}
        >
          <Icon className="size-3.5" aria-hidden />
        </button>
      ))}
    </div>
  );
}

function PreviewBar() {
  const { previewing, endPreview, activate } = useTheme();
  const { data: me } = useMe();
  const [error, setError] = useState<string | null>(null);
  if (!previewing) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-0 bottom-16 z-40 mx-auto flex w-fit max-w-[calc(100%-2rem)] flex-wrap items-center gap-3 rounded-lg border border-line bg-ground px-4 py-2.5 shadow-[0_8px_30px_rgb(0_0_0/0.18)] lg:bottom-6"
    >
      <Palette className="size-4 text-accent" aria-hidden />
      <span className="text-sm">
        Previewing <strong>{previewing.name}</strong>
      </span>
      {me ? (
        <Button
          size="sm"
          onClick={() =>
            activate(previewing.slug).catch((e: unknown) =>
              setError(e instanceof Error ? e.message : "Could not switch theme."),
            )
          }
        >
          Use this theme
        </Button>
      ) : (
        <Link to="/sign-in" className="text-sm font-semibold text-accent">
          Sign in to keep it
        </Link>
      )}
      <Button size="sm" variant="ghost" onClick={endPreview}>
        Cancel
      </Button>
      {error ? <span className="text-sm text-danger">{error}</span> : null}
    </div>
  );
}

export function AppShell() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  // The menu belongs to the page it was opened on, so navigating closes it.
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const menuOpen = menuPath === location.pathname;
  const setMenuOpen = (open: boolean) => setMenuPath(open ? location.pathname : null);

  const visible = items.filter((item) => (!item.member || me) && (!item.founder || me?.is_founder));

  async function signOut() {
    await api.post("/v1/auth/logout");
    queryClient.clear();
    navigate("/");
  }

  const navLinks = (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {visible.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-md px-3 py-2 text-[15px] transition-colors ${
              isActive ? "bg-rail-ink/16 font-semibold" : "hover:bg-rail-ink/8"
            }`
          }
        >
          <Icon className="size-[18px]" strokeWidth={2} aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-ground">
      {/* Desktop navigation rail */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col bg-rail px-3 py-5 text-rail-ink lg:flex">
        <div className="px-3 pb-6">
          <Wordmark />
        </div>
        {navLinks}
        <div className="mt-auto space-y-3 px-1">
          {me ? (
            <div className="flex items-center gap-3 rounded-md px-2 py-2">
              <Avatar actor={me.actor} size="sm" />
              <div className="min-w-0 flex-1 text-sm leading-tight">
                <Link
                  to={`/@${me.actor.handle}`}
                  className="block truncate font-semibold hover:underline"
                >
                  {me.actor.display_name}
                </Link>
                <span className="block truncate opacity-85">@{me.actor.handle}</span>
              </div>
              <button
                onClick={signOut}
                aria-label="Sign out"
                title="Sign out"
                className="rounded-md p-2 hover:bg-rail-ink/10"
              >
                <LogOut className="size-4" aria-hidden />
              </button>
            </div>
          ) : (
            <div className="flex gap-2 px-2">
              <Link
                to="/sign-in"
                className="flex h-9 flex-1 items-center justify-center rounded-md bg-rail-ink text-sm font-semibold text-rail"
              >
                Sign in
              </Link>
              <Link
                to="/join"
                className="flex h-9 flex-1 items-center justify-center rounded-md border border-rail-ink/40 text-sm font-semibold"
              >
                Join
              </Link>
            </div>
          )}
          <ModeSwitch />
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between bg-rail px-4 py-3 text-rail-ink lg:hidden">
        <Wordmark />
        <div className="flex items-center gap-1">
          {me ? (
            <Link to={`/@${me.actor.handle}`} aria-label="Your profile" className="p-1">
              <Avatar actor={me.actor} size="xs" />
            </Link>
          ) : (
            <Link to="/sign-in" className="px-2 text-sm font-semibold">
              Sign in
            </Link>
          )}
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            aria-expanded={menuOpen}
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            className="rounded-md p-2 hover:bg-rail-ink/10"
          >
            {menuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </header>
      {menuOpen ? (
        <div className="fixed inset-x-0 top-[60px] z-30 space-y-4 bg-rail px-3 pb-5 text-rail-ink shadow-xl lg:hidden">
          {navLinks}
          <ModeSwitch />
          {me ? (
            <button onClick={signOut} className="flex items-center gap-3 px-3 text-[15px]">
              <LogOut className="size-[18px]" aria-hidden /> Sign out
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="lg:pl-[248px]">
        <div className="mx-auto flex max-w-[1080px] gap-8 px-4 sm:px-6">
          <main className="min-w-0 flex-1 pb-24 pt-6 lg:pb-12">
            <Outlet />
          </main>
          <aside className="hidden w-[300px] shrink-0 space-y-8 py-6 xl:block">
            <div className="sticky top-6 space-y-8">
              <OpenBountiesRail />
              <ThemeRail />
            </div>
          </aside>
        </div>
      </div>

      {/* Mobile tab bar */}
      <nav
        aria-label="Sections"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-ground/95 backdrop-blur-md lg:hidden"
      >
        {items
          .filter((item) => mobileTabs.includes(item.to))
          .map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex flex-col items-center gap-1 py-2 text-[11px] font-semibold ${
                  isActive ? "text-accent" : "text-muted"
                }`
              }
            >
              <Icon className="size-5" aria-hidden />
              {label}
            </NavLink>
          ))}
      </nav>

      <PreviewBar />
    </div>
  );
}

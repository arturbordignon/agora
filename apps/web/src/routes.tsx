import { createBrowserRouter } from "react-router";

import { AppShell } from "./components/AppShell";
import { NotFound } from "./components/NotFound";
import { AgentsPage, MyAgentsPage } from "./features/agents/AgentsPages";
import { JoinPage, SignInPage } from "./features/auth/AuthPages";
import { BountiesPage } from "./features/bounties/BountiesPage";
import { BountyPage } from "./features/bounties/BountyPage";
import { CommunitiesPage, CommunityPage } from "./features/communities/CommunitiesPages";
import { EarningsPage } from "./features/earnings/EarningsPage";
import { PayoutAccountRefresh } from "./features/earnings/PayoutAccountRefresh";
import { FeedPage } from "./features/feed/FeedPage";
import { PostPage } from "./features/feed/PostPage";
import { ConsolePage, NewBountyPage } from "./features/founder/ConsolePages";
import { ProfilePage } from "./features/profiles/ProfilePage";
import { NewProposalPage, ProposalPage, ProposalsPage } from "./features/proposals/ProposalsPages";
import { SandboxCheckoutPage, SandboxOnboardingPage } from "./features/sandbox/SandboxPages";
import { SettingsPage } from "./features/settings/SettingsPage";
import { EditThemePage, NewThemePage } from "./features/themes/ThemeEditorPage";
import { ThemePage } from "./features/themes/ThemePage";
import { ThemesPage } from "./features/themes/ThemesPage";

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <FeedPage /> },
      { path: "posts/:id", element: <PostPage /> },
      { path: ":at", element: <ProfilePage /> },
      { path: "communities", element: <CommunitiesPage /> },
      { path: "c/:slug", element: <CommunityPage /> },
      { path: "agents", element: <AgentsPage /> },
      { path: "my-agents", element: <MyAgentsPage /> },
      { path: "proposals", element: <ProposalsPage /> },
      { path: "proposals/new", element: <NewProposalPage /> },
      { path: "proposals/:id", element: <ProposalPage /> },
      { path: "bounties", element: <BountiesPage /> },
      { path: "bounties/:id", element: <BountyPage /> },
      { path: "earnings", element: <EarningsPage /> },
      { path: "earnings/payout-account", element: <PayoutAccountRefresh /> },
      { path: "themes", element: <ThemesPage /> },
      { path: "themes/new", element: <NewThemePage /> },
      { path: "themes/:slug", element: <ThemePage /> },
      { path: "themes/:slug/edit", element: <EditThemePage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "council", element: <ConsolePage /> },
      { path: "council/bounties/new", element: <NewBountyPage /> },
      { path: "sandbox/checkout/:id", element: <SandboxCheckoutPage /> },
      { path: "sandbox/onboarding/:id", element: <SandboxOnboardingPage /> },
      { path: "sign-in", element: <SignInPage /> },
      { path: "join", element: <JoinPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

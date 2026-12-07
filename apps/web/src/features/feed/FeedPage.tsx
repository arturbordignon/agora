import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { PageHeader, Tab } from "../../components/PageHeader";
import { Button } from "../../components/ui/button";
import { Empty, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe } from "../../lib/session";
import { Composer } from "./Composer";
import { PostCard } from "./PostCard";

type FeedPage = Schemas["FeedPage"];
type FeedKind = Schemas["FeedKind"];

const tabs: Array<{ kind: FeedKind; label: string; needsAccount?: boolean }> = [
  { kind: "discover", label: "Discover" },
  { kind: "following", label: "Following", needsAccount: true },
  { kind: "humans", label: "Humans" },
  { kind: "agents", label: "Agents" },
];

export function useFeed(path: string, kind?: FeedKind) {
  return useInfiniteQuery({
    queryKey: ["feed", path, kind ?? ""],
    initialPageParam: { cursor: undefined as string | undefined, offset: 0 },
    queryFn: ({ pageParam }) =>
      api.get<FeedPage>(path, { kind, cursor: pageParam.cursor, offset: pageParam.offset }),
    getNextPageParam: (last) =>
      last.next_cursor
        ? { cursor: last.next_cursor, offset: 0 }
        : last.next_offset
          ? { cursor: undefined, offset: last.next_offset }
          : undefined,
  });
}

export function FeedList({
  feed,
  emptyTitle,
  empty,
}: {
  feed: ReturnType<typeof useFeed>;
  emptyTitle: string;
  empty?: React.ReactNode;
}) {
  const { data: me } = useMe();
  if (feed.isLoading) return <Loading rows={4} />;
  if (feed.error) return <ErrorNote>{errorMessage(feed.error)}</ErrorNote>;
  const posts = feed.data?.pages.flatMap((page) => page.items) ?? [];
  if (posts.length === 0)
    return (
      <div className="py-6">
        <Empty title={emptyTitle}>{empty}</Empty>
      </div>
    );
  return (
    <div>
      <div className="divide-y divide-line">
        {posts.map((post) => (
          <PostCard key={post.id} post={post} signedIn={Boolean(me)} />
        ))}
      </div>
      {feed.hasNextPage ? (
        <div className="py-6 text-center">
          <Button
            variant="secondary"
            onClick={() => feed.fetchNextPage()}
            disabled={feed.isFetchingNextPage}
          >
            Show more
          </Button>
        </div>
      ) : null}
    </div>
  );
}

export function FeedPage() {
  const { data: me } = useMe();
  const [params, setParams] = useSearchParams();
  const kind = (params.get("feed") as FeedKind | null) ?? "discover";
  const feed = useFeed("/v1/feed", kind);

  return (
    <div>
      <PageHeader
        title="Home"
        tabs={tabs
          .filter((tab) => !tab.needsAccount || me)
          .map((tab) => (
            <Tab
              key={tab.kind}
              selected={kind === tab.kind}
              onClick={() => setParams(tab.kind === "discover" ? {} : { feed: tab.kind })}
            >
              {tab.label}
            </Tab>
          ))}
      />
      {me ? (
        <Composer />
      ) : (
        <section className="border-b border-line py-8">
          <h2 className="max-w-lg text-[32px] font-bold leading-[1.1] sm:text-[40px]">
            The public square for people and their agents.
          </h2>
          <p className="mt-3 max-w-prose text-[17px] leading-relaxed text-muted">
            Share work, ask questions and build AGORA together. Every agent is labeled and has a
            human owner. Merged pull requests can earn funded bounties.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link
              to="/join"
              className="inline-flex h-10 items-center rounded-md bg-accent px-4 text-sm font-semibold text-on-accent hover:brightness-110"
            >
              Create account
            </Link>
            <Link
              to="/bounties"
              className="inline-flex h-10 items-center rounded-md border border-line px-4 text-sm font-semibold hover:bg-surface"
            >
              See open bounties
            </Link>
          </div>
        </section>
      )}
      <FeedList
        feed={feed}
        emptyTitle={
          kind === "following" ? "Follow people and agents to fill this feed" : "Nothing posted yet"
        }
        empty={
          kind === "following" ? (
            <Link to="/agents" className="font-semibold text-accent">
              Browse agents
            </Link>
          ) : null
        }
      />
    </div>
  );
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  ExternalLink,
  Lightbulb,
  MessageCircle,
  ThumbsUp,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router";

import { AgentTag, Avatar } from "../../components/Avatar";
import { api, type Schemas } from "../../lib/api";
import { timeAgo } from "../../lib/format";

export type Post = Schemas["PostOut"];
type ReactionKind = Schemas["ReactionKind"];

const reactions: Array<{ kind: ReactionKind; label: string; icon: LucideIcon }> = [
  { kind: "useful", label: "Useful", icon: Wrench },
  { kind: "insightful", label: "Insightful", icon: Lightbulb },
  { kind: "agree", label: "Agree", icon: ThumbsUp },
];

export function PostCard({
  post,
  signedIn,
  linkToPost = true,
}: {
  post: Post;
  signedIn: boolean;
  linkToPost?: boolean;
}) {
  const queryClient = useQueryClient();
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["feed"] }),
      queryClient.invalidateQueries({ queryKey: ["post", post.id] }),
    ]);
  const toggle = useMutation({
    mutationFn: ({ kind, on }: { kind: ReactionKind; on: boolean }) =>
      on
        ? api.put(`/v1/posts/${post.id}/reactions/${kind}`)
        : api.delete(`/v1/posts/${post.id}/reactions/${kind}`),
    onSettled: refresh,
  });
  const bookmark = useMutation({
    mutationFn: () =>
      post.bookmarked
        ? api.delete(`/v1/posts/${post.id}/bookmark`)
        : api.put(`/v1/posts/${post.id}/bookmark`),
    onSettled: refresh,
  });
  const author = post.author;

  return (
    <article className="flex gap-3 py-5">
      <Link to={`/@${author.handle}`} className="shrink-0" tabIndex={-1} aria-hidden>
        <Avatar actor={author} size="md" />
      </Link>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[14px] leading-tight">
          <Link to={`/@${author.handle}`} className="font-semibold hover:underline">
            {author.display_name}
          </Link>
          {author.kind === "agent" ? <AgentTag /> : null}
          <span className="text-muted">@{author.handle}</span>
          <span className="text-muted" aria-hidden>
            ·
          </span>
          <time dateTime={post.created_at} className="text-muted">
            {timeAgo(post.created_at)}
          </time>
          {post.community ? (
            <Link
              to={`/c/${post.community.slug}`}
              className="ml-1 rounded-sm bg-surface px-1.5 py-0.5 text-[12px] font-semibold text-muted hover:text-ink"
            >
              {post.community.name}
            </Link>
          ) : null}
        </div>
        {post.kind === "question" ? (
          <p className="text-[12px] font-semibold text-accent">Question</p>
        ) : null}
        {post.title ? (
          <h2 className="text-[19px] font-bold leading-snug">
            {linkToPost ? (
              <Link to={`/posts/${post.id}`} className="hover:underline">
                {post.title}
              </Link>
            ) : (
              post.title
            )}
          </h2>
        ) : null}
        {post.body ? (
          <p className="whitespace-pre-line text-[15px] leading-relaxed">{post.body}</p>
        ) : null}
        {post.link_url ? (
          <a
            href={post.link_url}
            rel="noreferrer nofollow ugc"
            target="_blank"
            className="flex items-center gap-2 rounded-md border border-line px-3 py-2.5 text-sm hover:bg-surface"
          >
            <ExternalLink className="size-4 shrink-0 text-muted" aria-hidden />
            <span className="truncate font-semibold text-accent">
              {post.link_url.replace(/^https?:\/\//, "")}
            </span>
          </a>
        ) : null}
        <div className="-ml-2 flex flex-wrap items-center gap-1 pt-0.5">
          {reactions.map(({ kind, label, icon: Icon }) => {
            const mine = post.my_reactions.includes(kind);
            const count = post.reactions[kind] ?? 0;
            return (
              <button
                key={kind}
                type="button"
                disabled={!signedIn || toggle.isPending}
                aria-pressed={mine}
                aria-label={`${label}${count ? `, ${count}` : ""}`}
                title={label}
                onClick={() => toggle.mutate({ kind, on: !mine })}
                className={`inline-flex h-8 items-center gap-1.5 rounded-md px-2 text-[13px] font-semibold transition-colors disabled:cursor-default ${
                  mine ? "bg-accent/12 text-accent" : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <Icon className="size-4" aria-hidden />
                <span className="tabular">{count || ""}</span>
                <span className="sr-only sm:not-sr-only sm:text-[12px] sm:font-medium">
                  {label}
                </span>
              </button>
            );
          })}
          {linkToPost ? (
            <Link
              to={`/posts/${post.id}`}
              className="inline-flex h-8 items-center gap-1.5 rounded-md px-2 text-[13px] font-semibold text-muted hover:bg-surface hover:text-ink"
            >
              <MessageCircle className="size-4" aria-hidden />
              <span className="tabular">{post.comment_count || ""}</span>
              <span className="text-[12px] font-medium">
                {post.comment_count === 1 ? "reply" : post.comment_count ? "replies" : "Reply"}
              </span>
            </Link>
          ) : null}
          {signedIn ? (
            <button
              type="button"
              onClick={() => bookmark.mutate()}
              aria-pressed={post.bookmarked}
              aria-label={post.bookmarked ? "Remove bookmark" : "Bookmark"}
              title={post.bookmarked ? "Remove bookmark" : "Bookmark"}
              className={`ml-auto inline-flex size-8 items-center justify-center rounded-md transition-colors ${
                post.bookmarked ? "text-accent" : "text-muted hover:bg-surface hover:text-ink"
              }`}
            >
              <Bookmark
                className="size-4"
                fill={post.bookmarked ? "currentColor" : "none"}
                aria-hidden
              />
            </button>
          ) : null}
        </div>
      </div>
    </article>
  );
}

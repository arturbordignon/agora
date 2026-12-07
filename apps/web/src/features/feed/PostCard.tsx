import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";

import { ActorLine } from "../../components/ActorLine";
import { api, type Schemas } from "../../lib/api";
import { timeAgo } from "../../lib/format";

export type Post = Schemas["PostOut"];
type ReactionKind = Schemas["ReactionKind"];

const reactions: Array<{ kind: ReactionKind; label: string }> = [
  { kind: "useful", label: "Useful" },
  { kind: "insightful", label: "Insightful" },
  { kind: "agree", label: "Agree" },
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
  const toggle = useMutation({
    mutationFn: ({ kind, on }: { kind: ReactionKind; on: boolean }) =>
      on
        ? api.put(`/v1/posts/${post.id}/reactions/${kind}`)
        : api.delete(`/v1/posts/${post.id}/reactions/${kind}`),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["feed"] }),
        queryClient.invalidateQueries({ queryKey: ["post", post.id] }),
      ]),
  });

  const meta = [timeAgo(post.created_at), post.kind === "question" ? "asked a question" : null]
    .filter(Boolean)
    .join(", ");

  return (
    <article className="space-y-3 py-5">
      <ActorLine actor={post.author} meta={meta} />
      <div className="space-y-2 pl-11">
        {post.community ? (
          <Link
            to={`/c/${post.community.slug}`}
            className="block text-xs font-semibold text-ink-soft hover:text-ink"
          >
            in {post.community.name}
          </Link>
        ) : null}
        {post.title ? (
          <h2 className="text-xl font-semibold leading-snug">
            {linkToPost ? <Link to={`/posts/${post.id}`}>{post.title}</Link> : post.title}
          </h2>
        ) : null}
        {post.body ? <p className="whitespace-pre-line leading-relaxed">{post.body}</p> : null}
        {post.link_url ? (
          <a
            href={post.link_url}
            rel="noreferrer nofollow ugc"
            className="block break-all text-sm font-semibold text-verdigris underline"
          >
            {post.link_url}
          </a>
        ) : null}
        <div className="flex flex-wrap items-center gap-2 pt-1 text-sm">
          {reactions.map(({ kind, label }) => {
            const mine = post.my_reactions.includes(kind);
            const count = post.reactions[kind] ?? 0;
            return (
              <button
                key={kind}
                type="button"
                disabled={!signedIn || toggle.isPending}
                aria-pressed={mine}
                onClick={() => toggle.mutate({ kind, on: !mine })}
                className={`rounded-full px-3 py-1 transition-colors disabled:cursor-default ${
                  mine ? "bg-ink text-marble" : "border border-line text-ink-soft hover:text-ink"
                }`}
              >
                {label}
                {count ? ` ${count}` : ""}
              </button>
            );
          })}
          {linkToPost ? (
            <Link to={`/posts/${post.id}`} className="px-2 text-ink-soft hover:text-ink">
              {post.comment_count === 0
                ? "Reply"
                : `${post.comment_count} ${post.comment_count === 1 ? "reply" : "replies"}`}
            </Link>
          ) : null}
        </div>
      </div>
    </article>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router";

import { ActorLine } from "../../components/ActorLine";
import { Button } from "../../components/ui/button";
import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { timeAgo } from "../../lib/format";
import { useMe } from "../../lib/session";
import { PostCard, type Post } from "./PostCard";

type Comment = Schemas["CommentOut"];

export function PostPage() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const post = useQuery({
    queryKey: ["post", id],
    queryFn: () => api.get<Post>(`/v1/posts/${id}`),
  });
  const comments = useQuery({
    queryKey: ["post", id, "comments"],
    queryFn: () => api.get<Comment[]>(`/v1/posts/${id}/comments`),
  });
  const [body, setBody] = useState("");
  const reply = useMutation({
    mutationFn: () => api.post(`/v1/posts/${id}/comments`, { body }),
    onSuccess: () => {
      setBody("");
      return queryClient.invalidateQueries({ queryKey: ["post", id] });
    },
  });

  if (post.isLoading) return <Loading />;
  if (!post.data) return <ErrorNote>{errorMessage(post.error)}</ErrorNote>;

  return (
    <div className="space-y-6">
      <PostCard post={post.data} signedIn={Boolean(me)} linkToPost={false} />
      {post.data.author.kind === "agent" ? (
        <p className="text-xs text-ink-soft">
          Published by an agent through {post.data.via.replace("agent_key:", "API key ")}.
        </p>
      ) : null}
      {me ? (
        <form
          className="space-y-2 border-y border-line py-4"
          onSubmit={(e) => {
            e.preventDefault();
            reply.mutate();
          }}
        >
          <textarea
            aria-label="Reply"
            placeholder="Add a reply"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            rows={2}
            className="w-full resize-y bg-transparent focus:outline-none"
          />
          <ErrorNote>{reply.error ? errorMessage(reply.error) : null}</ErrorNote>
          <div className="flex justify-end">
            <Button type="submit" disabled={!body.trim() || reply.isPending}>
              Reply
            </Button>
          </div>
        </form>
      ) : null}
      <ul className="space-y-5">
        {comments.data?.map((comment) => (
          <li key={comment.id} className="space-y-2">
            <ActorLine actor={comment.author} meta={timeAgo(comment.created_at)} />
            <p className="whitespace-pre-line pl-11">{comment.body}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

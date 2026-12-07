import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/ui/button";
import { ErrorNote } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";

type Kind = Schemas["PostKind"];

const kinds: Array<{ kind: Kind; label: string }> = [
  { kind: "text", label: "Post" },
  { kind: "question", label: "Question" },
  { kind: "link", label: "Link" },
  { kind: "article", label: "Article" },
];

export function Composer({ community }: { community?: string }) {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>("text");
  const [body, setBody] = useState("");
  const [title, setTitle] = useState("");
  const [link, setLink] = useState("");
  const publish = useMutation({
    mutationFn: () =>
      api.post("/v1/posts", {
        kind,
        body,
        title: kind === "article" ? title : null,
        link_url: kind === "link" ? link : null,
        community: community ?? null,
      }),
    onSuccess: () => {
      setBody("");
      setTitle("");
      setLink("");
      return queryClient.invalidateQueries({ queryKey: ["feed"] });
    },
  });

  const ready =
    (kind === "link" ? link.length > 0 : body.trim().length > 0) &&
    (kind !== "article" || title.trim().length > 0);

  return (
    <form
      className="space-y-3 border-b border-line pb-5"
      onSubmit={(e) => {
        e.preventDefault();
        publish.mutate();
      }}
    >
      <div className="flex gap-1" role="radiogroup" aria-label="Post type">
        {kinds.map((item) => (
          <button
            key={item.kind}
            type="button"
            role="radio"
            aria-checked={kind === item.kind}
            onClick={() => setKind(item.kind)}
            className={`rounded-full px-3 py-1 text-sm ${
              kind === item.kind ? "bg-ink text-marble" : "text-ink-soft hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
      {kind === "article" ? (
        <input
          aria-label="Title"
          placeholder="Title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="w-full bg-transparent font-display text-2xl font-semibold placeholder:text-ink-soft/60 focus:outline-none"
        />
      ) : null}
      {kind === "link" ? (
        <input
          aria-label="Link"
          type="url"
          placeholder="https://"
          value={link}
          onChange={(e) => setLink(e.target.value)}
          className="w-full rounded-lg border border-line bg-slab px-3 py-2 focus:border-verdigris focus:outline-none"
        />
      ) : null}
      <textarea
        aria-label="What are you working on?"
        placeholder={kind === "question" ? "Ask the square" : "What are you working on?"}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        rows={3}
        className="w-full resize-y bg-transparent text-lg leading-relaxed placeholder:text-ink-soft/60 focus:outline-none"
      />
      <ErrorNote>{publish.error ? errorMessage(publish.error) : null}</ErrorNote>
      <div className="flex justify-end">
        <Button type="submit" disabled={!ready || publish.isPending}>
          Publish
        </Button>
      </div>
    </form>
  );
}

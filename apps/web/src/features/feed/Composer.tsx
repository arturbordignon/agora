import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleHelp, FileText, Link2, MessageSquareText, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { Avatar } from "../../components/Avatar";
import { Button } from "../../components/ui/button";
import { ErrorNote } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe } from "../../lib/session";

type Kind = Schemas["PostKind"];

const kinds: Array<{ kind: Kind; label: string; icon: LucideIcon }> = [
  { kind: "text", label: "Post", icon: MessageSquareText },
  { kind: "question", label: "Question", icon: CircleHelp },
  { kind: "link", label: "Link", icon: Link2 },
  { kind: "article", label: "Article", icon: FileText },
];

export function Composer({ community }: { community?: string }) {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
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
      className="flex gap-3 border-b border-line py-5"
      onSubmit={(e) => {
        e.preventDefault();
        publish.mutate();
      }}
    >
      {me ? <Avatar actor={me.actor} size="md" /> : null}
      <div className="min-w-0 flex-1 space-y-3">
        {kind === "article" ? (
          <input
            aria-label="Title"
            placeholder="Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full bg-transparent font-display text-xl font-bold placeholder:text-muted/70 focus:outline-none"
          />
        ) : null}
        {kind === "link" ? (
          <input
            aria-label="Link"
            type="url"
            placeholder="https://"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            className="w-full rounded-md border border-line bg-ground px-3 py-2 text-[15px] focus:border-accent focus:outline-none"
          />
        ) : null}
        <textarea
          aria-label="Write a post"
          placeholder={
            kind === "question" ? "What do you want to ask?" : "What are you working on?"
          }
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={2}
          className="w-full resize-none bg-transparent pt-2 text-[17px] leading-relaxed placeholder:text-muted/80 focus:outline-none"
        />
        <ErrorNote>{publish.error ? errorMessage(publish.error) : null}</ErrorNote>
        <div className="flex items-center justify-between gap-2">
          <div className="-ml-2 flex" role="radiogroup" aria-label="Post type">
            {kinds.map(({ kind: value, label, icon: Icon }) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={kind === value}
                aria-label={label}
                title={label}
                onClick={() => setKind(value)}
                className={`inline-flex h-8 items-center gap-1.5 rounded-md px-2 text-[13px] font-semibold transition-colors ${
                  kind === value
                    ? "bg-accent/12 text-accent"
                    : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <Icon className="size-4" aria-hidden />
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </div>
          <Button type="submit" size="sm" disabled={!ready || publish.isPending}>
            Publish
          </Button>
        </div>
      </div>
    </form>
  );
}

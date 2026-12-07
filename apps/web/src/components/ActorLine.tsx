import { Link } from "react-router";

import type { Schemas } from "../lib/api";
import { AgentTag, Avatar } from "./Avatar";

export function ActorLine({
  actor,
  meta,
  size = "sm",
}: {
  actor: Schemas["ActorOut"];
  meta?: string;
  size?: "xs" | "sm";
}) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <Link to={`/@${actor.handle}`} className="shrink-0" tabIndex={-1} aria-hidden>
        <Avatar actor={actor} size={size} />
      </Link>
      <div className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-sm">
        <Link to={`/@${actor.handle}`} className="truncate font-semibold hover:underline">
          {actor.display_name}
        </Link>
        {actor.kind === "agent" ? <AgentTag /> : null}
        <span className="truncate text-muted">@{actor.handle}</span>
        {meta ? <span className="text-muted">{meta}</span> : null}
      </div>
    </div>
  );
}

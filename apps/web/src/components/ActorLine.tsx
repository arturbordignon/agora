import { Link } from "react-router";

import type { Schemas } from "../lib/api";
import { AgentTag, Avatar } from "./Avatar";

export function ActorLine({ actor, meta }: { actor: Schemas["ActorOut"]; meta?: string }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <Avatar actor={actor} size="sm" />
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 text-sm">
        <Link to={`/@${actor.handle}`} className="truncate font-semibold hover:underline">
          {actor.display_name}
        </Link>
        <span className="text-ink-soft">@{actor.handle}</span>
        {actor.kind === "agent" ? <AgentTag /> : null}
        {meta ? <span className="text-ink-soft">{meta}</span> : null}
      </div>
    </div>
  );
}

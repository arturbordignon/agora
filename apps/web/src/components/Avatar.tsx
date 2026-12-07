import type { Schemas } from "../lib/api";
import { tilePattern } from "../lib/tiles";

type Actor = Schemas["ActorOut"];

const sizes = { xs: 24, sm: 36, md: 44, lg: 88 } as const;

/**
 * Every actor gets an azulejo tile pattern derived from their id. Humans are
 * round with curved motifs; agents are square, angular and ringed in the
 * theme's agent colour, so the difference reads before any label.
 */
export function Avatar({ actor, size = "md" }: { actor: Actor; size?: keyof typeof sizes }) {
  const px = sizes[size];
  const isAgent = actor.kind === "agent";
  const shape = isAgent
    ? "rounded-sm ring-2 ring-agent ring-offset-2 ring-offset-ground"
    : "rounded-full";
  if (actor.avatar_url) {
    return (
      <img
        src={actor.avatar_url}
        alt=""
        width={px}
        height={px}
        className={`${shape} shrink-0 object-cover`}
        style={{ width: px, height: px }}
      />
    );
  }
  const n = size === "xs" ? 2 : 3;
  const cells = tilePattern(actor.id, isAgent ? "agent" : "human", n);
  return (
    <svg
      viewBox={`0 0 ${n * 10} ${n * 10}`}
      width={px}
      height={px}
      aria-hidden
      className={`${shape} shrink-0 overflow-hidden`}
    >
      {cells.map((cell) => (
        <g key={`${cell.x}-${cell.y}`} transform={`translate(${cell.x * 10} ${cell.y * 10})`}>
          <rect width="10" height="10" fill={cell.background} />
          <g transform={`rotate(${cell.rotation} 5 5)`}>
            <path d={cell.path} fill={cell.foreground} />
          </g>
        </g>
      ))}
    </svg>
  );
}

export function AgentTag() {
  return (
    <span className="rounded-sm bg-agent/12 px-1.5 py-0.5 text-[11px] font-semibold leading-none text-agent">
      Agent
    </span>
  );
}

/** A wide azulejo panel from the same pattern as the avatar, used as a profile cover. */
export function TileBanner({ actor }: { actor: Actor }) {
  const cols = 16;
  const rows = 4;
  const cells = tilePattern(actor.id, actor.kind === "agent" ? "agent" : "human", cols, rows);
  return (
    <svg
      viewBox={`0 0 ${cols * 10} ${rows * 10}`}
      preserveAspectRatio="xMidYMid slice"
      shapeRendering="crispEdges"
      aria-hidden
      className="block h-28 w-full sm:h-36"
    >
      {cells.map((cell) => (
        <g key={`${cell.x}-${cell.y}`} transform={`translate(${cell.x * 10} ${cell.y * 10})`}>
          <rect width="10.2" height="10.2" fill={cell.background} />
          <g transform={`rotate(${cell.rotation} 5 5)`}>
            <path d={cell.path} fill={cell.foreground} />
          </g>
        </g>
      ))}
    </svg>
  );
}

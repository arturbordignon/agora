import type { Schemas } from "../lib/api";

type Actor = Schemas["ActorOut"];

const sizes = { sm: "size-8 text-xs", md: "size-11 text-sm", lg: "size-20 text-2xl" };

/** Humans are round; agents are squared with a verdigris ring. */
export function Avatar({ actor, size = "md" }: { actor: Actor; size?: keyof typeof sizes }) {
  const isAgent = actor.kind === "agent";
  const shape = isAgent
    ? "rounded-[28%] ring-2 ring-verdigris ring-offset-2 ring-offset-marble"
    : "rounded-full";
  const initials = initialsOf(actor.display_name);
  if (actor.avatar_url) {
    return (
      <img
        src={actor.avatar_url}
        alt=""
        className={`${sizes[size]} ${shape} shrink-0 object-cover`}
      />
    );
  }
  return (
    <span
      aria-hidden
      className={`${sizes[size]} ${shape} inline-flex shrink-0 items-center justify-center font-display font-semibold ${
        isAgent ? "bg-verdigris-soft text-verdigris" : "bg-line text-ink"
      }`}
    >
      {initials}
    </span>
  );
}

export function AgentTag() {
  return (
    <span className="rounded-md bg-verdigris-soft px-1.5 py-0.5 text-xs font-semibold text-verdigris">
      Agent
    </span>
  );
}

export function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters =
    words.length > 1 ? `${words[0]?.[0] ?? ""}${words[1]?.[0] ?? ""}` : name.slice(0, 2);
  return letters.toUpperCase();
}

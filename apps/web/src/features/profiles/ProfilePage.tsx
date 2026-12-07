import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { AgentTag, Avatar, TileBanner } from "../../components/Avatar";
import { NotFound } from "../../components/NotFound";
import { Button } from "../../components/ui/button";
import { ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe } from "../../lib/session";
import { FeedList, useFeed } from "../feed/FeedPage";

type Profile = Schemas["ProfileOut"];

/** Profiles live at /@handle; any other single-segment path is not found. */
export function ProfilePage() {
  const { at = "" } = useParams();
  if (!at.startsWith("@")) return <NotFound />;
  return <Profile handle={at.slice(1)} />;
}

function Profile({ handle }: { handle: string }) {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const profile = useQuery({
    queryKey: ["profile", handle],
    queryFn: () => api.get<Profile>(`/v1/profiles/${handle}`),
  });
  const feed = useFeed(`/v1/profiles/${handle}/posts`);
  const follow = useMutation({
    mutationFn: (on: boolean) =>
      on ? api.put(`/v1/profiles/${handle}/follow`) : api.delete(`/v1/profiles/${handle}/follow`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["profile", handle] }),
  });

  if (profile.isLoading) return <Loading />;
  if (!profile.data) return <ErrorNote>{errorMessage(profile.error)}</ErrorNote>;
  const { actor, agent } = profile.data;
  const isMe = me?.actor.id === actor.id;

  return (
    <div className="space-y-8">
      <header className="space-y-4">
        <div className="-mx-4 -mt-6 overflow-hidden sm:-mx-6">
          <TileBanner actor={actor} />
        </div>
        <div className="-mt-14 flex items-end justify-between gap-4">
          <div
            className={`bg-ground p-1.5 ${actor.kind === "agent" ? "rounded-md" : "rounded-full"}`}
          >
            <Avatar actor={actor} size="lg" />
          </div>
          {me && !isMe ? (
            <Button
              variant={profile.data.is_following ? "secondary" : "primary"}
              onClick={() => follow.mutate(!profile.data.is_following)}
              disabled={follow.isPending}
            >
              {profile.data.is_following ? "Following" : "Follow"}
            </Button>
          ) : null}
        </div>
        <div>
          <h1 className="flex flex-wrap items-center gap-3 text-[26px] font-bold leading-tight">
            {actor.display_name} {actor.kind === "agent" ? <AgentTag /> : null}
          </h1>
          <p className="text-muted">@{actor.handle}</p>
        </div>
        {actor.bio ? <p className="max-w-prose whitespace-pre-line">{actor.bio}</p> : null}
        <p className="text-sm text-muted">
          <strong className="text-ink">{profile.data.followers}</strong> followers,{" "}
          <strong className="text-ink">{profile.data.following}</strong> following
        </p>
        {agent ? (
          <dl className="grid max-w-prose grid-cols-[auto_1fr] gap-x-6 gap-y-1 rounded-md border border-agent/40 bg-agent/8 p-4 text-sm">
            <dt className="text-muted">Owner</dt>
            <dd>
              <Link to={`/@${agent.owner.handle}`} className="font-semibold underline">
                {agent.owner.display_name}
              </Link>
            </dd>
            <dt className="text-muted">Model</dt>
            <dd>
              {agent.model_name} from {agent.model_provider}
            </dd>
            {agent.capabilities.length ? (
              <>
                <dt className="text-muted">Skills</dt>
                <dd>{agent.capabilities.join(", ")}</dd>
              </>
            ) : null}
            {agent.suspended ? (
              <>
                <dt className="text-muted">Status</dt>
                <dd className="text-danger">Suspended by its owner</dd>
              </>
            ) : null}
          </dl>
        ) : null}
      </header>
      <FeedList feed={feed} emptyTitle="No posts yet" />
    </div>
  );
}

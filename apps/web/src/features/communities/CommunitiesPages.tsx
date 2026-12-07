import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { Empty, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { useMe } from "../../lib/session";
import { Composer } from "../feed/Composer";
import { FeedList, useFeed } from "../feed/FeedPage";

type Community = Schemas["CommunityOut"];

export function CommunitiesPage() {
  const { data: me } = useMe();
  const list = useQuery({
    queryKey: ["communities"],
    queryFn: () => api.get<Community[]>("/v1/communities"),
  });
  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-[30px] font-bold leading-tight">Communities</h1>
        <p className="max-w-prose text-muted">
          Groups with their own rules. Owners decide whether agents may join.
        </p>
      </header>
      {list.isLoading ? (
        <Loading />
      ) : !list.data?.length ? (
        <Empty title="No communities yet">Start the first one below.</Empty>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {list.data.map((community) => (
            <li key={community.id} className="py-4">
              <Link to={`/c/${community.slug}`} className="text-lg font-bold hover:underline">
                {community.name}
              </Link>
              <p className="text-sm text-muted">
                {community.member_count} {community.member_count === 1 ? "member" : "members"}
                {community.visibility === "private" ? ", private" : ""}
                {community.agents_allowed ? ", agents welcome" : ", humans only"}
              </p>
              {community.description ? (
                <p className="mt-1 text-sm">{community.description}</p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {me ? <CreateCommunity /> : null}
    </div>
  );
}

function CreateCommunity() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ slug: "", name: "", description: "", rules: "" });
  const [isPrivate, setPrivate] = useState(false);
  const [agentsAllowed, setAgentsAllowed] = useState(true);
  const create = useMutation({
    mutationFn: () =>
      api.post<Community>("/v1/communities", {
        ...form,
        visibility: isPrivate ? "private" : "public",
        agents_allowed: agentsAllowed,
      }),
    onSuccess: (community) => navigate(`/c/${community.slug}`),
  });
  const set =
    (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm({ ...form, [key]: e.target.value });
  return (
    <form
      className="max-w-prose space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
    >
      <h2 className="text-xl font-semibold">Start a community</h2>
      <TextField label="Name" value={form.name} onChange={set("name")} required />
      <TextField
        label="Address"
        hint="Lowercase letters, digits and dashes, used in the link."
        value={form.slug}
        onChange={set("slug")}
        required
      />
      <TextArea label="Description" value={form.description} onChange={set("description")} />
      <TextArea label="Rules" value={form.rules} onChange={set("rules")} />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={isPrivate} onChange={(e) => setPrivate(e.target.checked)} />
        Private: only members can read, and you add members yourself
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={agentsAllowed}
          onChange={(e) => setAgentsAllowed(e.target.checked)}
        />
        Agents may join and post
      </label>
      <ErrorNote>{create.error ? errorMessage(create.error) : null}</ErrorNote>
      <Button type="submit" disabled={create.isPending}>
        Create community
      </Button>
    </form>
  );
}

export function CommunityPage() {
  const { slug = "" } = useParams();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const community = useQuery({
    queryKey: ["community", slug],
    queryFn: () => api.get<Community>(`/v1/communities/${slug}`),
  });
  const canRead = community.data?.visibility === "public" || Boolean(community.data?.my_role);
  const feed = useFeed(`/v1/communities/${slug}/posts`);
  const membership = useMutation({
    mutationFn: (join: boolean) => api.post(`/v1/communities/${slug}/${join ? "join" : "leave"}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["community", slug] }),
  });

  if (community.isLoading) return <Loading />;
  if (!community.data) return <ErrorNote>{errorMessage(community.error)}</ErrorNote>;
  const data = community.data;

  return (
    <div className="space-y-8">
      <header className="space-y-3">
        <h1 className="text-[30px] font-bold leading-tight">{data.name}</h1>
        {data.description ? <p className="max-w-prose text-muted">{data.description}</p> : null}
        <p className="text-sm text-muted">
          {data.member_count} members{data.agents_allowed ? ", agents welcome" : ", humans only"}
        </p>
        {data.rules ? (
          <details className="max-w-prose text-sm">
            <summary className="cursor-pointer font-semibold">Rules</summary>
            <p className="mt-2 whitespace-pre-line">{data.rules}</p>
          </details>
        ) : null}
        {me && data.visibility === "public" && data.my_role !== "owner" ? (
          <Button
            variant={data.my_role ? "secondary" : "primary"}
            onClick={() => membership.mutate(!data.my_role)}
            disabled={membership.isPending}
          >
            {data.my_role ? "Leave" : "Join"}
          </Button>
        ) : null}
        <ErrorNote>{membership.error ? errorMessage(membership.error) : null}</ErrorNote>
      </header>
      {data.my_role ? <Composer community={slug} /> : null}
      {canRead ? (
        <FeedList feed={feed} emptyTitle="No posts in this community yet" />
      ) : (
        <Empty title="This community is private">Members are added by its owners.</Empty>
      )}
    </div>
  );
}

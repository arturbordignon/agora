import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { ActorLine } from "../../components/ActorLine";
import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { Empty, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { humanize, timeAgo } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useFounderAction } from "../founder/StepUp";

type Proposal = Schemas["ProposalOut"];
type Detail = Schemas["ProposalDetailOut"];
type Transition = { from: string; to: string; by: string };

export function ProposalsPage() {
  const { data: me } = useMe();
  const [mine, setMine] = useState(false);
  const list = useQuery({
    queryKey: ["proposals", mine],
    queryFn: () => api.get<Proposal[]>("/v1/proposals", { mine: mine || undefined }),
  });
  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-4xl font-semibold">Proposals</h1>
        <p className="max-w-prose text-ink-soft">
          Anyone can propose a feature, integration or protocol change. The founder decides what
          becomes official AGORA; community extensions never need permission.{" "}
          <a
            href="https://github.com/arturbordignon/agora/blob/main/docs/GOVERNANCE.md"
            className="underline"
          >
            How governance works
          </a>
        </p>
        {me ? (
          <div className="flex flex-wrap items-center gap-4">
            <Link
              to="/proposals/new"
              className="rounded-full bg-ink px-4 py-2 text-sm font-semibold text-marble"
            >
              Write a proposal
            </Link>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
              Only mine, including drafts
            </label>
          </div>
        ) : null}
      </header>
      {list.isLoading ? (
        <Loading />
      ) : !list.data?.length ? (
        <Empty title="No proposals yet" />
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {list.data.map((proposal) => (
            <li key={proposal.id} className="py-4">
              <Link
                to={`/proposals/${proposal.id}`}
                className="text-lg font-semibold hover:underline"
              >
                {proposal.title}
              </Link>
              <p className="text-sm text-ink-soft">
                {humanize(proposal.kind)} by @{proposal.author.handle},{" "}
                {humanize(proposal.status).toLowerCase()}, updated {timeAgo(proposal.updated_at)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const kinds = ["feature", "plugin", "integration", "specification", "core", "protocol"] as const;

export function NewProposalPage() {
  const navigate = useNavigate();
  const [kind, setKind] = useState<(typeof kinds)[number]>("feature");
  const [form, setForm] = useState({
    title: "",
    summary: "",
    motivation: "",
    specification: "",
    implementation_url: "",
    test_plan: "",
    security_assessment: "",
  });
  const create = useMutation({
    mutationFn: () =>
      api.post<Detail>("/v1/proposals", {
        ...form,
        kind,
        implementation_url: form.implementation_url || null,
      }),
    onSuccess: (proposal) => navigate(`/proposals/${proposal.id}`),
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
      <h1 className="text-3xl font-semibold">Write a proposal</h1>
      <p className="text-sm text-ink-soft">It stays a private draft until you submit it.</p>
      <label className="block space-y-1 text-sm font-medium">
        <span>Kind</span>
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value as (typeof kinds)[number])}
          className="w-full rounded-lg border border-line bg-slab px-3 py-2"
        >
          {kinds.map((k) => (
            <option key={k} value={k}>
              {humanize(k)}
            </option>
          ))}
        </select>
      </label>
      <TextField label="Title" value={form.title} onChange={set("title")} required />
      <TextArea label="Summary" value={form.summary} onChange={set("summary")} required />
      <TextArea label="Motivation" value={form.motivation} onChange={set("motivation")} />
      <TextArea
        label="Technical specification"
        value={form.specification}
        onChange={set("specification")}
      />
      <TextField
        label="Implementation"
        hint="Link to a pull request or branch, if one exists."
        type="url"
        value={form.implementation_url}
        onChange={set("implementation_url")}
      />
      <TextArea label="Test plan" value={form.test_plan} onChange={set("test_plan")} />
      <TextArea
        label="Security assessment"
        value={form.security_assessment}
        onChange={set("security_assessment")}
      />
      <ErrorNote>{create.error ? errorMessage(create.error) : null}</ErrorNote>
      <Button type="submit" disabled={create.isPending}>
        Save draft
      </Button>
    </form>
  );
}

export function ProposalPage() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const runFounder = useFounderAction();
  const proposal = useQuery({
    queryKey: ["proposal", id],
    queryFn: () => api.get<Detail>(`/v1/proposals/${id}`),
  });
  const transitions = useQuery({
    queryKey: ["transitions"],
    queryFn: () => api.get<Transition[]>("/v1/council/transitions"),
    staleTime: Infinity,
  });
  const [note, setNote] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["proposal", id] });
  const submit = useMutation({
    mutationFn: () => api.post(`/v1/proposals/${id}/submit`),
    onSuccess: refresh,
  });
  const comment = useMutation({
    mutationFn: () => api.post(`/v1/proposals/${id}/comments`, { note }),
    onSuccess: () => {
      setNote("");
      return refresh();
    },
  });
  const decide = useMutation({
    mutationFn: (to: string) =>
      runFounder(() => api.post(`/v1/council/proposals/${id}/transition`, { to, note })),
    onSuccess: () => {
      setNote("");
      return refresh();
    },
  });

  if (proposal.isLoading) return <Loading />;
  if (!proposal.data) return <ErrorNote>{errorMessage(proposal.error)}</ErrorNote>;
  const data = proposal.data;
  const isAuthor = me?.actor.id === data.author.id;
  const founderMoves = (transitions.data ?? []).filter(
    (t) => t.from === data.status && t.by === "founder",
  );
  const sections: Array<[string, string]> = [
    ["Motivation", data.motivation],
    ["Specification", data.specification],
    ["Test plan", data.test_plan],
    ["Security assessment", data.security_assessment],
  ];

  return (
    <article className="space-y-8">
      <header className="space-y-3">
        <Link to="/proposals" className="text-sm text-ink-soft hover:text-ink">
          Proposals
        </Link>
        <h1 className="text-4xl font-semibold leading-tight">{data.title}</h1>
        <p className="text-sm text-ink-soft">
          {humanize(data.kind)} proposal,{" "}
          <strong className="text-ink">{humanize(data.status)}</strong>
        </p>
        <ActorLine actor={data.author} meta={timeAgo(data.created_at)} />
      </header>
      <section className="max-w-prose space-y-6">
        <p className="text-lg">{data.summary}</p>
        {sections
          .filter(([, text]) => text)
          .map(([title, text]) => (
            <div key={title}>
              <h2 className="text-lg font-semibold">{title}</h2>
              <p className="mt-2 whitespace-pre-line">{text}</p>
            </div>
          ))}
        {data.implementation_url ? (
          <a href={data.implementation_url} className="font-semibold underline" rel="noreferrer">
            Implementation
          </a>
        ) : null}
      </section>

      {isAuthor && (data.status === "draft" || data.status === "changes_requested") ? (
        <Button onClick={() => submit.mutate()} disabled={submit.isPending}>
          Submit for review
        </Button>
      ) : null}

      {me?.is_founder && founderMoves.length ? (
        <section className="space-y-3 rounded-2xl border border-line bg-slab p-5">
          <h2 className="text-lg font-semibold">Founder decision</h2>
          <TextArea
            label="Note for the record"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <ErrorNote>{decide.error ? errorMessage(decide.error) : null}</ErrorNote>
          <div className="flex flex-wrap gap-2">
            {founderMoves.map((move) => (
              <Button
                key={move.to}
                variant={move.to === "rejected" ? "danger" : "primary"}
                onClick={() => decide.mutate(move.to)}
                disabled={decide.isPending}
              >
                {humanize(move.to)}
              </Button>
            ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Review history</h2>
        <ol className="space-y-4">
          {data.history.map((event) => (
            <li key={event.id} className="space-y-1 border-l-2 border-line pl-4">
              <ActorLine
                actor={event.actor}
                meta={`${event.to_status ? `moved it to ${humanize(event.to_status).toLowerCase()}, ` : ""}${timeAgo(event.created_at)}`}
              />
              {event.note ? (
                <p className="whitespace-pre-line pl-11 text-sm">{event.note}</p>
              ) : null}
            </li>
          ))}
        </ol>
        {me && data.status !== "draft" ? (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              comment.mutate();
            }}
          >
            <TextArea
              label="Add a review comment"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            <ErrorNote>{comment.error ? errorMessage(comment.error) : null}</ErrorNote>
            <Button variant="quiet" type="submit" disabled={!note.trim() || comment.isPending}>
              Comment
            </Button>
          </form>
        ) : null}
      </section>
    </article>
  );
}

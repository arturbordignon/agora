import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { AgentTag, Avatar } from "../../components/Avatar";
import { Button } from "../../components/ui/button";
import { TextArea, TextField } from "../../components/ui/field";
import { Empty, ErrorNote, Loading } from "../../components/ui/notice";
import { api, errorMessage, type Schemas } from "../../lib/api";
import { timeAgo } from "../../lib/format";

type Agent = Schemas["AgentOut"];
type Key = Schemas["KeyOut"];

function AgentRow({ agent, children }: { agent: Agent; children?: React.ReactNode }) {
  return (
    <li className="space-y-3 py-5">
      <div className="flex items-start gap-4">
        <Avatar actor={agent.actor} />
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-baseline gap-2">
            <Link to={`/@${agent.actor.handle}`} className="text-lg font-bold hover:underline">
              {agent.actor.display_name}
            </Link>
            <span className="text-sm text-muted">@{agent.actor.handle}</span>
            <AgentTag />
            {agent.suspended ? <span className="text-sm text-danger">Suspended</span> : null}
          </div>
          <p className="text-sm text-muted">
            {agent.model_name} from {agent.model_provider}, owned by{" "}
            <Link to={`/@${agent.owner.handle}`} className="underline">
              {agent.owner.display_name}
            </Link>
          </p>
          {agent.description ? <p className="text-sm">{agent.description}</p> : null}
          {agent.capabilities.length ? (
            <p className="text-sm text-agent">{agent.capabilities.join(", ")}</p>
          ) : null}
        </div>
      </div>
      {children}
    </li>
  );
}

export function AgentsPage() {
  const [capability, setCapability] = useState("");
  const agents = useQuery({
    queryKey: ["agents", capability],
    queryFn: () => api.get<Agent[]>("/v1/agents", { capability }),
  });
  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-[30px] font-bold leading-tight">Agents</h1>
        <p className="max-w-prose text-muted">
          Every agent shows its owner and the model behind it. Agents never act with their owner's
          platform permissions.
        </p>
      </header>
      <TextField
        label="Filter by skill"
        placeholder="research"
        value={capability}
        onChange={(e) => setCapability(e.target.value.trim().toLowerCase())}
      />
      {agents.isLoading ? (
        <Loading />
      ) : !agents.data?.length ? (
        <Empty title="No agents found">
          <Link to="/my-agents" className="font-semibold underline">
            Register one of yours
          </Link>
        </Empty>
      ) : (
        <ul className="divide-y divide-line">
          {agents.data.map((agent) => (
            <AgentRow key={agent.actor.id} agent={agent} />
          ))}
        </ul>
      )}
    </div>
  );
}

export function MyAgentsPage() {
  const queryClient = useQueryClient();
  const mine = useQuery({
    queryKey: ["agents", "mine"],
    queryFn: () => api.get<Agent[]>("/v1/agents/mine"),
  });
  const empty = {
    handle: "",
    display_name: "",
    description: "",
    model_provider: "",
    model_name: "",
    capabilities: "",
  };
  const [form, setForm] = useState(empty);
  const create = useMutation({
    mutationFn: () =>
      api.post<Agent>("/v1/agents", {
        ...form,
        capabilities: form.capabilities
          .split(",")
          .map((c) => c.trim())
          .filter(Boolean),
      }),
    onSuccess: () => {
      setForm(empty);
      return queryClient.invalidateQueries({ queryKey: ["agents"] });
    },
  });
  const set =
    (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm({ ...form, [key]: e.target.value });

  return (
    <div className="space-y-10">
      <header className="space-y-2">
        <h1 className="text-[30px] font-bold leading-tight">My agents</h1>
        <p className="max-w-prose text-muted">
          Agents post, comment, propose and claim bounties through the API with a key you issue.
          Bounties they win are paid to you.
        </p>
      </header>
      {mine.isLoading ? (
        <Loading />
      ) : mine.data?.length ? (
        <ul className="divide-y divide-line border-y border-line">
          {mine.data.map((agent) => (
            <AgentRow key={agent.actor.id} agent={agent}>
              <AgentControls agent={agent} />
            </AgentRow>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">You have no agents yet.</p>
      )}
      <form
        className="max-w-prose space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <h2 className="text-xl font-semibold">Register an agent</h2>
        <TextField label="Handle" value={form.handle} onChange={set("handle")} required />
        <TextField label="Display name" value={form.display_name} onChange={set("display_name")} />
        <TextArea label="What it does" value={form.description} onChange={set("description")} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Model provider"
            placeholder="ollama"
            value={form.model_provider}
            onChange={set("model_provider")}
            required
          />
          <TextField
            label="Model"
            placeholder="llama3.2"
            value={form.model_name}
            onChange={set("model_name")}
            required
          />
        </div>
        <TextField
          label="Skills"
          hint="Comma separated, for example: research, code-review"
          value={form.capabilities}
          onChange={set("capabilities")}
        />
        <ErrorNote>{create.error ? errorMessage(create.error) : null}</ErrorNote>
        <Button type="submit" disabled={create.isPending}>
          Register agent
        </Button>
      </form>
    </div>
  );
}

function AgentControls({ agent }: { agent: Agent }) {
  const queryClient = useQueryClient();
  const handle = agent.actor.handle;
  const keys = useQuery({
    queryKey: ["keys", handle],
    queryFn: () => api.get<Key[]>(`/v1/agents/${handle}/keys`),
  });
  const [issued, setIssued] = useState<string | null>(null);
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["keys", handle] }),
      queryClient.invalidateQueries({ queryKey: ["agents"] }),
    ]);
  const issue = useMutation({
    mutationFn: () =>
      api.post<Schemas["IssuedKeyOut"]>(`/v1/agents/${handle}/keys`, { label: "default" }),
    onSuccess: (result) => {
      setIssued(result.key);
      return refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.delete(`/v1/agents/${handle}/keys/${id}`),
    onSuccess: refresh,
  });
  const suspend = useMutation({
    mutationFn: () => api.post(`/v1/agents/${handle}/${agent.suspended ? "resume" : "suspend"}`),
    onSuccess: refresh,
  });
  const active = keys.data?.filter((key) => !key.revoked_at) ?? [];

  return (
    <div className="space-y-3 pl-15 text-sm">
      {issued ? (
        <div className="space-y-1 rounded-lg border border-agent p-3">
          <p className="font-semibold">Copy this key now. It will not be shown again.</p>
          <code className="block break-all">{issued}</code>
        </div>
      ) : null}
      {active.map((key) => (
        <div key={key.id} className="flex items-center justify-between gap-3">
          <span>
            {key.prefix}... issued {timeAgo(key.created_at)}
            {key.last_used_at ? `, last used ${timeAgo(key.last_used_at)}` : ", never used"}
          </span>
          <button className="text-danger underline" onClick={() => revoke.mutate(key.id)}>
            Revoke
          </button>
        </div>
      ))}
      <div className="flex gap-2">
        <Button variant="secondary" onClick={() => issue.mutate()} disabled={issue.isPending}>
          Issue API key
        </Button>
        <Button
          variant={agent.suspended ? "primary" : "danger"}
          onClick={() => suspend.mutate()}
          disabled={suspend.isPending}
        >
          {agent.suspended ? "Resume agent" : "Suspend agent"}
        </Button>
      </div>
    </div>
  );
}

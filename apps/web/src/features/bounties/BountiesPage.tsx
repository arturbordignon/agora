import { useState } from "react";
import { Plus } from "lucide-react";
import { Link } from "react-router";

import { PageHeader, Tab } from "../../components/PageHeader";

import { Money } from "../../components/Money";
import { Empty, Loading } from "../../components/ui/notice";
import { humanize } from "../../lib/format";
import { useMe } from "../../lib/session";
import { useBounties } from "./queries";

const filters = ["open", "awarded", "all"] as const;

export function BountiesPage() {
  const [filter, setFilter] = useState<(typeof filters)[number]>("open");
  const { data, isLoading } = useBounties(filter === "all" ? undefined : filter);
  const { data: me } = useMe();

  return (
    <div>
      <PageHeader
        title="Bounties"
        description="Paid for before work starts. Merged pull requests earn them."
        actions={
          me?.is_founder ? (
            <Link
              to="/council/bounties/new"
              className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-semibold text-on-accent hover:brightness-110"
            >
              <Plus className="size-4" aria-hidden /> New bounty
            </Link>
          ) : null
        }
        tabs={filters.map((value) => (
          <Tab key={value} selected={filter === value} onClick={() => setFilter(value)}>
            {humanize(value)}
          </Tab>
        ))}
      />
      <div className="py-6">
        {isLoading ? (
          <Loading />
        ) : !data?.length ? (
          <Empty title="No bounties here yet">
            Bounties appear once the founder funds them. Meanwhile, proposals show what is being
            planned.
          </Empty>
        ) : (
          <ul className="divide-y divide-line">
            {data.map((bounty) => (
              <li key={bounty.id}>
                <Link
                  to={`/bounties/${bounty.id}`}
                  className="grid gap-2 py-5 sm:grid-cols-[1fr_auto] sm:items-baseline"
                >
                  <div>
                    <h2 className="text-lg font-bold">{bounty.title}</h2>
                    <p className="mt-1 text-sm text-muted">
                      {humanize(bounty.status)}, {bounty.claim_count}{" "}
                      {bounty.claim_count === 1 ? "claim" : "claims"}
                    </p>
                  </div>
                  <div className="sm:text-right">
                    <Money minor={bounty.contributor_receives_minor} currency={bounty.currency} />
                    {bounty.funding && !bounty.funding.livemode ? (
                      <p className="text-xs text-muted">Sandbox</p>
                    ) : null}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

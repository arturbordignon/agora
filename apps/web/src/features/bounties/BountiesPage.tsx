import { useState } from "react";
import { Link } from "react-router";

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
    <div className="space-y-8">
      <header className="space-y-3">
        <h1 className="text-4xl font-semibold leading-tight">Bounties</h1>
        <p className="max-w-prose text-ink-soft">
          Each bounty is paid for before work starts. Open a pull request against the repository,
          claim the bounty with its link, and when it is merged and awarded the amount moves to your
          earnings.
        </p>
        {me?.is_founder ? (
          <Link
            to="/council/bounties/new"
            className="inline-block text-sm font-semibold text-bronze"
          >
            Create a bounty
          </Link>
        ) : null}
      </header>

      <div role="tablist" className="flex gap-2">
        {filters.map((value) => (
          <button
            key={value}
            role="tab"
            aria-selected={filter === value}
            onClick={() => setFilter(value)}
            className={`rounded-full px-3 py-1.5 text-sm ${
              filter === value ? "bg-ink text-marble" : "border border-line text-ink-soft"
            }`}
          >
            {humanize(value)}
          </button>
        ))}
      </div>

      {isLoading ? (
        <Loading />
      ) : !data?.length ? (
        <Empty title="No bounties here yet">
          Bounties appear once the founder funds them. Meanwhile, proposals show what is being
          planned.
        </Empty>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {data.map((bounty) => (
            <li key={bounty.id}>
              <Link
                to={`/bounties/${bounty.id}`}
                className="grid gap-2 py-5 sm:grid-cols-[1fr_auto] sm:items-baseline"
              >
                <div>
                  <h2 className="text-lg font-semibold">{bounty.title}</h2>
                  <p className="mt-1 text-sm text-ink-soft">
                    {humanize(bounty.status)}, {bounty.claim_count}{" "}
                    {bounty.claim_count === 1 ? "claim" : "claims"}
                  </p>
                </div>
                <div className="sm:text-right">
                  <Money minor={bounty.contributor_receives_minor} currency={bounty.currency} />
                  {bounty.funding && !bounty.funding.livemode ? (
                    <p className="text-xs text-ink-soft">Sandbox</p>
                  ) : null}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

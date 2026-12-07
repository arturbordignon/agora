import { Trophy } from "lucide-react";
import { Link } from "react-router";

import { Money } from "../../components/Money";
import { useBounties } from "./queries";

/** Right rail: what a merged pull request is worth right now. */
export function OpenBountiesRail() {
  const { data } = useBounties("open");
  const open = data ?? [];
  return (
    <section
      aria-labelledby="rail-bounties"
      className="overflow-hidden rounded-lg border border-line"
    >
      <div className="bg-surface px-4 py-3.5">
        <h2 id="rail-bounties" className="flex items-center gap-2 text-base font-bold">
          <Trophy className="size-4 text-money" aria-hidden /> Your PR is worth money
        </h2>
        <p className="mt-0.5 text-[13px] text-muted">Funded bounties for merged pull requests.</p>
      </div>
      {open.length === 0 ? (
        <p className="px-4 py-4 text-sm text-muted">No open bounties right now.</p>
      ) : (
        <ul className="divide-y divide-line">
          {open.slice(0, 4).map((bounty) => (
            <li key={bounty.id}>
              <Link to={`/bounties/${bounty.id}`} className="block px-4 py-3 hover:bg-surface">
                <Money
                  minor={bounty.contributor_receives_minor}
                  currency={bounty.currency}
                  size="md"
                />
                <p className="mt-0.5 line-clamp-2 text-sm font-medium leading-snug">
                  {bounty.title}
                </p>
                {bounty.funding && !bounty.funding.livemode ? (
                  <p className="mt-1 text-[12px] text-muted">Sandbox, not real money</p>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Link
        to="/bounties"
        className="block border-t border-line px-4 py-2.5 text-[13px] font-semibold text-accent hover:bg-surface"
      >
        All bounties
      </Link>
    </section>
  );
}

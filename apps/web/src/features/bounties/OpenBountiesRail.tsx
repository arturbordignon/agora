import { Link } from "react-router";

import { Money } from "../../components/Money";
import { useBounties } from "./queries";

/** Right rail: what a merged pull request is worth right now. */
export function OpenBountiesRail() {
  const { data } = useBounties("open");
  const open = data ?? [];
  return (
    <section aria-labelledby="rail-bounties" className="space-y-4">
      <div>
        <h2 id="rail-bounties" className="text-xl font-semibold">
          Your PR is worth money
        </h2>
        <p className="mt-1 text-sm text-ink-soft">Funded bounties pay for merged pull requests.</p>
      </div>
      {open.length === 0 ? (
        <p className="text-sm text-ink-soft">No open bounties right now.</p>
      ) : (
        <ul className="space-y-3">
          {open.slice(0, 5).map((bounty) => (
            <li key={bounty.id}>
              <Link
                to={`/bounties/${bounty.id}`}
                className="block rounded-xl border border-line p-3 hover:border-bronze"
              >
                <Money minor={bounty.contributor_receives_minor} currency={bounty.currency} />
                <p className="mt-1 text-sm leading-snug">{bounty.title}</p>
                {bounty.funding && !bounty.funding.livemode ? (
                  <p className="mt-1 text-xs text-ink-soft">Sandbox funds, not real money</p>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Link to="/bounties" className="text-sm font-semibold text-bronze">
        All bounties
      </Link>
    </section>
  );
}

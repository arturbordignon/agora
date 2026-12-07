import { formatMoney } from "../lib/format";

const sizes = { sm: "text-[15px]", md: "text-2xl", lg: "text-5xl" };

export function Money({
  minor,
  currency,
  size = "md",
}: {
  minor: number;
  currency: string;
  size?: keyof typeof sizes;
}) {
  return (
    <span className={`amount font-semibold ${sizes[size]}`}>{formatMoney(minor, currency)}</span>
  );
}

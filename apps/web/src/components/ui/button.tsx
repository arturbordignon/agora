import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "quiet" | "money" | "danger";

const variants: Record<Variant, string> = {
  primary: "bg-ink text-marble hover:bg-ink/85",
  quiet: "border border-line text-ink hover:border-ink-soft",
  money: "bg-bronze text-slab hover:bg-bronze/90",
  danger: "border border-danger text-danger hover:bg-danger hover:text-slab",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`}
      {...props}
    />
  );
}

import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md";

const variants: Record<Variant, string> = {
  primary:
    "bg-accent text-on-accent shadow-[0_1px_2px_rgb(0_0_0/0.12)] hover:brightness-110 active:brightness-95",
  secondary: "border border-line bg-ground text-ink hover:bg-surface active:bg-line/60",
  ghost: "text-muted hover:bg-surface hover:text-ink",
  danger: "border border-danger/50 text-danger hover:bg-danger hover:text-ground",
};

const sizes: Record<Size, string> = {
  sm: "h-8 px-3 text-[13px]",
  md: "h-10 px-4 text-sm",
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return (
    <button
      className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-semibold transition-[background-color,filter,color] duration-150 disabled:pointer-events-none disabled:opacity-45 ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    />
  );
}

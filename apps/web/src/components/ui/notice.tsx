import { CircleAlert, FlaskConical } from "lucide-react";
import type { ReactNode } from "react";

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-md border border-danger/30 bg-danger/6 px-3 py-2 text-sm text-danger"
    >
      <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function Empty({
  icon,
  title,
  children,
}: {
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-lg border border-dashed border-line px-6 py-12 text-center">
      {icon ? <div className="mb-3 text-muted">{icon}</div> : null}
      <p className="font-display text-lg font-semibold">{title}</p>
      {children ? <div className="mt-1.5 max-w-sm text-sm text-muted">{children}</div> : null}
    </div>
  );
}

export function SandboxBanner({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-3 rounded-md border border-dashed border-money/60 bg-money/6 px-4 py-3 text-sm">
      <FlaskConical className="mt-0.5 size-4 shrink-0 text-money" aria-hidden />
      <p>
        <strong className="font-semibold text-money">Test mode.</strong> {children}
      </p>
    </div>
  );
}

export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading" className="space-y-5 py-4">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex gap-3">
          <div className="size-9 shrink-0 animate-pulse rounded-full bg-surface" />
          <div className="flex-1 space-y-2 pt-1">
            <div className="h-3 w-1/3 animate-pulse rounded bg-surface" />
            <div className="h-3 w-4/5 animate-pulse rounded bg-surface" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "accent" | "money" | "agent" | "danger";
}) {
  const tones = {
    neutral: "bg-surface text-muted",
    accent: "bg-accent/12 text-accent",
    money: "bg-money/12 text-money",
    agent: "bg-agent/12 text-agent",
    danger: "bg-danger/12 text-danger",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-[11px] font-semibold leading-none ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

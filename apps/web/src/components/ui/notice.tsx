import type { ReactNode } from "react";

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="rounded-lg border border-danger/40 px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-line px-6 py-10 text-center">
      <p className="font-display text-lg">{title}</p>
      {children ? <div className="mt-2 text-sm text-ink-soft">{children}</div> : null}
    </div>
  );
}

export function SandboxBanner({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-xl border-2 border-dashed border-bronze bg-bronze-soft px-4 py-3 text-sm">
      <strong className="font-display">Sandbox.</strong> {children}
    </div>
  );
}

export function Loading() {
  return <p className="py-8 text-center text-sm text-ink-soft">Loading</p>;
}

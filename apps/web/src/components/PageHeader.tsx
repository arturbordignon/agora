import type { ReactNode } from "react";

/** Sticky page title with optional actions and tabs, shared by every screen. */
export function PageHeader({
  title,
  description,
  actions,
  tabs,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  tabs?: ReactNode;
}) {
  return (
    <header className="sticky top-[60px] z-20 -mx-4 -mt-6 lg:top-0 border-b border-line bg-ground/92 px-4 backdrop-blur-md sm:-mx-6 sm:px-6">
      <div className="flex items-center justify-between gap-4 py-4">
        <div className="min-w-0">
          <h1 className="truncate text-[22px] font-bold leading-tight">{title}</h1>
          {description ? <p className="mt-0.5 text-sm text-muted">{description}</p> : null}
        </div>
        {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
      </div>
      {tabs ? <div className="-mb-px flex gap-1 overflow-x-auto">{tabs}</div> : null}
    </header>
  );
}

export function Tab({
  selected,
  onClick,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      role="tab"
      aria-selected={selected}
      onClick={onClick}
      className={`whitespace-nowrap border-b-2 px-3 pb-3 pt-1 text-sm font-semibold transition-colors ${
        selected ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

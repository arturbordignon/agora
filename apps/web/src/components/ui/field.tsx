import type { InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from "react";
import { useId } from "react";

const control =
  "w-full rounded-lg border border-line bg-slab px-3 py-2 text-ink placeholder:text-ink-soft/70 focus:border-verdigris focus:outline-none";

interface FieldProps {
  label: string;
  hint?: ReactNode;
}

export function TextField({
  label,
  hint,
  ...props
}: FieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <input id={id} className={control} {...props} />
      {hint ? <p className="text-xs text-ink-soft">{hint}</p> : null}
    </div>
  );
}

export function TextArea({
  label,
  hint,
  ...props
}: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <textarea id={id} className={`${control} min-h-24`} {...props} />
      {hint ? <p className="text-xs text-ink-soft">{hint}</p> : null}
    </div>
  );
}

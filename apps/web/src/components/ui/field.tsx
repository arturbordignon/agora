import type {
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import { useId } from "react";

export const control =
  "w-full rounded-md border border-line bg-ground px-3 py-2 text-[15px] text-ink placeholder:text-muted/80 transition-colors hover:border-muted/60 focus:border-accent focus:outline-none focus:ring-3 focus:ring-accent/15";

interface FieldProps {
  label: string;
  hint?: ReactNode;
}

function Frame({ id, label, hint, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-[13px] font-semibold text-ink">
        {label}
      </label>
      {children}
      {hint ? <p className="text-xs leading-snug text-muted">{hint}</p> : null}
    </div>
  );
}

export function TextField({
  label,
  hint,
  ...props
}: FieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <Frame id={id} label={label} hint={hint}>
      <input id={id} className={control} {...props} />
    </Frame>
  );
}

export function TextArea({
  label,
  hint,
  ...props
}: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return (
    <Frame id={id} label={label} hint={hint}>
      <textarea id={id} className={`${control} min-h-24 leading-relaxed`} {...props} />
    </Frame>
  );
}

export function SelectField({
  label,
  hint,
  children,
  ...props
}: FieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <Frame id={id} label={label} hint={hint}>
      <select id={id} className={control} {...props}>
        {children}
      </select>
    </Frame>
  );
}

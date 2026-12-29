"use client";

import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@/lib/api";

export function ErrorMessage({ error }: { error: unknown }) {
  const t = useTranslations("Errors");
  if (!error) return null;
  let text = t("network");
  if (error instanceof ApiError) {
    const code = error.code as Parameters<typeof t.has>[0];
    // Such as {name}: who stands in the way.
    const details = error.details as Record<string, string> | null;
    text = t.has(code) ? t(code as "director_taken", { name: details?.name ?? "" }) : t("unknown");
  }
  return (
    <p role="alert" className="error">
      {text}
    </p>
  );
}

/** Runs one action at a time and keeps its error. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

type FormProps = {
  submit: string;
  onSubmit: (values: Record<string, string>) => Promise<void>;
  children: ReactNode;
  actions?: ReactNode;
  disabled?: boolean;
};

export function Form({ submit, onSubmit, children, actions, disabled }: FormProps) {
  const { busy, error, run } = useAction();

  function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values: Record<string, string> = {};
    new FormData(event.currentTarget).forEach((value, key) => {
      if (typeof value === "string") values[key] = value;
    });
    void run(() => onSubmit(values));
  }

  return (
    <form onSubmit={handle}>
      {children}
      <ErrorMessage error={error} />
      <div className="actions">
        <button type="submit" disabled={busy || disabled}>
          {submit}
        </button>
        {actions}
      </div>
    </form>
  );
}

type FieldProps = Omit<React.ComponentProps<"input">, "id"> & { label: string; hint?: string };

export function Field({ label, hint, ...input }: FieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint && `${id}-hint`} {...input} />
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}

type SelectProps = Omit<React.ComponentProps<"select">, "id"> & { label: string };

export function Select({ label, children, ...select }: SelectProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} {...select}>
        {children}
      </select>
    </div>
  );
}

const PASSWORD_RULES = ["length", "mix", "phrase", "avoid"] as const;

export function NewPasswordField({ label }: { label: string }) {
  const t = useTranslations("PasswordRules");
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name="password"
        type="password"
        autoComplete="new-password"
        aria-describedby={`${id}-rules`}
        minLength={10}
        maxLength={128}
        required
      />
      <ul id={`${id}-rules`} className="rules">
        {PASSWORD_RULES.map((rule) => (
          <li key={rule}>{t(rule)}</li>
        ))}
      </ul>
    </div>
  );
}

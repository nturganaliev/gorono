"use client";

import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { Message } from "./message";

export function ErrorMessage({ error }: { error: unknown }) {
  const t = useTranslations("Errors");
  const all = useTranslations();
  if (!error) return null;

  function explain(): string {
    if (!(error instanceof ApiError)) return t("network");
    const code = error.code as Parameters<typeof t.has>[0];
    if (error.code === "validation_error") {
      const fields = wrongFields(error.details).map((name) => `«${all(LABELS[name])}»`);
      return fields.length ? t("check_fields", { fields: fields.join(", ") }) : t(code);
    }
    // Such as {name}: who stands in the way.
    const details = error.details as Record<string, string> | null;
    if (t.has(code)) return t(code as "director_taken", { name: details?.name ?? "" });
    // The number leads whoever looks after the server to the right line of the log.
    return error.requestId ? t("unknown_number", { number: error.requestId }) : t("unknown");
  }

  return <Message tone="bad">{explain()}</Message>;
}

const LABELS = {
  last_name: "Fields.lastName",
  first_name: "Fields.firstName",
  middle_name: "Fields.middleName",
  email: "Fields.email",
  password: "Fields.password",
  current_password: "Account.current",
  role: "Fields.role",
  school_id: "Fields.school",
  name_ru: "Schools.nameRu",
  name_ky: "Schools.nameKy",
  address: "Schools.address",
  due_at: "Assign.due",
  opens_at: "Assign.opens",
  full_name: "Public.fullName",
} as const;

/** The backend says where each problem is, for example ["body", "email"]. */
function wrongFields(details: unknown): (keyof typeof LABELS)[] {
  if (!Array.isArray(details)) return [];
  const names = (details as { loc?: unknown[] }[]).map((problem) => problem.loc?.at(-1));
  return (Object.keys(LABELS) as (keyof typeof LABELS)[]).filter((name) => names.includes(name));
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

type SelectProps = Omit<React.ComponentProps<"select">, "id"> & { label: string; hint?: string };

export function Select({ label, hint, children, ...select }: SelectProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} aria-describedby={hint && `${id}-hint`} {...select}>
        {children}
      </select>
      {hint && <small id={`${id}-hint`}>{hint}</small>}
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

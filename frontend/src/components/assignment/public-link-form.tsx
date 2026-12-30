"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import { dateValue } from "@/lib/format";
import type { Survey } from "@/lib/survey";
import { Field, Form } from "../form";
import { toast } from "../toasts";
import { MomentFields, momentFrom } from "./moment-fields";

type Props = { survey: Survey; onCreated: () => void };

/** A link through which anybody may answer. */
export function PublicLinkForm({ survey, onCreated }: Props) {
  const t = useTranslations("Assign");
  const [opened] = useState(() => new Date().toISOString());
  const today = dateValue(opened);
  const [opens, setOpens] = useState(today);
  const [once, setOnce] = useState(true);
  // What people get is the latest published version, whatever the draft says now.
  const anonymous = survey.versions[0]?.anonymity_mode === "ANONYMOUS";
  return (
    <Form
      submit={t("createLink")}
      onSubmit={async (values) => {
        await apiFetch("/admin/assignments/public", {
          method: "POST",
          body: {
            survey_id: survey.id,
            opens_at: momentFrom(values, "opens"),
            due_at: momentFrom(values, "due"),
            once,
            response_limit: limitFrom(values),
          },
        });
        toast("linkCreated");
        onCreated();
      }}
    >
      <p>
        {t("publicText")} {anonymous ? t("publicAnonymous") : t("publicNamed")}
      </p>
      <div className="translations">
        <MomentFields name="opens" hint={t("opensHint")} value={opened} onDate={setOpens} />
        <MomentFields name="due" hint={t("dueHint")} min={opens > today ? opens : today} />
      </div>
      <LimitField />
      <label className="checkbox">
        <input
          type="checkbox"
          checked={once}
          onChange={(event) => setOnce(event.currentTarget.checked)}
        />
        <span>
          {t("once")}
          <small>{t("onceHint")}</small>
        </span>
      </label>
    </Form>
  );
}

export function LimitField({ value }: { value?: number | null }) {
  const t = useTranslations("Assign");
  return (
    <Field
      name="limit"
      type="number"
      min={1}
      max={1000000}
      defaultValue={value ?? ""}
      label={t("limit")}
      hint={t("limitHint")}
    />
  );
}

/** Left empty: no limit. */
export const limitFrom = (values: Record<string, string>) =>
  values.limit ? Number(values.limit) : null;

"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import { endOfDay, startOfDay } from "@/lib/format";
import type { Survey } from "@/lib/survey";
import {
  fullName,
  RESPONDENT_ROLES,
  schoolName,
  type Page,
  type RespondentRole,
  type School,
  type User,
} from "@/lib/types";
import { Dialog } from "../dialog";
import { ErrorMessage, Field, Form, useAction } from "../form";

type Props = { survey: Survey; schools: School[]; onCreated: () => void };

const toggle = <T,>(items: T[], item: T) =>
  items.includes(item) ? items.filter((value) => value !== item) : [...items, item];

export function AssignForm({ survey, schools, onCreated }: Props) {
  const t = useTranslations("Assign");
  const roleName = useTranslations("Roles");
  const common = useTranslations("Common");
  const locale = useLocale();
  const [roles, setRoles] = useState<RespondentRole[]>([]);
  const [schoolIds, setSchoolIds] = useState<string[]>([]);
  const [people, setPeople] = useState<User[]>([]);
  const [unlimited, setUnlimited] = useState(false);
  const [confirm, setConfirm] = useState<{ body: object; count: number } | null>(null);
  const permanent = survey.kind === "PERMANENT";
  const chosen = roles.length + schoolIds.length + people.length > 0;
  // What will be assigned is the latest published version, whatever the draft says now.
  const anonymous = survey.versions[0]?.anonymity_mode === "ANONYMOUS";

  return (
    <section className="panel">
      <h2>{t("new")}</h2>
      <fieldset>
        <legend>{t("roles")}</legend>
        <small>{t("rolesHint")}</small>
        {RESPONDENT_ROLES.map((role) => (
          <label className="checkbox" key={role}>
            <input
              type="checkbox"
              checked={roles.includes(role)}
              onChange={() => setRoles(toggle(roles, role))}
            />
            {roleName(role)}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>{t("schools")}</legend>
        <small>{t("schoolsHint")}</small>
        <div className="choices">
          {schools
            .filter((school) => school.is_active)
            .map((school) => (
              <label className="checkbox" key={school.id}>
                <input
                  type="checkbox"
                  checked={schoolIds.includes(school.id)}
                  onChange={() => setSchoolIds(toggle(schoolIds, school.id))}
                />
                {schoolName(school, locale)}
              </label>
            ))}
        </div>
      </fieldset>
      <PeoplePicker people={people} onChange={setPeople} />
      <Form
        submit={t("submit")}
        onSubmit={async (values) => {
          const audience = {
            survey_id: survey.id,
            roles,
            school_ids: schoolIds,
            user_ids: people.map((person) => person.id),
          };
          const { recipients } = await apiFetch<{ recipients: number }>(
            "/admin/assignments/audience",
            { method: "POST", body: audience },
          );
          const body = {
            ...audience,
            opens_at: startOfDay(values.opens ?? ""),
            due_at: endOfDay(values.due ?? ""),
            max_attempts: unlimited ? null : Number(values.attempts ?? 1),
          };
          setConfirm({ body, count: recipients });
        }}
        disabled={!chosen}
      >
        <Field name="opens" type="date" label={t("opens")} hint={t("opensHint")} />
        {permanent ? (
          <p>{t("permanent")}</p>
        ) : (
          <>
            <Field name="due" type="date" label={t("due")} hint={t("dueHint")} />
            {!unlimited && (
              <Field
                name="attempts"
                type="number"
                min={1}
                max={1000}
                defaultValue={1}
                label={t("attempts")}
                required
              />
            )}
            <label className="checkbox">
              <input
                type="checkbox"
                checked={unlimited}
                onChange={(event) => setUnlimited(event.currentTarget.checked)}
              />
              {unlimited ? `${t("attempts")}: ${t("unlimited")}` : t("unlimited")}
            </label>
          </>
        )}
        {!chosen && <p>{t("chooseAudience")}</p>}
      </Form>
      {confirm && (
        <Dialog title={t("confirmTitle")} onClose={() => setConfirm(null)}>
          <Form
            submit={t("submit")}
            onSubmit={async () => {
              await apiFetch("/admin/assignments", { method: "POST", body: confirm.body });
              onCreated();
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setConfirm(null)}>
                {common("cancel")}
              </button>
            }
          >
            <p>{t("confirmText", { count: confirm.count })}</p>
            {anonymous && confirm.count < 5 && <p>{t("fewAnonymous")}</p>}
          </Form>
        </Dialog>
      )}
    </section>
  );
}

type PeopleProps = { people: User[]; onChange: (people: User[]) => void };

function PeoplePicker({ people, onChange }: PeopleProps) {
  const t = useTranslations("Assign");
  const users = useTranslations("Users");
  const [found, setFound] = useState<User[] | null>(null);
  const { busy, error, run } = useAction();
  const others = found?.filter(
    (user) => user.membership?.role !== "GORONO_ADMIN" && !people.some((p) => p.id === user.id),
  );
  const row = (user: User, action: "add" | "remove", next: User[]) => (
    <li key={user.id}>
      {fullName(user)}, {user.email}{" "}
      <button
        type="button"
        className="secondary small"
        aria-label={`${t(action)}: ${fullName(user)}`}
        onClick={() => onChange(next)}
      >
        {t(action)}
      </button>
    </li>
  );

  return (
    <fieldset>
      <legend>{t("people")}</legend>
      <small>{t("peopleHint")}</small>
      {people.length > 0 && (
        <ul>{people.map((user) => row(user, "remove", people.filter((p) => p !== user)))}</ul>
      )}
      <form
        className="filters"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const q = String(new FormData(event.currentTarget).get("q")).trim();
          const params = new URLSearchParams({ status: "ACTIVE", limit: "20", q });
          void run(async () =>
            setFound((await apiFetch<Page<User>>(`/admin/users?${params}`)).items),
          );
        }}
      >
        <Field name="q" type="search" label={users("search")} maxLength={100} required />
        <button type="submit" className="secondary" disabled={busy}>
          {t("find")}
        </button>
      </form>
      <ErrorMessage error={error} />
      {found?.length === 0 && <p role="status">{users("empty")}</p>}
      {!!others?.length && <ul>{others.map((user) => row(user, "add", [...people, user]))}</ul>}
    </fieldset>
  );
}

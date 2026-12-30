"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { apiFetch } from "@/lib/api";
import { isWithin, placeLine } from "@/lib/places";
import { dateValue, endOfDay, startOfDay } from "@/lib/format";
import type { Survey } from "@/lib/survey";
import {
  fullName,
  hasSchool,
  RESPONDENT_ROLES,
  schoolName,
  type Page,
  type RespondentRole,
  type School,
  type User,
} from "@/lib/types";
import { PlaceSelect, usePlaces } from "../place-select";
import { Dialog } from "../dialog";
import { ErrorMessage, Field, Form, useAction } from "../form";
import { Message } from "@/components/message";
import { toast } from "@/components/toasts";

type Props = { survey: Survey; schools: School[]; onCreated: () => void };

const toggle = <T,>(items: T[], item: T) =>
  items.includes(item) ? items.filter((value) => value !== item) : [...items, item];

const SCHOOL_ROLES = RESPONDENT_ROLES.filter(hasSchool);

export function AssignForm({ survey, schools, onCreated }: Props) {
  const t = useTranslations("Assign");
  const roleName = useTranslations("Roles");
  const common = useTranslations("Common");
  const locale = useLocale();
  const [roles, setRoles] = useState<RespondentRole[]>([]);
  const [schoolIds, setSchoolIds] = useState<string[]>([]);
  const [people, setPeople] = useState<User[]>([]);
  const places = usePlaces();
  const [place, setPlace] = useState("");
  const [today] = useState(() => dateValue(new Date().toISOString()));
  const [opens, setOpens] = useState(today);
  const [unlimited, setUnlimited] = useState(false);
  const [confirm, setConfirm] = useState<{ body: object; count: number } | null>(null);
  // School 2 comes before school 10.
  const open = schools
    .filter((school) => school.is_active)
    .sort((a, b) =>
      schoolName(a, locale).localeCompare(schoolName(b, locale), locale, { numeric: true }),
    );
  // To the API no school means all of them: later ones too, and specialists, who have no school.
  const everySchool = open.length > 1 && schoolIds.length === open.length;
  const permanent = survey.kind === "PERMANENT";
  const chosen = roles.length + schoolIds.length + people.length > 0;
  // What will be assigned is the latest published version, whatever the draft says now.
  const anonymous = survey.versions[0]?.anonymity_mode === "ANONYMOUS";

  return (
    <section className="panel">
      <h2>{t("new")}</h2>
      <Choices
        title={t("roles")}
        hint={t("rolesHint")}
        options={RESPONDENT_ROLES.map((role) => ({ id: role, name: roleName(role) }))}
        chosen={roles}
        onChange={setRoles}
      />
      <Choices
        title={t("schools")}
        hint={t("schoolsHint")}
        options={open
          .filter((school) => isWithin(places, school, place))
          .map((school) => ({
            id: school.id,
            name: schoolName(school, locale),
            note: placeLine(places, school, locale),
          }))}
        chosen={schoolIds}
        onChange={setSchoolIds}
      >
        {open.some((school) => school.place_id) && (
          <div className="filters">
            <PlaceSelect places={places} value={place} onChange={setPlace} filter />
          </div>
        )}
        {schoolIds.length > 0 && <p role="status">{t("chosen", { count: schoolIds.length })}</p>}
      </Choices>
      <PeoplePicker people={people} onChange={setPeople} />
      <Form
        submit={t("submit")}
        onSubmit={async (values) => {
          const audience = {
            survey_id: survey.id,
            roles: everySchool && !roles.length ? SCHOOL_ROLES : roles,
            school_ids: everySchool ? [] : schoolIds,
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
        <div className="translations">
          <Field
            name="opens"
            type="date"
            label={t("opens")}
            hint={t("opensHint")}
            value={opens}
            onChange={(event) => setOpens(event.currentTarget.value)}
            required
          />
          <Field
            name="due"
            type="date"
            label={t("due")}
            hint={t("dueHint")}
            min={opens > today ? opens : today}
            required
          />
        </div>
        {permanent ? (
          <p>{t("permanent")}</p>
        ) : (
          <>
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
              toast("assigned", { count: confirm.count });
              onCreated();
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setConfirm(null)}>
                {common("cancel")}
              </button>
            }
          >
            <p>{t("confirmText", { count: confirm.count })}</p>
            {anonymous && confirm.count < 5 && <Message tone="warn">{t("fewAnonymous")}</Message>}
          </Form>
        </Dialog>
      )}
    </section>
  );
}

type ChoicesProps<T> = {
  title: string;
  hint: string;
  options: { id: T; name: string; note?: string }[];
  chosen: T[];
  onChange: (chosen: T[]) => void;
  /** Shortens `options`; what is already chosen stays chosen. */
  children?: ReactNode;
};

function Choices<T extends string>({
  title,
  hint,
  options,
  chosen,
  onChange,
  children,
}: ChoicesProps<T>) {
  const t = useTranslations("Assign");
  const ids = options.map((option) => option.id);
  const ticked = ids.filter((id) => chosen.includes(id)).length;
  const all = ids.length > 0 && ticked === ids.length;
  const others = chosen.filter((id) => !ids.includes(id));
  return (
    <fieldset>
      <legend>{title}</legend>
      <small>{hint}</small>
      {children}
      {options.length > 1 && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={all}
            ref={(box) => {
              if (box) box.indeterminate = ticked > 0 && !all;
            }}
            onChange={() => onChange(all ? others : [...others, ...ids])}
          />
          <strong>{t("selectAll")}</strong>
        </label>
      )}
      <div className="choices">
        {options.map(({ id, name, note }) => (
          <label className="checkbox" key={id}>
            <input
              type="checkbox"
              checked={chosen.includes(id)}
              onChange={() => onChange(toggle(chosen, id))}
            />
            <span>
              {name}
              {note && <small>{note}</small>}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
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
        <ul>
          {people.map((user) =>
            row(
              user,
              "remove",
              people.filter((p) => p !== user),
            ),
          )}
        </ul>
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

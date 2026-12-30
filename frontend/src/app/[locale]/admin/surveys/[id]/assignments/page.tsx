"use client";

import { useLocale, useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AssignForm } from "@/components/assignment/assign-form";
import { CopyLink } from "@/components/assignment/copy-link";
import { MomentFields, momentFrom } from "@/components/assignment/moment-fields";
import { LimitField, limitFrom, PublicLinkForm } from "@/components/assignment/public-link-form";
import { Dialog } from "@/components/dialog";
import { ErrorMessage, Form, useAction } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pill } from "@/components/pill";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import type { Assignment, AssignmentStatus, Channel } from "@/lib/assignment";
import { formatDateTime } from "@/lib/format";
import { counts } from "@/lib/progress";
import { anyText, type Survey } from "@/lib/survey";
import { schoolName, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Message } from "@/components/message";
import { toast } from "@/components/toasts";

type Open = { assignment: Assignment; action: "close" | "due" };

export default function AssignmentsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { id } = useParams<{ id: string }>();
  const survey = useApi<Survey>(`/admin/surveys/${id}`);
  const schools = useApi<School[]>("/admin/schools");
  const list = useApi<Assignment[]>(`/admin/assignments?survey_id=${id}`);
  const [open, setOpen] = useState<Open | null>(null);
  const [channel, setChannel] = useState<Channel>("ACCOUNTS");
  const { busy, error, run } = useAction();

  /** What is left out stays as it is. */
  async function update(
    assignment: Assignment,
    status: AssignmentStatus,
    changes: {
      opens_at?: string | null;
      due_at?: string | null;
      response_limit?: number | null;
    } = {},
  ) {
    const path = `/admin/assignments/${assignment.id}`;
    await apiFetch(path, { method: "PUT", body: { status, ...changes } });
    if (status === assignment.status) toast("dueChanged");
    else toast(({ ACTIVE: "resumed", PAUSED: "paused", CLOSED: "closed" } as const)[status]);
    setOpen(null);
    list.reload();
  }

  if (!survey.data || !schools.data || !list.data) {
    return (
      <LoadState
        error={survey.error ?? schools.error ?? list.error}
        reload={() => {
          survey.reload();
          schools.reload();
          list.reload();
        }}
      />
    );
  }

  const names = new Map(schools.data.map((school) => [school.id, schoolName(school, locale)]));
  function audience({ targets }: Assignment) {
    const chosen = targets.flatMap((x) =>
      x.school_id ? [names.get(x.school_id) ?? t("Schools.deleted")] : [],
    );
    const roles = targets.flatMap((x) => (x.role ? [t(`Roles.${x.role}`)] : []));
    const people = targets.filter((x) => x.user_id).length;
    return [
      chosen.join(", ") || (roles.length > 0 && t("Assign.allSchools")),
      roles.join(", "),
      people > 0 && t("Assign.peopleCount", { count: people }),
    ]
      .filter(Boolean)
      .join(" · ");
  }

  return (
    <>
      <p>
        <Link href={`/admin/surveys/${id}`}>{t("Assign.back")}</Link>
      </p>
      <h1>
        {t("Assign.title")}: {anyText(survey.data.content.title, locale)}
      </h1>
      <ErrorMessage error={error} />
      {list.data.length === 0 && (
        <p role="status" className="empty">
          {t("Assign.empty")}
        </p>
      )}
      {list.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Assign.audience")}</th>
              <th scope="col">{t("Assign.dates")}</th>
              <th scope="col">{t("Assign.done")}</th>
              <th scope="col">{t("Users.status")}</th>
            </tr>
          </thead>
          <tbody>
            {list.data.map((item) => (
              <tr key={item.id}>
                <td>
                  {item.public_url ? (
                    <>
                      {t("Assign.publicLink")}
                      {item.status !== "CLOSED" && <CopyLink url={item.public_url} />}
                    </>
                  ) : (
                    audience(item)
                  )}
                  {(!item.public_url || item.status === "CLOSED") && <br />}
                  {t("Surveys.version", { number: item.version_number })}
                </td>
                <td data-label={t("Assign.dates")}>
                  {formatDateTime(item.opens_at)} –{" "}
                  {item.due_at ? formatDateTime(item.due_at) : t("Assign.noDue")}
                </td>
                <td data-label={t("Assign.done")}>
                  {item.channel === "PUBLIC" ? (
                    item.response_limit ? (
                      t("Assign.answersOf", {
                        submitted: item.submitted,
                        limit: item.response_limit,
                      })
                    ) : (
                      item.submitted
                    )
                  ) : item.recipients > 0 ? (
                    <Link href={`/admin/surveys/${id}/assignments/${item.id}`}>
                      {t("Assign.doneOf", counts(item))}
                    </Link>
                  ) : (
                    t("Assign.doneOf", counts(item))
                  )}
                  {(item.recipients > 0 || item.channel === "PUBLIC") && (
                    <>
                      <br />
                      <Link href={`/admin/results/${item.id}`}>{t("Results.link")}</Link>
                    </>
                  )}
                </td>
                <td>
                  {item.status === "ACTIVE" && (!item.started || item.ended) ? (
                    <Pill state={item.ended ? "CLOSED" : "planned"}>
                      {t(item.ended ? "Assign.ended" : "Assign.notStarted")}
                    </Pill>
                  ) : (
                    <Pill state={item.status}>{t(`AssignmentStatus.${item.status}`)}</Pill>
                  )}
                  {item.status !== "CLOSED" && (
                    <div className="actions">
                      <button
                        type="button"
                        className="secondary small"
                        disabled={busy}
                        onClick={() => {
                          const next = item.status === "ACTIVE" ? "PAUSED" : "ACTIVE";
                          void run(() => update(item, next));
                        }}
                      >
                        {item.status === "ACTIVE" ? t("Assign.pause") : t("Assign.resume")}
                      </button>
                      <button
                        type="button"
                        className="secondary small"
                        onClick={() => setOpen({ assignment: item, action: "due" })}
                      >
                        {t("Assign.changeDue")}
                      </button>
                      <button
                        type="button"
                        className="secondary small"
                        onClick={() => setOpen({ assignment: item, action: "close" })}
                      >
                        {t("Assign.close")}
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {survey.data.status === "PUBLISHED" ? (
        <section className="panel">
          <h2>{t("Assign.new")}</h2>
          {survey.data.assessment_type === "SURVEY" && (
            <div className="actions" role="group" aria-label={t("Assign.audience")}>
              {(["ACCOUNTS", "PUBLIC"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  className="secondary"
                  aria-pressed={value === channel}
                  onClick={() => setChannel(value)}
                >
                  {t(`Assign.${value}`)}
                </button>
              ))}
            </div>
          )}
          {channel === "PUBLIC" ? (
            <PublicLinkForm
              key={list.data.length}
              survey={survey.data}
              onCreated={() => {
                list.reload();
                window.scrollTo(0, 0);
              }}
            />
          ) : (
            <AssignForm
              key={list.data.length}
              survey={survey.data}
              schools={schools.data}
              onCreated={list.reload}
            />
          )}
        </section>
      ) : (
        <Message tone="info">{t("Assign.notPublished")}</Message>
      )}

      {open && (
        <Dialog
          title={open.action === "close" ? t("Assign.closeTitle") : t("Assign.changeDue")}
          onClose={() => setOpen(null)}
        >
          <Form
            submit={open.action === "close" ? t("Assign.close") : t("Common.save")}
            onSubmit={(values) => {
              const { assignment } = open;
              if (open.action === "close") return update(assignment, "CLOSED");
              return update(assignment, assignment.status, {
                opens_at: momentFrom(values, "opens", assignment.opens_at),
                due_at: momentFrom(values, "due", assignment.due_at),
                ...(assignment.channel === "PUBLIC" && { response_limit: limitFrom(values) }),
              });
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setOpen(null)}>
                {t("Common.cancel")}
              </button>
            }
          >
            {open.action === "close" ? (
              <p>{t(open.assignment.public_url ? "Assign.closeLinkText" : "Assign.closeText")}</p>
            ) : (
              <>
                <MomentFields
                  name="opens"
                  hint={t(open.assignment.started ? "Assign.opensFixed" : "Assign.opensHint")}
                  value={open.assignment.opens_at}
                  disabled={open.assignment.started}
                />
                <MomentFields
                  name="due"
                  hint={t("Assign.dueHint")}
                  value={open.assignment.due_at}
                />
                {open.assignment.channel === "PUBLIC" && (
                  <LimitField value={open.assignment.response_limit} />
                )}
              </>
            )}
          </Form>
        </Dialog>
      )}
    </>
  );
}

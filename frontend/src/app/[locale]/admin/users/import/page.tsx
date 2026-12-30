"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ErrorMessage, Field, useAction } from "@/components/form";
import { Pager } from "@/components/pager";
import { Link } from "@/i18n/navigation";
import { apiFetch, download } from "@/lib/api";
import { usePaged } from "@/lib/paging";
import type { ImportRow, TemporaryPasswords } from "@/lib/types";
import { Message } from "@/components/message";
import { PasswordsMade } from "@/components/users/passwords-made";
import { ChangeField, WayField, type Way } from "@/components/users/reset-dialog";

export default function ImportPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { busy, error, run } = useAction();
  const [rows, setRows] = useState<ImportRow[] | null>(null);
  const [invited, setInvited] = useState<number | null>(null);
  const [way, setWay] = useState<Way>("password");
  const [change, setChange] = useState(true);
  const [made, setMade] = useState<TemporaryPasswords | null>(null);

  const people = rows?.flatMap((row) => row.person ?? []) ?? [];
  const skipped = (rows?.length ?? 0) - people.length;

  // Whatever needs correcting comes first.
  const paged = usePaged(
    (rows ?? []).toSorted((a, b) => Number(!a.problems.length) - Number(!b.problems.length)),
  );

  const check = (file: File | undefined) =>
    run(async () => {
      setRows(null);
      setInvited(null);
      setMade(null);
      if (!file) return;
      const path = `/admin/users/import/check?locale=${locale}`;
      setRows(await apiFetch<ImportRow[]>(path, { method: "POST", body: file, slow: true }));
    });

  const add = () =>
    run(async () => {
      if (way === "password") {
        const path = `/admin/users/import/with-passwords?locale=${locale}`;
        const body = { people, change_at_login: change };
        setMade(await apiFetch<TemporaryPasswords>(path, { method: "POST", body, slow: true }));
        setRows(null);
        return;
      }
      const answer = await apiFetch<{ invited: number }>("/admin/users/import", {
        method: "POST",
        body: { people },
        slow: true,
      });
      setRows(null);
      setInvited(answer.invited);
    });

  return (
    <>
      <p>
        <Link href="/admin/users">{t("Import.back")}</Link>
      </p>
      <h1>{t("Users.import")}</h1>
      <ol>
        <li>
          <p>{t("Import.template")}</p>
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() =>
              run(() =>
                download(`/admin/users/import/template?locale=${locale}`, t("Import.templateName")),
              )
            }
          >
            {t("Import.download")}
          </button>
        </li>
        <li>
          <p>{t("Import.fill")}</p>
        </li>
        <li>
          <Field
            type="file"
            accept=".xlsx"
            label={t("Import.choose")}
            disabled={busy}
            // Choosing the same file again, once corrected, must count as a change.
            onClick={(event) => (event.currentTarget.value = "")}
            onChange={(event) => void check(event.currentTarget.files?.[0])}
          />
        </li>
      </ol>
      {busy && <p role="status">{t("App.loading")}</p>}
      <ErrorMessage error={error} />
      {made && <PasswordsMade made={made} />}
      {invited !== null && <Message tone="ok">{t("Import.done", { count: invited })}</Message>}
      {rows && (
        <section className="status">
          <h2>{t("Import.checkTitle")}</h2>
          {people.length > 0 && (
            <Message tone="ok">{t("Import.ready", { count: people.length })}</Message>
          )}
          {skipped > 0 && <Message tone="warn">{t("Import.skipped", { count: skipped })}</Message>}
          {people.length > 0 && (
            <>
              <WayField way={way} setWay={setWay} linkText="sendInvitation" />
              {way === "password" ? (
                <ChangeField change={change} setChange={setChange} />
              ) : (
                <p>{t("Users.invitationNote")}</p>
              )}
              <button type="button" disabled={busy} onClick={() => void add()}>
                {t(way === "link" ? "Import.send" : "Import.add", { count: people.length })}
              </button>
            </>
          )}
          <table>
            <thead>
              <tr>
                <th scope="col">{t("Import.row")}</th>
                <th scope="col">{t("Users.name")}</th>
                <th scope="col">{t("Fields.role")}</th>
                <th scope="col">{t("Users.status")}</th>
              </tr>
            </thead>
            <tbody>
              {paged.rows.map((row) => (
                <tr key={row.number}>
                  <td data-label={t("Import.row")}>{row.number}</td>
                  <td>
                    <strong>{row.name}</strong>
                    <br />
                    {row.email}
                  </td>
                  <td>
                    {row.role}
                    <br />
                    {row.school}
                  </td>
                  <td>
                    {row.problems.length === 0
                      ? t("Import.ok")
                      : row.problems.map((problem) => (
                          <div key={problem} className="error">
                            {t(`Import.problem.${problem}`)}
                          </div>
                        ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager {...paged.pager} />
        </section>
      )}
    </>
  );
}

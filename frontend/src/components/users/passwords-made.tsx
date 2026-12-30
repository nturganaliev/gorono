"use client";

import { useLocale, useTranslations } from "next-intl";
import { Message } from "@/components/message";
import { Pager } from "@/components/pager";
import { save } from "@/lib/api";
import { usePaged } from "@/lib/paging";
import { schoolName, type TemporaryPasswords } from "@/lib/types";

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

/** Passwords of many people at once. The site cannot show them again. */
export function PasswordsMade({ made }: { made: TemporaryPasswords }) {
  const t = useTranslations();
  const locale = useLocale();
  const paged = usePaged(made.people);

  function download() {
    const bytes = Uint8Array.from(atob(made.file), (char) => char.charCodeAt(0));
    save(new Blob([bytes], { type: XLSX }), t("Passwords.fileName"));
  }

  return (
    <section>
      <Message tone="ok">{t("Passwords.made", { count: made.people.length })}</Message>
      <Message tone="warn">{t("Passwords.once")}</Message>
      <button type="button" onClick={download}>
        {t("Passwords.download")}
      </button>
      <p>{t("Passwords.after")}</p>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Users.name")}</th>
            <th scope="col">{t("Fields.school")}</th>
            <th scope="col">{t("Users.temporaryTitle")}</th>
          </tr>
        </thead>
        <tbody>
          {paged.rows.map((person) => (
            <tr key={person.email}>
              <td>
                <strong>{person.name}</strong>
                <br />
                {person.email}
              </td>
              <td>
                {t(`Roles.${person.role}`)}
                {person.school && (
                  <>
                    <br />
                    {schoolName(person.school, locale)}
                  </>
                )}
              </td>
              <td data-label={t("Users.temporaryTitle")}>
                <code>{person.password}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager {...paged.pager} />
    </section>
  );
}

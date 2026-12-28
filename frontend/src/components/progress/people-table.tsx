"use client";

import { useTranslations } from "next-intl";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { usePaged } from "@/lib/paging";
import type { AssignmentPeople } from "@/lib/progress";
import { fullName } from "@/lib/types";

export function PeopleTable({ people }: Pick<AssignmentPeople, "people">) {
  const t = useTranslations();
  const paged = usePaged(people);
  return (
    <>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Users.name")}</th>
            <th scope="col">{t("Fields.role")}</th>
            <th scope="col">{t("School.progress")}</th>
          </tr>
        </thead>
        <tbody>
          {paged.rows.map((person) => (
            <tr key={person.user_id}>
              <td>{fullName(person)}</td>
              <td>{t(`Roles.${person.role}`)}</td>
              <td>
                <Pill state={person.progress}>{t(`Progress.${person.progress}`)}</Pill>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager {...paged.pager} />
    </>
  );
}

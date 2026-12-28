"use client";

import { useTranslations } from "next-intl";
import type { AssignmentPeople } from "@/lib/progress";
import { fullName } from "@/lib/types";

export function PeopleTable({ people }: Pick<AssignmentPeople, "people">) {
  const t = useTranslations();
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">{t("Users.name")}</th>
          <th scope="col">{t("Fields.role")}</th>
          <th scope="col">{t("School.progress")}</th>
        </tr>
      </thead>
      <tbody>
        {people.map((person) => (
          <tr key={person.user_id}>
            <td>{fullName(person)}</td>
            <td>{t(`Roles.${person.role}`)}</td>
            <td>{t(`Progress.${person.progress}`)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

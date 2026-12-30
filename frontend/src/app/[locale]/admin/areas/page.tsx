"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { HeatTable } from "@/components/dashboard/heat-table";
import { SurveySelect } from "@/components/dashboard/survey-select";
import { Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { Shares } from "@/components/progress/shares";
import { Link } from "@/i18n/navigation";
import type { Area, Areas, AreaSchool } from "@/lib/dashboards";
import { usePaged } from "@/lib/paging";
import { placeName } from "@/lib/places";
import { counts } from "@/lib/progress";
import { percent, query } from "@/lib/results";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const FEW = 5;

/** Who falls behind and whom to help first. */
export default function AreasPage() {
  const t = useTranslations();
  const locale = useLocale();
  const [filter, setFilter] = useState({ assignment_id: "", role: "" });
  const [areaId, setAreaId] = useState<string | null>(null);
  const found = useApi<Areas>(`/admin/areas${query(filter)}`);
  const data = found.latest;
  if (!data || found.error) return <LoadState error={found.error} reload={found.reload} />;

  const { survey } = data;
  const area = data.areas.find(({ place }) => place && place.id === areaId);
  const nameOf = ({ place }: Area) => (place ? placeName(place, locale) : t("Areas.noPlace"));
  const names = new Map(data.areas.map((item) => [item.place?.id ?? null, nameOf(item)]));
  const schools = area ? data.schools.filter((row) => row.area_id === areaId) : data.schools;
  const scope = area ? nameOf(area) : t("Areas.everywhere");
  return (
    <>
      <h1>{t("Nav.areas")}</h1>
      <p className="lead">{t("Areas.text")}</p>
      {!survey ? (
        <p role="status" className="empty">
          {t("Areas.empty")}
        </p>
      ) : (
        <>
          <form className="board-filter" role="search" onSubmit={(event) => event.preventDefault()}>
            <SurveySelect
              surveys={data.surveys}
              value={survey.id}
              onChange={(assignment_id) => setFilter({ role: "", assignment_id })}
            />
            <Select
              label={t("Fields.role")}
              value={filter.role}
              onChange={(event) => setFilter({ ...filter, role: event.currentTarget.value })}
            >
              <option value="">{t("Results.anyRole")}</option>
              {data.roles.map((role) => (
                <option key={role} value={role}>
                  {t(`Roles.${role}`)}
                </option>
              ))}
            </Select>
            <Link href={`/admin/surveys/${survey.survey_id}/assignments/${survey.id}`}>
              {t("Overview.openProgress")}
            </Link>
          </form>
          <div className="board">
            <section className="card">
              <div className="card-head">
                <div>
                  <h2>{area ? scope : t("Areas.byArea")}</h2>
                  <p>{t(area ? "Areas.itsSchools" : "Areas.byAreaText")}</p>
                </div>
                {area && (
                  <button type="button" className="secondary" onClick={() => setAreaId(null)}>
                    {t("Areas.back")}
                  </button>
                )}
              </div>
              {area ? (
                <Shares
                  key={areaId}
                  rows={schools.map((row) => ({
                    ...counts(row),
                    id: row.school.id,
                    label: schoolName(row.school, locale),
                  }))}
                />
              ) : (
                <Shares
                  rows={data.areas.map((row) => ({
                    ...counts(row),
                    id: row.place?.id ?? "",
                    label: row.place ? (
                      <button
                        type="button"
                        className="link"
                        onClick={() => setAreaId(row.place!.id)}
                      >
                        {nameOf(row)}
                      </button>
                    ) : (
                      nameOf(row)
                    ),
                  }))}
                />
              )}
              <p className="total">
                {t("Areas.total", {
                  scope,
                  share: percent((area ?? data).submitted, (area ?? data).recipients),
                  part: (area ?? data).submitted,
                  total: (area ?? data).recipients,
                })}
              </p>
            </section>
            <section className="card">
              <div className="card-head">
                <div>
                  <h2>{t("Areas.byRole")}</h2>
                  <p>{t("Areas.byRoleText")}</p>
                </div>
              </div>
              <HeatTable
                label={t("Areas.byRole")}
                corner={t("Places.district")}
                columns={data.roles
                  .filter((role) => !filter.role || role === filter.role)
                  .map((role) => ({ id: role, name: t(`Roles.${role}`) }))}
                rows={data.areas.map((item) => ({
                  id: item.place?.id ?? "",
                  name: nameOf(item),
                  cells: data.roles
                    .filter((role) => !filter.role || role === filter.role)
                    .map((role) => {
                      const cell = item.roles.find((one) => one.role === role);
                      return cell ? { part: cell.submitted, total: cell.recipients } : null;
                    }),
                }))}
              />
            </section>
            <Behind
              key={`${survey.id} ${areaId}`}
              scope={scope}
              rows={schools.filter((row) => row.submitted < row.recipients)}
            />
            <Best
              scope={scope}
              names={names}
              rows={[...schools]
                .reverse()
                .filter((row) => row.submitted > 0)
                .slice(0, FEW)}
            />
          </div>
        </>
      )}
    </>
  );
}

function Behind({ rows, scope }: { rows: AreaSchool[]; scope: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const [all, setAll] = useState(false);
  const paged = usePaged(rows);
  const knowsWeek = rows.some(({ week }) => week !== null);
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t("Areas.behind")}</h2>
          <p>{rows.length ? scope : t("Areas.nobodyBehind")}</p>
        </div>
      </div>
      {rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Fields.school")}</th>
              <th scope="col">{t("Today.answered")}</th>
              {knowsWeek && <th scope="col">{t("Areas.week")}</th>}
            </tr>
          </thead>
          <tbody>
            {(all ? paged.rows : rows.slice(0, FEW)).map((row) => (
              <tr key={row.school.id}>
                <td>{schoolName(row.school, locale)}</td>
                <td data-label={t("Today.answered")}>
                  {t("Areas.of", { part: row.submitted, total: row.recipients })}
                </td>
                {knowsWeek && (
                  <td data-label={t("Areas.week")}>
                    +{row.week} {row.pace && <Pill state={row.pace}>{t(`Areas.${row.pace}`)}</Pill>}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {all ? (
        <Pager {...paged.pager} />
      ) : (
        rows.length > FEW && (
          <p className="total">
            <button type="button" className="link" onClick={() => setAll(true)}>
              {t("Areas.showAll", { count: rows.length })}
            </button>
          </p>
        )
      )}
    </section>
  );
}

type BestProps = { rows: AreaSchool[]; scope: string; names: Map<string | null, string> };

function Best({ rows, scope, names }: BestProps) {
  const t = useTranslations();
  const locale = useLocale();
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t("Areas.best")}</h2>
          <p>{rows.length ? scope : t("Areas.nobodyYet")}</p>
        </div>
      </div>
      {rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Fields.school")}</th>
              <th scope="col">{t("Places.district")}</th>
              <th scope="col">{t("Today.answered")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.school.id}>
                <td>{schoolName(row.school, locale)}</td>
                <td data-label={t("Places.district")}>{names.get(row.area_id)}</td>
                <td data-label={t("Today.answered")}>
                  {t("Areas.of", { part: row.submitted, total: row.recipients })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

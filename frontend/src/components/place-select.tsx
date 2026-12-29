"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { childrenOf, fullAddress, isWithin, pathTo, placeName, type Place } from "@/lib/places";
import { schoolName, type SchoolChoice } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Select } from "./form";

const LEVELS = ["oblast", "district", "village"] as const;

type PlaceProps = {
  places: Place[];
  /** The lowest place chosen so far; empty for none. */
  value: string;
  onChange: (value: string) => void;
  /** For narrowing a list: anything may stay open, and a single oblast is no choice. */
  filter?: boolean;
};

/** Oblast, then district, then village: each list depends on the one before it. */
export function PlaceSelect({ places, value, onChange, filter = false }: PlaceProps) {
  const t = useTranslations("Places");
  const locale = useLocale();
  const path = pathTo(places, value);
  const oblasts = childrenOf(places, null, locale);
  const only = filter && oblasts.length === 1 ? oblasts[0]!.id : null;
  const parents = only ? [only, path[1]?.id] : [null, path[0]?.id, path[1]?.id];

  return parents.map((parent, index) => {
    if (parent === undefined) return null;
    const depth = only ? index + 1 : index;
    const options = childrenOf(places, parent, locale);
    if (!options.length) return null;
    const level = LEVELS[depth]!;
    return (
      <Select
        key={level}
        label={t(level)}
        value={path[depth]?.id ?? ""}
        onChange={(event) => onChange(event.currentTarget.value || (index && parent) || "")}
        required={!filter && level !== "village"}
      >
        <option value="">{t(filter ? "any" : level === "village" ? "notListed" : "choose")}</option>
        {options.map((place) => (
          <option key={place.id} value={place.id}>
            {placeName(place, locale)}
          </option>
        ))}
      </Select>
    );
  });
}

export const usePlaces = () => useApi<Place[]>("/places").data ?? [];

export function FullAddress({ children }: { children: string }) {
  const t = useTranslations("Places");
  return (
    children && (
      <p>
        <small>{t("fullAddress", { address: children })}</small>
      </p>
    )
  );
}

type SchoolProps = { schools: SchoolChoice[]; currentId?: string };

const byName = (schools: SchoolChoice[], locale: string) =>
  [...schools].sort((a, b) =>
    schoolName(a, locale).localeCompare(schoolName(b, locale), locale, { numeric: true }),
  );

/** Many schools share a name, so the place stands next to it. */
function schoolLabel(places: Place[], school: SchoolChoice, locale: string) {
  const last = pathTo(places, school.place_id).at(-1);
  const name = schoolName(school, locale);
  return last ? `${name} (${placeName(last, locale)})` : name;
}

type FilterProps = {
  schools: SchoolChoice[];
  place: string;
  school: string;
  onChange: (chosen: { place_id: string; school_id: string }) => void;
};

/** Narrows a list by place and then by school. A place alone means all its schools. */
export function SchoolFilter({ schools, place, school, onChange }: FilterProps) {
  const t = useTranslations();
  const locale = useLocale();
  const places = usePlaces();
  return (
    <>
      {schools.some((item) => item.place_id) && (
        <PlaceSelect
          places={places}
          value={place}
          onChange={(id) => {
            const stays = schools.some((item) => item.id === school && isWithin(places, item, id));
            onChange({ place_id: id, school_id: stays ? school : "" });
          }}
          filter
        />
      )}
      <Select
        label={t("Fields.school")}
        value={school}
        onChange={(event) => onChange({ place_id: place, school_id: event.currentTarget.value })}
      >
        <option value="">{t("Results.anySchool")}</option>
        {byName(
          schools.filter((item) => isWithin(places, item, place)),
          locale,
        ).map((item) => (
          <option key={item.id} value={item.id}>
            {schoolLabel(places, item, locale)}
          </option>
        ))}
      </Select>
    </>
  );
}

/** The place only shortens the list of schools; it is not sent. */
export function SchoolPicker({ schools, currentId }: SchoolProps) {
  const t = useTranslations("Fields");
  const locale = useLocale();
  const places = usePlaces();
  const [place, setPlace] = useState("");
  const [chosen, setChosen] = useState(currentId ?? "");
  const within = (id: string) => schools.filter((school) => isWithin(places, school, id));
  const shown = byName(within(place), locale);
  const school = shown.find((item) => item.id === chosen);

  function choosePlace(id: string) {
    setPlace(id);
    const [first, ...others] = within(id);
    // Many villages have one school, so the village already answers the question.
    if (id && first && !others.length) setChosen(first.id);
  }

  return (
    <>
      {schools.some((school) => school.place_id) && (
        <PlaceSelect places={places} value={place} onChange={choosePlace} filter />
      )}
      <Select
        name="school_id"
        label={t("school")}
        value={school?.id ?? ""}
        onChange={(event) => setChosen(event.currentTarget.value)}
        required
      >
        <option value="" disabled>
          {t("choose")}
        </option>
        {shown.map((school) => (
          <option key={school.id} value={school.id}>
            {schoolLabel(places, school, locale)}
          </option>
        ))}
      </Select>
      <FullAddress>
        {school?.address ? fullAddress(places, school.place_id, school.address, locale) : ""}
      </FullAddress>
    </>
  );
}

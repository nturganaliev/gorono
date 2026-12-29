import type { PublicSchool } from "./types";

/** An oblast; a district or city in it; a village in a district. */
export type Place = { id: string; parent_id: string | null; name_ru: string; name_ky: string };

export const placeName = (place: Place, locale: string) =>
  locale === "ky" ? place.name_ky : place.name_ru;

/** From the oblast down to the place itself. */
export function pathTo(places: Place[], id: string | null | undefined): Place[] {
  const place = places.find((item) => item.id === id);
  return place ? [...pathTo(places, place.parent_id), place] : [];
}

export const childrenOf = (places: Place[], id: string | null, locale: string) =>
  places
    .filter((place) => place.parent_id === id)
    .sort((a, b) => placeName(a, locale).localeCompare(placeName(b, locale), locale));

export const isWithin = (places: Place[], school: PublicSchool, place: string) =>
  !place || pathTo(places, school.place_id).some((item) => item.id === place);

/** "Кочкорский район, Кок-Джар": the oblast is the same for everyone. */
export const placeLine = (places: Place[], school: PublicSchool, locale: string) =>
  pathTo(places, school.place_id)
    .slice(1)
    .map((place) => placeName(place, locale))
    .join(", ");

/** "Нарынская область, Кочкорский район, Кок-Джар, улица Бейшеев Адамаалы, 60" */
export const fullAddress = (places: Place[], id: string | null, street: string, locale: string) =>
  [...pathTo(places, id).map((place) => placeName(place, locale)), street.trim()]
    .filter(Boolean)
    .join(", ");

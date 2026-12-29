"use client";

import { useLocale, useTranslations } from "next-intl";
import {
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type PointerEvent,
} from "react";
import { DISTRICTS, FRAME, LAKES, RIVERS, toPoint } from "@/lib/naryn-map";
import { isWithin, placeLine, placeName } from "@/lib/places";
import { counts, type SchoolProgress } from "@/lib/progress";
import { percent } from "@/lib/results";
import { schoolName, type PublicSchool, type School, type SchoolChoice } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Select } from "./form";
import { LoadState } from "./load-state";
import { usePlaces } from "./place-select";

type Location = { school_id: string; latitude: number; longitude: number; exact: boolean };
type Point = { school: SchoolChoice; x: number; y: number; exact: boolean };
type View = { zoom: number; x: number; y: number };

const [LEFT, TOP, WIDTH, HEIGHT] = FRAME;
const WHOLE: View = { zoom: 1, x: LEFT + WIDTH / 2, y: TOP + HEIGHT / 2 };
const MOST = 40;
const PIN = (
  <>
    <path d="M12 31C5 21 2 17 2 11.5a10 10 0 0 1 20 0C22 17 19 21 12 31z" />
    <circle cx="12" cy="11.5" r="4" />
  </>
);
/** How near, in screen pixels, the pointer must come to a school. */
const REACH = 22;

/** The middle never leaves the oblast, so the map cannot be lost. */
function keep({ zoom, x, y }: View): View {
  const to = Math.min(MOST, Math.max(1, zoom));
  const [w, h] = [WIDTH / to / 2, HEIGHT / to / 2];
  return {
    zoom: to,
    x: Math.min(LEFT + WIDTH - w, Math.max(LEFT + w, x)),
    y: Math.min(TOP + HEIGHT - h, Math.max(TOP + h, y)),
  };
}

/** Schools known only by their village would hide each other, so they stand in a ring. */
function spread(locations: Location[], schools: SchoolChoice[]): Point[] {
  const byId = new Map(schools.map((school) => [school.id, school]));
  const groups = new Map<string, Location[]>();
  for (const item of locations) {
    const key = `${item.latitude} ${item.longitude}`;
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups.values()].flatMap((group) =>
    group.flatMap((item, index) => {
      const school = byId.get(item.school_id);
      if (!school) return [];
      const { x, y } = toPoint(item.latitude, item.longitude);
      const radius = group.length > 1 ? 0.4 + 0.1 * group.length : 0;
      const angle = (2 * Math.PI * index) / group.length;
      return {
        school,
        exact: item.exact,
        x: x + radius * Math.cos(angle),
        y: y + radius * Math.sin(angle),
      };
    }),
  );
}

function level(row?: SchoolProgress) {
  if (!row?.recipients) return "none";
  const share = percent(row.submitted, row.recipients);
  return share < 50 ? "low" : share < 80 ? "middle" : "high";
}

export type SchoolMapProps = {
  /** Where the person works: it gets a pin. */
  own?: PublicSchool | null;
  /** Only administrators have the rest: the answers colour the schools. */
  progress?: SchoolProgress[];
  schoolsWithStaff?: School[];
};

export default function SchoolMap({ own, progress, schoolsWithStaff }: SchoolMapProps) {
  const t = useTranslations("Map");
  const tAssign = useTranslations("Assign");
  const locale = useLocale();
  const places = usePlaces();
  const schools = useApi<SchoolChoice[]>("/schools");
  const locations = useApi<Location[]>("/schools/locations");
  const points = useMemo(
    () => spread(locations.data ?? [], schools.data ?? []),
    [locations.data, schools.data],
  );
  const rows = useMemo(
    () => new Map(progress?.map((row) => [row.school?.id, row] as const)),
    [progress],
  );
  const [view, setView] = useState(WHOLE);
  const [district, setDistrict] = useState("");
  const [chosen, setChosen] = useState("");
  const [hovered, setHovered] = useState("");
  const [dragging, setDragging] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; view: View; moved: boolean } | null>(null);

  if (!schools.data || !locations.data) {
    return (
      <LoadState
        error={schools.error ?? locations.error}
        reload={() => {
          schools.reload();
          locations.reload();
        }}
      />
    );
  }

  /** From 0 to 1 across and down the map as it is shown now. */
  const onScreen = ({ x, y }: { x: number; y: number }) => ({
    left: 0.5 + ((x - view.x) * view.zoom) / WIDTH,
    top: 0.5 + ((y - view.y) * view.zoom) / HEIGHT,
  });
  const percents = (point: { x: number; y: number }): CSSProperties => {
    const { left, top } = onScreen(point);
    return { left: `${100 * left}%`, top: `${100 * top}%` };
  };

  const ownPoint = own ? points.find((point) => point.school.id === own.id) : undefined;

  function nearest(event: PointerEvent | MouseEvent): Point | undefined {
    if ((event.target as Element).closest(".map-pin")) return ownPoint;
    const box = frame.current?.getBoundingClientRect();
    if (!box) return undefined;
    let best: Point | undefined;
    let least = REACH;
    for (const point of points) {
      const { left, top } = onScreen(point);
      const away = Math.hypot(
        box.left + left * box.width - event.clientX,
        box.top + top * box.height - event.clientY,
      );
      if (away < least) [best, least] = [point, away];
    }
    return best;
  }

  function showDistrict(id: string) {
    setDistrict(id);
    setChosen("");
    setHovered("");
    const found = DISTRICTS.find((item) => item.id === id);
    if (!found) return setView(WHOLE);
    const [x, y, w, h] = found.box;
    const zoom = 0.92 * Math.min(WIDTH / w, HEIGHT / h);
    setView(keep({ zoom, x: x + w / 2, y: y + h / 2 }));
  }

  function showSchool(id: string) {
    setChosen(id);
    const point = points.find((item) => item.school.id === id);
    if (point) setView(keep({ zoom: Math.max(view.zoom, 14), x: point.x, y: point.y }));
  }

  function onPointerMove(event: PointerEvent) {
    const start = drag.current;
    const box = frame.current?.getBoundingClientRect();
    if (start && box) {
      const [dx, dy] = [event.clientX - start.x, event.clientY - start.y];
      if (!start.moved && Math.hypot(dx, dy) < 5) return;
      if (!start.moved) {
        start.moved = true;
        setDragging(true);
        setHovered("");
        frame.current?.setPointerCapture?.(event.pointerId);
      }
      const { zoom, x, y } = start.view;
      setView(
        keep({
          zoom,
          x: x - (dx / box.width) * (WIDTH / zoom),
          y: y - (dy / box.height) * (HEIGHT / zoom),
        }),
      );
    } else if (event.pointerType === "mouse") {
      setHovered(nearest(event)?.school.id ?? "");
    }
  }

  function zoomBy(factor: number) {
    setHovered("");
    setView((now) => keep({ ...now, zoom: now.zoom * factor }));
  }

  const active = points.find((point) => point.school.id === (hovered || chosen));
  const staff = schoolsWithStaff?.find((school) => school.id === active?.school.id)?.staff_count;
  const activeRow = active && rows.get(active.school.id);
  const at = active && onScreen(active);
  const listed = points
    .filter((point) => isWithin(places, point.school, district))
    .sort((a, b) =>
      schoolName(a.school, locale).localeCompare(schoolName(b.school, locale), locale, {
        numeric: true,
      }),
    );
  const kind = (point: Point) => (progress ? level(rows.get(point.school.id)) : "plain");
  const dot = (point: Point) => `M${point.x.toFixed(2)} ${point.y.toFixed(2)}h0`;
  const missing = schools.data.length - points.length;

  return (
    <div className="map">
      <div className="map-tools">
        <Select
          label={t("district")}
          value={district}
          onChange={(event) => showDistrict(event.currentTarget.value)}
        >
          <option value="">{t("all")}</option>
          {[...DISTRICTS]
            .flatMap(({ id }) => places.find((place) => place.id === id) ?? [])
            .sort((a, b) => placeName(a, locale).localeCompare(placeName(b, locale), locale))
            .map((place) => (
              <option key={place.id} value={place.id}>
                {placeName(place, locale)}
              </option>
            ))}
        </Select>
        <Select
          label={t("school")}
          value={chosen}
          onChange={(event) => showSchool(event.currentTarget.value)}
        >
          <option value="">{t("choose")}</option>
          {listed.map(({ school }) => {
            const place = placeLine(places, school, locale).split(", ").at(-1);
            return (
              <option key={school.id} value={school.id}>
                {schoolName(school, locale)}
                {place && ` (${place})`}
              </option>
            );
          })}
        </Select>
      </div>
      <div className="map-body">
        <div
          ref={frame}
          className="map-frame"
          data-zoomed={view.zoom > 1}
          data-dragging={dragging}
          data-near={!!hovered}
          onPointerDown={(event) => {
            if ((event.target as Element).closest("button")) return;
            drag.current = { x: event.clientX, y: event.clientY, view, moved: false };
          }}
          onPointerMove={onPointerMove}
          onPointerUp={() => {
            if (drag.current?.moved) setDragging(false);
            // The click that ends a drag still has to see that it was one.
            else drag.current = null;
          }}
          onPointerCancel={() => {
            drag.current = null;
            setDragging(false);
          }}
          onPointerLeave={() => {
            if (!drag.current?.moved) drag.current = null;
            setHovered("");
          }}
          onClick={(event) => {
            const moved = drag.current?.moved;
            drag.current = null;
            const target = event.target as Element;
            if (moved || target.closest("button")) return;
            const point = nearest(event);
            if (point) return setChosen(point.school.id);
            const id = target.getAttribute("data-district");
            if (id && id !== district) showDistrict(id);
            else setChosen("");
          }}
        >
          <svg
            viewBox={FRAME.join(" ")}
            role="img"
            aria-label={t("label", { count: points.length })}
          >
            <g
              className="map-drawing"
              style={{
                transform: `translate(${WHOLE.x - view.x * view.zoom}px, ${WHOLE.y - view.y * view.zoom}px) scale(${view.zoom})`,
              }}
            >
              {DISTRICTS.map(({ id, path }) => (
                <path
                  key={id}
                  className="land"
                  data-district={id}
                  data-chosen={id === district}
                  d={path}
                />
              ))}
              <path className="river" d={RIVERS} />
              <path className="lake" d={LAKES} />
              {/* A line of no length with round ends: a dot that keeps its size at any zoom. */}
              {points.map((point) => (
                <g key={point.school.id} className={`dot ${kind(point)}`}>
                  <path className="rim" d={dot(point)} />
                  <path d={dot(point)} />
                </g>
              ))}
              {active && (
                <g className={`dot active ${kind(active)}`}>
                  <path className="rim" d={dot(active)} />
                  <path d={dot(active)} />
                </g>
              )}
            </g>
          </svg>
          {!district &&
            view.zoom < 2 &&
            DISTRICTS.map(({ id, x, y }) => {
              const place = places.find((item) => item.id === id);
              return (
                place && (
                  <span key={id} className="map-name" style={percents({ x, y })} aria-hidden="true">
                    {placeName(place, locale)}
                  </span>
                )
              );
            })}
          {ownPoint && (
            <svg
              className="map-pin"
              style={percents(ownPoint)}
              viewBox="0 0 24 32"
              aria-hidden="true"
            >
              {PIN}
            </svg>
          )}
          <div className="map-zoom">
            <button
              type="button"
              aria-label={t("zoomIn")}
              title={t("zoomIn")}
              disabled={view.zoom >= MOST}
              onClick={() => zoomBy(2)}
            >
              +
            </button>
            <button
              type="button"
              aria-label={t("zoomOut")}
              title={t("zoomOut")}
              disabled={view.zoom <= 1}
              onClick={() => zoomBy(0.5)}
            >
              −
            </button>
          </div>
        </div>
        <div role="status">
          {active && at && (
            <div
              className="map-card"
              style={
                {
                  "--left": `${100 * at.left}%`,
                  "--top": `${100 * at.top}%`,
                  "--shift-x":
                    at.left < 0.3 ? "-1rem" : at.left > 0.7 ? "calc(1rem - 100%)" : "-50%",
                  "--shift-y": at.top < 0.5 ? "1rem" : "calc(-100% - 1rem)",
                } as CSSProperties
              }
            >
              {active === ownPoint && <small>{t("yours")}</small>}
              <strong>{schoolName(active.school, locale)}</strong>
              <span>{placeLine(places, active.school, locale)}</span>
              {active.school.address && <span>{active.school.address}</span>}
              {staff !== undefined && <span>{t("staff", { count: staff })}</span>}
              {progress && (
                <span>
                  {activeRow?.recipients
                    ? `${t("answered")}: ${tAssign("doneOf", counts(activeRow))} · ${percent(activeRow.submitted, activeRow.recipients)}%`
                    : t("noSurveys")}
                </span>
              )}
              {!active.exact && <small>{t("approximate")}</small>}
            </div>
          )}
        </div>
      </div>
      {own && (
        <p className="map-own">
          <svg viewBox="0 0 24 32" aria-hidden="true">
            {PIN}
          </svg>
          <span>
            {t("yours")}: <strong>{schoolName(own, locale)}</strong>
            {!ownPoint && ` ${t("yoursMissing")}`}
          </span>
        </p>
      )}
      {progress && (
        <ul className="map-key">
          {(["high", "middle", "low", "none"] as const).map((name) => (
            <li key={name}>
              <span className={`key ${name}`} aria-hidden="true" />
              {t(name)}
            </li>
          ))}
        </ul>
      )}
      <p>
        <small>
          {t("shown", { count: points.length })}.{" "}
          {missing > 0 && `${t("missing", { count: missing })} `}
          <a href="https://www.openstreetmap.org/copyright" rel="noreferrer" target="_blank">
            {t("source")}
          </a>
        </small>
      </p>
    </div>
  );
}

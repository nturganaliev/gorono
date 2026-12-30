// Browsers without Kyrgyz data fall back to US dates, so both languages use the
// Russian form, which Kyrgyz shares: 23.12.2026, 22:59.
const dateTime = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Asia/Bishkek",
});

const date = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  timeZone: "Asia/Bishkek",
});

const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });

/** 66,7: the same in both languages. */
export const formatNumber = (value: number) => number.format(value);

export const formatDate = (iso: string) => date.format(new Date(iso));

// Bishkek has no daylight saving time. A due date includes the whole day.
export const startOfDay = (date: string) => (date ? `${date}T00:00:00+06:00` : null);
export const endOfDay = (date: string) => (date ? `${date}T23:59:59+06:00` : null);
/** The date in Bishkek as <input type="date"> wants it. */
export const dateValue = (iso: string | null) =>
  iso ? new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Bishkek" }).format(new Date(iso)) : "";

/** The time in Bishkek as <input type="time"> wants it. */
export const timeValue = (iso: string) =>
  new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Bishkek",
  }).format(new Date(iso));
/** What was entered in Bishkek, whatever the clock of this computer says. */
export const moment = (date: string, time: string) => `${date}T${time}:00+06:00`;

/** "2026-12-23" as 23.12: the year is clear from the page. */
export const formatDay = (day: string) => day.split("-").slice(1).reverse().join(".");

export const formatDateTime = (iso: string) => dateTime.format(new Date(iso));

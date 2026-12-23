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

export const formatDateTime = (iso: string) => dateTime.format(new Date(iso));

import { useTranslations } from "next-intl";
import { dateValue, moment, timeValue } from "@/lib/format";
import { Field } from "../form";

type Props = {
  /** The fields are called `${name}_date` and `${name}_time`. */
  name: "opens" | "due";
  hint: string;
  /** What is chosen at first. Without it, only the time: the end of a day. */
  value?: string | null;
  min?: string;
  disabled?: boolean;
  onDate?: (date: string) => void;
};

/** A date and a time in Bishkek, side by side. */
export function MomentFields({ name, hint, value, min, disabled, onDate }: Props) {
  const t = useTranslations("Assign");
  return (
    <fieldset className="moment" disabled={disabled}>
      <legend>{t(name)}</legend>
      <div>
        <Field
          name={`${name}_date`}
          type="date"
          label={t("date")}
          aria-label={`${t(name)}: ${t("date")}`}
          defaultValue={dateValue(value ?? null)}
          min={min}
          onChange={(event) => onDate?.(event.currentTarget.value)}
          required
        />
        <Field
          name={`${name}_time`}
          type="time"
          label={t("time")}
          aria-label={`${t(name)}: ${t("time")}`}
          defaultValue={value ? timeValue(value) : "23:59"}
          required
        />
      </div>
      <small>{hint}</small>
    </fieldset>
  );
}

/** The moment from the values of a form; null if the fields were off or have not been touched. */
export function momentFrom(
  values: Record<string, string>,
  name: Props["name"],
  before?: string | null,
) {
  const [date, time] = [values[`${name}_date`], values[`${name}_time`]];
  if (!date || !time) return null;
  // Seconds are not shown, so an old end at 23:59:59 must not count as changed.
  if (before && date === dateValue(before) && time === timeValue(before)) return null;
  return moment(date, time);
}

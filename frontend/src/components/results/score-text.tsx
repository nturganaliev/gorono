import { useTranslations } from "next-intl";
import { formatNumber } from "@/lib/format";
import type { Score } from "@/lib/assignment";

/** "8 из 12 · 66,7%" */
export function ScoreText({ score }: { score: Score | null }) {
  const t = useTranslations("Results");
  if (score?.percent == null) return "—";
  const { points, maximum, percent } = score;
  return `${t("pointsOf", { points: formatNumber(points), maximum: formatNumber(maximum) })} · ${formatNumber(percent)}%`;
}

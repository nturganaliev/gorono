import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";

export default function NotFoundPage() {
  const t = useTranslations("NotFound");
  return (
    <>
      <h1>{t("title")}</h1>
      <Link href="/">{t("home")}</Link>
    </>
  );
}

"use client";

import { useTranslations } from "next-intl";
import { MyAssignments } from "@/components/assignment/my-assignments";
import { useAuth } from "@/components/auth-provider";
import { Hero } from "@/components/hero";
import { Overview } from "@/components/progress/overview";
import { SecondStep } from "@/components/second-step";
import { Link } from "@/i18n/navigation";
import type { User } from "@/lib/types";

export default function HomePage() {
  const t = useTranslations();
  const { user } = useAuth();
  if (user === undefined) return <p role="status">{t("App.loading")}</p>;
  if (user?.status === "ACTIVE" && user.membership?.role === "GORONO_ADMIN" && !user.mfa_enabled) {
    return <SecondStep user={user} />;
  }
  if (user) return <Profile user={user} />;
  return (
    <>
      <Hero>
        <h1>{t("App.name")}</h1>
        <p className="lead">{t("App.description")}</p>
        <div className="actions">
          <Link href="/login" className="button">
            {t("Nav.login")}
          </Link>
          <Link href="/register" className="button secondary">
            {t("Nav.register")}
          </Link>
        </div>
      </Hero>
    </>
  );
}

function Profile({ user }: { user: User }) {
  const t = useTranslations();
  if (user.status === "ACTIVE" && user.membership?.role === "GORONO_ADMIN") return <Overview />;
  const pending = user.status === "PENDING_APPROVAL";
  return (
    <>
      <Hero>
        <h1>{pending ? t("Home.pendingTitle") : t("Home.greeting", { name: user.first_name })}</h1>
        {pending && <p className="lead">{t("Home.pendingText")}</p>}
      </Hero>
      {user.status === "ACTIVE" && <MyAssignments />}
    </>
  );
}

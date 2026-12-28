"use client";

import { useLocale, useTranslations } from "next-intl";
import { ApiStatus } from "@/components/api-status";
import { MyAssignments } from "@/components/assignment/my-assignments";
import { useAuth } from "@/components/auth-provider";
import { SecondStep } from "@/components/second-step";
import { Link } from "@/i18n/navigation";
import { fullName, schoolName, type User } from "@/lib/types";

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
      <ApiStatus />
    </>
  );
}

function Profile({ user }: { user: User }) {
  const t = useTranslations();
  const locale = useLocale();
  const pending = user.status === "PENDING_APPROVAL";
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  return (
    <>
      <h1>{pending ? t("Home.pendingTitle") : t("Home.greeting", { name: user.first_name })}</h1>
      {pending && <p className="lead">{t("Home.pendingText")}</p>}
      {user.status === "ACTIVE" && !isAdmin && <MyAssignments />}
      <section className="status">
        <h2>{t("Home.profile")}</h2>
        <dl>
          <dt>{t("Users.name")}</dt>
          <dd>{fullName(user)}</dd>
          <dt>{t("Fields.email")}</dt>
          <dd>{user.email}</dd>
          {user.membership && (
            <>
              <dt>{t("Fields.role")}</dt>
              <dd>{t(`Roles.${user.membership.role}`)}</dd>
            </>
          )}
          {user.membership?.school && (
            <>
              <dt>{t("Fields.school")}</dt>
              <dd>{schoolName(user.membership.school, locale)}</dd>
            </>
          )}
        </dl>
        {isAdmin ? (
          <Link href="/second-step">{t("SecondStep.replace")}</Link>
        ) : (
          <p>{t("Home.changeNote")}</p>
        )}
      </section>
    </>
  );
}

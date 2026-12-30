import type { Metadata, Viewport } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import { AuthProvider } from "@/components/auth-provider";
import { EntryGate } from "@/components/change-password";
import { SiteHeader } from "@/components/site-header";
import { Toasts } from "@/components/toasts";
import { routing } from "@/i18n/routing";
import "../globals.css";

export const viewport: Viewport = { themeColor: "#14305c" };

// Administrators change the texts while the site runs, so no page is made in advance.
export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: LayoutProps<"/[locale]">): Promise<Metadata> {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  const t = await getTranslations({ locale, namespace: "App" });
  return { title: t("name"), description: t("description") };
}

export default async function LocaleLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);

  return (
    <html lang={locale}>
      <body>
        <NextIntlClientProvider>
          <AuthProvider>
            <SiteHeader />
            <main>
              <EntryGate>{children}</EntryGate>
            </main>
            <Toasts />
          </AuthProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}

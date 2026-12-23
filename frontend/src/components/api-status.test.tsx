import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, test, vi } from "vitest";
import ky from "../../messages/ky.json";
import ru from "../../messages/ru.json";
import { ApiStatus } from "./api-status";

const messages = { ru, ky };

function renderStatus(locale: "ru" | "ky") {
  render(
    <NextIntlClientProvider locale={locale} messages={messages[locale]}>
      <ApiStatus />
    </NextIntlClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test.each(["ru", "ky"] as const)("shows loading, then success (%s)", async (locale) => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ status: "ok" })));
  renderStatus(locale);
  expect(screen.getByRole("status").textContent).toBe(messages[locale].Status.loading);
  await screen.findByText(messages[locale].Status.ok);
  expect(screen.queryByRole("button")).toBeNull();
});

test("shows an error on 503 and recovers on retry", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ status: "unavailable" }, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetchMock);
  renderStatus("ru");
  await screen.findByText(ru.Status.error);
  fireEvent.click(screen.getByRole("button", { name: ru.Status.retry }));
  await screen.findByText(ru.Status.ok);
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

test("shows an error when the network fails", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network")));
  renderStatus("ru");
  await screen.findByText(ru.Status.error);
});

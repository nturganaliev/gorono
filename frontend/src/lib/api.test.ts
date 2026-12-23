import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { apiFetch, onSignedOut, setAccessToken } from "./api";

const json = (body: unknown, status = 200) => Response.json(body, { status });

let calls: { url: string; authorization?: string }[];

function stubFetch(answer: (url: string, authorization?: string) => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { headers: Record<string, string> }) => {
      const authorization = init.headers.Authorization;
      calls.push({ url, authorization });
      return answer(url, authorization);
    }),
  );
}

beforeEach(() => {
  calls = [];
  setAccessToken(null);
  onSignedOut(() => {});
});
afterEach(() => vi.unstubAllGlobals());

test("exposes the backend error code and request id", async () => {
  stubFetch(() =>
    Response.json({ code: "forbidden" }, { status: 403, headers: { "X-Request-ID": "abc" } }),
  );
  await expect(apiFetch("/x")).rejects.toMatchObject({
    status: 403,
    code: "forbidden",
    requestId: "abc",
  });
});

test("handles a non-JSON error body", async () => {
  stubFetch(() => new Response("<html>", { status: 502 }));
  await expect(apiFetch("/x")).rejects.toMatchObject({ status: 502, code: "http_error" });
});

test("refreshes an expired token once for parallel requests", async () => {
  setAccessToken("old");
  stubFetch((url, authorization) => {
    if (url.endsWith("/auth/refresh")) return json({ access_token: "new", user: {} });
    return authorization === "Bearer new" ? json("data") : json({ code: "unauthorized" }, 401);
  });
  expect(await Promise.all([apiFetch("/a"), apiFetch("/b")])).toEqual(["data", "data"]);
  expect(calls.filter((call) => call.url.endsWith("/auth/refresh"))).toHaveLength(1);
});

test("reports sign-out when the login cannot be refreshed", async () => {
  const listener = vi.fn();
  onSignedOut(listener);
  setAccessToken("old");
  stubFetch(() => json({ code: "unauthorized" }, 401));
  await expect(apiFetch("/a")).rejects.toMatchObject({ code: "unauthorized" });
  expect(listener).toHaveBeenCalledOnce();
  expect(calls).toHaveLength(2);
});

test("a wrong password does not trigger a refresh", async () => {
  stubFetch(() => json({ code: "invalid_credentials" }, 401));
  await expect(apiFetch("/auth/login", { method: "POST", body: {} })).rejects.toMatchObject({
    code: "invalid_credentials",
  });
  expect(calls).toHaveLength(1);
});

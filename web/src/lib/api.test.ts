import { describe, expect, it } from "vitest";

import { fetchVisible, LIVE_WINDOW_S, liveUntil, liveWindowOver, nextRefreshDelay, REFRESH_S } from "./api";
import { OFFLINE_MESSAGE } from "./messages";

const view = { lat: 42.37, lon: -71.06, bearing: 20, fov: 90, radiusKm: 35 };

function respond(status: number, body: unknown, headers: Record<string, string> = {}) {
  const calls: string[] = [];
  const fake = (url: string) => {
    calls.push(url);
    const text = typeof body === "string" ? body : JSON.stringify(body);
    return Promise.resolve(new Response(text, { status, headers }));
  };
  return { fake, calls };
}

describe("fetchVisible", () => {
  it("requests the rounded URL and returns data", async () => {
    const payload = { flights: [], message: "No planes nearby right now." };
    const { fake, calls } = respond(200, payload);
    const result = await fetchVisible({ ...view, lat: 42.3712 }, { fetch: fake });
    expect(calls).toEqual(["/api/visible?lat=42.37&lon=-71.06&bearing=20&fov=90&radius_km=35"]);
    expect(result).toEqual({ ok: true, data: payload });
  });

  it("maps API errors and keeps the retry time", async () => {
    const body = {
      error: { code: "rate_limited", message: "Limit reached. Try again in about 4 minutes.", retry_after_s: 240 },
    };
    const result = await fetchVisible(view, { fetch: respond(503, body, { "Retry-After": "240" }).fake });
    expect(result).toEqual({
      ok: false,
      error: { kind: "rate_limited", message: body.error.message, retryAfterS: 240 },
    });
    expect(nextRefreshDelay(result)).toBe(240);
  });

  it("falls back to the Retry-After header", async () => {
    const body = { error: { code: "upstream_unavailable", message: "Down.", retry_after_s: null } };
    const result = await fetchVisible(view, { fetch: respond(503, body, { "Retry-After": "45" }).fake });
    expect(!result.ok && result.error.retryAfterS).toBe(45);
    expect(nextRefreshDelay(result)).toBe(REFRESH_S + 15);
  });

  it("handles non-JSON platform errors", async () => {
    const result = await fetchVisible(view, { fetch: respond(429, "<html>Too many</html>").fake });
    expect(!result.ok && result.error.kind).toBe("rate_limited");
    const down = await fetchVisible(view, { fetch: respond(502, "Bad gateway").fake });
    expect(!down.ok && down.error.kind).toBe("unavailable");
  });

  it("reports network failures as offline", async () => {
    const result = await fetchVisible(view, { fetch: () => Promise.reject(new TypeError("Failed to fetch")) });
    expect(result).toEqual({ ok: false, error: { kind: "offline", message: OFFLINE_MESSAGE, retryAfterS: null } });
    expect(nextRefreshDelay(result)).toBe(REFRESH_S);
  });

  it("lets aborts through so stale requests are dropped", async () => {
    const abort = () => Promise.reject(new DOMException("aborted", "AbortError"));
    await expect(fetchVisible(view, { fetch: abort })).rejects.toThrow("aborted");
  });
});

describe("live window", () => {
  it("lasts two minutes from the person's last action", () => {
    expect(LIVE_WINDOW_S).toBe(120);
    const until = liveUntil(1_000_000);
    expect(until).toBe(1_120_000);
    expect(liveWindowOver(until, 1_119_999)).toBe(false);
    expect(liveWindowOver(until, 1_120_000)).toBe(true);
  });

  it("allows three automatic refreshes after the opening load, then pauses", () => {
    const until = liveUntil(0);
    const allowed = [30, 60, 90, 120].map((s) => !liveWindowOver(until, s * 1000));
    expect(allowed).toEqual([true, true, true, false]);
  });
});

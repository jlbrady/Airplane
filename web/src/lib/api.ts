/** Typed client for /api/visible. Never throws: every outcome is a value. */

import { OFFLINE_MESSAGE } from "./messages";
import { visibleUrl, type ViewRequest } from "./query";
import type { ApiError, VisibleResponse } from "./types";

export const REFRESH_S = 30;
/** Automatic refreshes run this long after the person last did something, then pause. */
export const LIVE_WINDOW_S = 120;

/** Until when automatic refreshes may run, after a person's action at `now`. */
export function liveUntil(now: number): number {
  return now + LIVE_WINDOW_S * 1000;
}

export function liveWindowOver(until: number, now: number): boolean {
  return now >= until;
}

export type LoadErrorKind = "rate_limited" | "unavailable" | "offline" | "invalid" | "internal";

export interface LoadError {
  kind: LoadErrorKind;
  message: string;
  retryAfterS: number | null;
}

export type LoadResult = { ok: true; data: VisibleResponse } | { ok: false; error: LoadError };

type Fetch = (url: string, init: RequestInit) => Promise<Response>;

const KINDS: Record<ApiError["error"]["code"], LoadErrorKind> = {
  rate_limited: "rate_limited",
  upstream_unavailable: "unavailable",
  invalid_request: "invalid",
  internal_error: "internal",
};

function isApiError(value: unknown): value is ApiError {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = value.error;
  return typeof error === "object" && error !== null && "code" in error && "message" in error;
}

function headerSeconds(response: Response): number | null {
  const value = Number(response.headers.get("retry-after"));
  return Number.isFinite(value) && value > 0 ? value : null;
}

export async function fetchVisible(
  view: ViewRequest,
  options: { signal?: AbortSignal; fetch?: Fetch } = {},
): Promise<LoadResult> {
  const doFetch: Fetch = options.fetch ?? ((url, init) => fetch(url, init));
  let response: Response;
  try {
    response = await doFetch(visibleUrl(view), {
      headers: { Accept: "application/json" },
      ...(options.signal ? { signal: options.signal } : {}),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    return { ok: false, error: { kind: "offline", message: OFFLINE_MESSAGE, retryAfterS: null } };
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // A proxy or platform error page; handled below by status.
  }
  if (response.ok && body !== null && !isApiError(body)) {
    return { ok: true, data: body as VisibleResponse };
  }
  if (isApiError(body)) {
    return {
      ok: false,
      error: {
        kind: KINDS[body.error.code],
        message: body.error.message,
        retryAfterS: body.error.retry_after_s ?? headerSeconds(response),
      },
    };
  }
  const limited = response.status === 429;
  return {
    ok: false,
    error: {
      kind: limited ? "rate_limited" : "unavailable",
      message: limited
        ? "Too many requests. Try again in a minute."
        : "Overhead isn't responding right now. Try again in a minute.",
      retryAfterS: headerSeconds(response),
    },
  };
}

/** Seconds until the next automatic refresh: never sooner than the server asks. */
export function nextRefreshDelay(result: LoadResult): number {
  if (result.ok) return REFRESH_S;
  return Math.max(REFRESH_S, Math.ceil(result.error.retryAfterS ?? 0));
}

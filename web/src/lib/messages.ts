/** Short, calm copy for status lines and errors. */

const timeFormat = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", second: "2-digit" });
const dateFormat = new Intl.DateTimeFormat("en-US", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

export function clockTime(date: Date): string {
  return timeFormat.format(date);
}

export function recordedAt(date: Date): string {
  return dateFormat.format(date);
}

/** "in 45 s" / "in about 4 minutes": for retry hints. */
export function waitPhrase(seconds: number): string {
  if (seconds < 60) return `in ${Math.max(1, Math.round(seconds))} s`;
  if (seconds < 90) return "in about a minute";
  return `in about ${Math.round(seconds / 60)} minutes`;
}

export function countdownText(seconds: number): string {
  return seconds <= 0 ? "Refreshing…" : `Next refresh in ${seconds} s`;
}

export function flightCount(n: number): string {
  if (n === 0) return "No planes in view";
  return n === 1 ? "1 plane in view" : `${n} planes in view`;
}

export const PAUSED_MESSAGE =
  "That's it for live updates for now. To keep Overhead free for everyone, planes update for " +
  "two minutes at a time. Press Refresh to keep watching.";
export const PAUSED_STATUS = "Updates paused";

export const OFFLINE_MESSAGE = "Can't reach Overhead right now. Check your connection.";

export function geolocationMessage(code: number): string {
  switch (code) {
    case 1:
      return "Location permission was denied. Drag the pin or tap the map instead.";
    case 3:
      return "Finding your location took too long. Try again, or drag the pin.";
    default:
      return "Your location isn't available. Drag the pin or tap the map instead.";
  }
}

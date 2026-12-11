/** Bearing helpers for the dial and the device compass. Mirrors overhead/core/sky.py. */

const POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"] as const;
const POINT_NAMES: Record<(typeof POINTS)[number], string> = {
  N: "north",
  NE: "north-east",
  E: "east",
  SE: "south-east",
  S: "south",
  SW: "south-west",
  W: "west",
  NW: "north-west",
};

/** Any angle onto [0, 360). */
export function normalize(degrees: number): number {
  const result = ((degrees % 360) + 360) % 360;
  return result >= 360 ? 0 : result;
}

/** Eight-point compass name: N, NE, E, SE, S, SW, W or NW. */
export function compassPoint(bearing: number): (typeof POINTS)[number] {
  return POINTS[Math.round(normalize(bearing) / 45) % 8] ?? "N";
}

export function compassName(bearing: number): string {
  return POINT_NAMES[compassPoint(bearing)];
}

/** Snap to the nearest multiple of `step`, wrapped to [0, 360). */
export function snap(bearing: number, step: number): number {
  return normalize(Math.round(normalize(bearing) / step) * step);
}

/**
 * Bearing from a dial's centre to a pointer, in screen coordinates (y grows downward).
 * Straight up the screen is north (0), right is east (90).
 */
export function bearingFromPointer(cx: number, cy: number, x: number, y: number): number {
  return normalize((Math.atan2(x - cx, cy - y) * 180) / Math.PI);
}

/**
 * Compass heading from a DeviceOrientation event, or null if it carries none.
 * iOS gives `webkitCompassHeading` (clockwise from north). Elsewhere an absolute event's
 * `alpha` is counter-clockwise, so the heading is 360 - alpha. Both are measured with
 * the device upright in portrait; `screenAngle` corrects for a rotated screen.
 */
export function headingFromOrientation(
  event: { alpha: number | null; absolute: boolean; webkitCompassHeading?: number },
  screenAngle: number,
): number | null {
  if (typeof event.webkitCompassHeading === "number" && !Number.isNaN(event.webkitCompassHeading)) {
    return normalize(event.webkitCompassHeading + screenAngle);
  }
  if (event.absolute && event.alpha !== null) {
    return normalize(360 - event.alpha + screenAngle);
  }
  return null;
}

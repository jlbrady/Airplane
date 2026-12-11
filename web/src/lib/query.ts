/**
 * The API request for a view, rounded so nearby visitors ask for the same URL and the CDN
 * can answer them from cache. Rounding: position to 0.01° (about 1 km), bearing to 5°,
 * field of view and radius to fixed presets.
 */

import { snap } from "./compass";

export const FOV_PRESETS = [45, 90, 180, 360] as const;
export const RADIUS_PRESETS_KM = [10, 20, 35, 60] as const;
export const BEARING_STEP = 5;

export interface ViewRequest {
  lat: number;
  lon: number;
  bearing: number;
  fov: number;
  radiusKm: number;
}

export function nearestPreset(value: number, presets: readonly number[]): number {
  let best = presets[0] ?? value;
  for (const preset of presets) {
    if (Math.abs(preset - value) < Math.abs(best - value)) best = preset;
  }
  return best;
}

function coordinate(value: number, min: number, max: number): string {
  const clamped = Math.min(max, Math.max(min, value));
  // toFixed avoids float noise ("42.370000000000005"); "-0.00" becomes "0.00".
  const text = clamped.toFixed(2);
  return text === "-0.00" ? "0.00" : text;
}

/** The canonical query string. Parameter order and formatting are fixed on purpose. */
export function visibleQuery(view: ViewRequest): string {
  const params = [
    ["lat", coordinate(view.lat, -90, 90)],
    ["lon", coordinate(view.lon, -180, 180)],
    ["bearing", String(snap(view.bearing, BEARING_STEP))],
    ["fov", String(nearestPreset(view.fov, FOV_PRESETS))],
    ["radius_km", String(nearestPreset(view.radiusKm, RADIUS_PRESETS_KM))],
  ];
  return params.map(([key, value]) => `${key ?? ""}=${value ?? ""}`).join("&");
}

export function visibleUrl(view: ViewRequest): string {
  return `/api/visible?${visibleQuery(view)}`;
}

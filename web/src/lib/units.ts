/** Display formatting. Mirrors overhead/format.py so the CLI and web agree. */

import { compassPoint } from "./compass";
import type { Airport, Flight, Route, Units } from "./types";

const M_TO_FT = 3.280839895;
const KM_TO_MI = 0.621371192;
const grouped = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export function altitude(metres: number | null, units: Units): string {
  if (metres === null) return "Altitude unknown";
  if (units === "imperial") return `${grouped.format(Math.round((metres * M_TO_FT) / 100) * 100)} ft`;
  return `${grouped.format(Math.round(metres / 10) * 10)} m`;
}

export function distance(km: number, units: Units): string {
  const [value, unit] = units === "imperial" ? [km * KM_TO_MI, "mi"] : [km, "km"];
  return value < 10 ? `${value.toFixed(1)} ${unit}` : `${grouped.format(value)} ${unit}`;
}

/** A radius preset as a short label: "35 km" or "22 mi". */
export function radiusLabel(km: number, units: Units): string {
  return units === "imperial" ? `${Math.round(km * KM_TO_MI)} mi` : `${km} km`;
}

/** "NE, 12° above horizon": what someone outside needs to find the plane. */
export function whereInSky(bearing: number, elevation: number | null): string {
  const direction = compassPoint(bearing);
  if (elevation === null) return direction;
  if (elevation >= 85) return "Almost straight up";
  return `${direction}, ${Math.round(elevation)}° above horizon`;
}

export function place(airport: Airport): string {
  return airport.city ?? (airport.name || airport.code);
}

export function routeText(route: Route | null): string {
  return route ? `${place(route.origin)} → ${place(route.destination)}` : "Route unknown";
}

/** Callsign, else registration, else the aircraft address. */
export function flightId(flight: Flight): string {
  return flight.callsign ?? flight.registration ?? flight.hex.toUpperCase();
}

/** The airline, or for private flights the aircraft type, or nothing. */
export function operator(flight: Flight): string | null {
  return flight.airline?.name ?? flight.type_code;
}

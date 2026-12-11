/** Response shapes of the Overhead API (see src/overhead/api/schemas.py). */

export interface Airport {
  code: string;
  icao: string | null;
  iata: string | null;
  name: string;
  city: string | null;
  country: string | null;
}

export interface Airline {
  icao: string;
  iata: string | null;
  name: string;
}

export interface Route {
  origin: Airport;
  destination: Airport;
  source: string;
  /** False when the plane is nowhere near this route; null when unchecked. */
  plausible: boolean | null;
}

export interface Flight {
  hex: string;
  callsign: string | null;
  registration: string | null;
  type_code: string | null;
  lat: number;
  lon: number;
  altitude_m: number | null;
  on_ground: boolean;
  track_deg: number | null;
  ground_speed_mps: number | null;
  position_age_s: number;
  distance_km: number;
  bearing_deg: number;
  compass: string;
  elevation_deg: number | null;
  airline: Airline | null;
  route: Route | null;
}

export interface Diagnostics {
  total: number;
  on_ground: number;
  stale: number;
  too_far: number;
  outside_view: number;
  below_horizon: number;
  in_range: number;
  shown: number;
}

export interface DataInfo {
  source: string;
  kind: "live" | "demo";
  data_time: string;
  fetched_at: string;
  fallback_reason: string | null;
  retry_after_s: number | null;
}

export interface View {
  lat: number;
  lon: number;
  bearing_deg: number;
  fov_deg: number;
  radius_km: number;
}

export interface VisibleResponse {
  view: View;
  flights: Flight[];
  diagnostics: Diagnostics;
  message: string | null;
  data: DataInfo;
}

export interface ApiError {
  error: {
    code: "invalid_request" | "rate_limited" | "upstream_unavailable" | "internal_error";
    message: string;
    retry_after_s: number | null;
  };
}

export type Units = "imperial" | "metric";

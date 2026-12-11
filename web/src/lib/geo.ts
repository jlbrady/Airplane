/** Geometry for drawing the view cone. Mirrors destination_point in overhead/core/geo.py. */

const EARTH_RADIUS_KM = 6371.0088;
const RAD = Math.PI / 180;

export type LatLon = [number, number];

export function destinationPoint(
  lat: number,
  lon: number,
  bearing: number,
  distanceKm: number,
): LatLon {
  const delta = distanceKm / EARTH_RADIUS_KM;
  const theta = bearing * RAD;
  const lat1 = lat * RAD;
  const lon1 = lon * RAD;
  const lat2 = Math.asin(
    Math.sin(lat1) * Math.cos(delta) + Math.cos(lat1) * Math.sin(delta) * Math.cos(theta),
  );
  const lon2 =
    lon1 +
    Math.atan2(
      Math.sin(theta) * Math.sin(delta) * Math.cos(lat1),
      Math.cos(delta) - Math.sin(lat1) * Math.sin(lat2),
    );
  return [lat2 / RAD, (((lon2 / RAD + 540) % 360) - 180)];
}

/**
 * Outline of the view: a wedge from the observer out to the radius, or a full circle
 * for a 360° view. Points are spaced about every 3° of arc.
 */
export function conePolygon(
  lat: number,
  lon: number,
  bearing: number,
  fov: number,
  radiusKm: number,
): LatLon[] {
  const full = fov >= 360;
  const start = full ? 0 : bearing - fov / 2;
  const span = full ? 360 : fov;
  const steps = Math.max(2, Math.ceil(span / 3));
  const arc: LatLon[] = [];
  for (let i = 0; i <= steps; i++) {
    arc.push(destinationPoint(lat, lon, start + (span * i) / steps, radiusKm));
  }
  return full ? arc : [[lat, lon], ...arc];
}

/**
 * The Leaflet map: observer pin, view cone, radius ring and plane markers.
 * Colours come from the Ledger tokens; Leaflet's own chrome is restyled in app.css.
 */

import L from "leaflet";

import { conePolygon } from "../lib/geo";
import type { Flight } from "../lib/types";
import { flightId, operator } from "../lib/units";

const STADIA_URL = "https://tiles.stadiamaps.com/tiles/stamen_toner_lite/{z}/{x}/{y}{r}.png";
const STADIA_ATTRIBUTION = [
  '&copy; <a href="https://stadiamaps.com/">Stadia Maps</a>',
  '&copy; <a href="https://stamen.com/">Stamen Design</a>',
  '&copy; <a href="https://openmaptiles.org/">OpenMapTiles</a>',
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
].join(" ");
const OSM_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const STADIA_PROBE_URL = "https://tiles.stadiamaps.com/tiles/stamen_toner_lite/0/0/0.png";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// A plane pointing north; the marker rotates it to the aircraft's track.
const PLANE_SVG =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 1.5c.8 0 1.3.7 1.3 1.6V9l8.2 4.8v2.1l-8.2-2.5v5.2l2.4 1.9v1.7L12 21.1l-3.7 1.1v-1.7l2.4-1.9v-5.2l-8.2 2.5v-2.1L10.7 9V3.1c0-.9.5-1.6 1.3-1.6z"/></svg>';

function planeIcon(flight: Flight, selected: boolean): L.DivIcon {
  const size = selected ? 44 : 32;
  const body =
    flight.track_deg === null
      ? '<span class="no-heading"></span>'
      : PLANE_SVG.replace("<svg", `<svg style="--heading: ${Math.round(flight.track_deg)}deg"`);
  return L.divIcon({
    className: selected ? "plane is-selected" : "plane",
    html: body,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export interface ViewShape {
  lat: number;
  lon: number;
  bearing: number;
  fov: number;
  radiusKm: number;
}

export interface MapEvents {
  onMove: (lat: number, lon: number) => void;
  onSelect: (hex: string) => void;
}

export class SkyMap {
  private readonly map: L.Map;
  private readonly pin: L.Marker;
  private readonly cone: L.Polygon;
  private readonly ring: L.Circle;
  private readonly planes = new Map<string, { marker: L.Marker; key: string }>();
  private readonly planeLayer = L.layerGroup();

  constructor(element: HTMLElement, view: ViewShape, events: MapEvents) {
    const accent = token("--color-accent");
    const tint = token("--color-tint-soft");
    const mut = token("--color-mut");

    this.map = L.map(element, {
      center: [view.lat, view.lon],
      zoom: 10,
      scrollWheelZoom: false, // enabled once the map has focus, so the page still scrolls
      zoomSnap: 0.5,
      attributionControl: false,
    });
    L.control.attribution({ prefix: '<a href="https://leafletjs.com">Leaflet</a>' }).addTo(this.map);
    void this.addTiles(element);

    this.ring = L.circle([view.lat, view.lon], {
      radius: view.radiusKm * 1000,
      color: mut,
      weight: 1,
      dashArray: "4 4",
      fill: false,
      interactive: false,
    }).addTo(this.map);
    this.cone = L.polygon([], {
      color: accent,
      weight: 1.5,
      fillColor: tint,
      fillOpacity: 0.65,
      interactive: false,
    }).addTo(this.map);
    this.planeLayer.addTo(this.map);

    this.pin = L.marker([view.lat, view.lon], {
      draggable: true,
      autoPan: true,
      keyboard: false,
      title: "Your position. Drag to move.",
      zIndexOffset: 1000,
      icon: L.divIcon({ className: "observer-pin", iconSize: [44, 44], iconAnchor: [22, 22] }),
    }).addTo(this.map);
    this.pin.on("dragend", () => {
      const { lat, lng } = this.pin.getLatLng();
      events.onMove(lat, L.Util.wrapNum(lng, [-180, 180], true));
    });
    this.map.on("click", (event: L.LeafletMouseEvent) => {
      events.onMove(event.latlng.lat, L.Util.wrapNum(event.latlng.lng, [-180, 180], true));
    });
    this.map.on("focus", () => this.map.scrollWheelZoom.enable());
    this.map.on("blur", () => this.map.scrollWheelZoom.disable());

    this.onSelect = events.onSelect;
    this.setView(view, true);
  }

  private readonly onSelect: (hex: string) => void;

  /**
   * Stadia only serves domains registered with it; others get a "401" picture that still
   * loads as an image. So fetch one tile first, and use muted OpenStreetMap tiles if
   * Stadia refuses this domain (e.g. preview deploys) or can't be reached.
   */
  private async addTiles(element: HTMLElement): Promise<void> {
    let stadiaOk = false;
    try {
      stadiaOk = (await fetch(STADIA_PROBE_URL, { credentials: "omit" })).ok;
    } catch {
      // Unreachable or blocked: fall through to OpenStreetMap.
    }
    if (stadiaOk) {
      L.tileLayer(STADIA_URL, { attribution: STADIA_ATTRIBUTION, maxZoom: 18 }).addTo(this.map);
    } else {
      element.classList.add("tiles-muted");
      L.tileLayer(OSM_URL, { attribution: OSM_ATTRIBUTION, maxZoom: 19 }).addTo(this.map);
    }
  }


  /** Move the pin, cone and ring. `fit` zooms the map to the whole view. */
  setView(view: ViewShape, fit: boolean): void {
    const centre: L.LatLngTuple = [view.lat, view.lon];
    this.pin.setLatLng(centre);
    this.ring.setLatLng(centre).setRadius(view.radiusKm * 1000);
    this.cone.setLatLngs(conePolygon(view.lat, view.lon, view.bearing, view.fov, view.radiusKm));
    if (fit) this.map.fitBounds(this.ring.getBounds(), { padding: [12, 12], animate: false });
  }

  setFlights(flights: readonly Flight[], selected: string | null): void {
    const seen = new Set<string>();
    for (const flight of flights) {
      seen.add(flight.hex);
      const isSelected = flight.hex === selected;
      const key = `${String(flight.track_deg)}|${String(isSelected)}`;
      const existing = this.planes.get(flight.hex);
      const label = [flightId(flight), operator(flight)].filter(Boolean).join(", ");
      if (existing) {
        existing.marker.setLatLng([flight.lat, flight.lon]);
        if (existing.key !== key) {
          existing.marker.setIcon(planeIcon(flight, isSelected));
          existing.key = key;
        }
        existing.marker.setZIndexOffset(isSelected ? 500 : 0);
        continue;
      }
      const marker = L.marker([flight.lat, flight.lon], {
        icon: planeIcon(flight, isSelected),
        keyboard: false, // the flight list is the keyboard path; this avoids duplicate tab stops
        title: label,
        zIndexOffset: isSelected ? 500 : 0,
      });
      marker.on("click", () => {
        this.onSelect(flight.hex);
      });
      marker.addTo(this.planeLayer);
      this.planes.set(flight.hex, { marker, key });
    }
    for (const [hex, { marker }] of this.planes) {
      if (!seen.has(hex)) {
        marker.remove();
        this.planes.delete(hex);
      }
    }
  }

  /** Pan so a plane is visible, without changing the zoom. */
  reveal(hex: string): void {
    const plane = this.planes.get(hex);
    if (!plane) return;
    const position = plane.marker.getLatLng();
    if (!this.map.getBounds().pad(-0.1).contains(position)) {
      this.map.panTo(position, { animate: !matchMedia("(prefers-reduced-motion: reduce)").matches });
    }
  }
}

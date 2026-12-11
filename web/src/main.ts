import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/inter/latin-700.css";
import "@fontsource/space-grotesk/latin-500.css";
import "@fontsource/space-grotesk/latin-600.css";
import "@fontsource/space-grotesk/latin-700.css";
import "leaflet/dist/leaflet.css";
import "./styles/app.css";

import { fetchVisible, nextRefreshDelay, type LoadResult } from "./lib/api";
import {
  clockTime,
  countdownText,
  flightCount,
  geolocationMessage,
  recordedAt,
  waitPhrase,
} from "./lib/messages";
import { snap } from "./lib/compass";
import { BEARING_STEP, FOV_PRESETS, RADIUS_PRESETS_KM, type ViewRequest } from "./lib/query";
import type { Units, VisibleResponse } from "./lib/types";
import { radiusLabel } from "./lib/units";
import { DeviceCompass, hasOrientationApi } from "./ui/device-compass";
import { Dial } from "./ui/dial";
import { renderFlights, revealRow } from "./ui/list";
import { SkyMap } from "./ui/map";
import { OptionGroup } from "./ui/options";

const BOSTON = { lat: 42.365833, lon: -71.061944 };
const VIEW_CHANGE_DELAY_MS = 400;
const UNITS_KEY = "overhead.units";

function $<T extends HTMLElement>(id: string, kind: new () => T): T {
  const node = document.getElementById(id);
  if (!(node instanceof kind)) throw new Error(`#${id} is missing from index.html`);
  return node;
}

function savedUnits(): Units {
  try {
    return localStorage.getItem(UNITS_KEY) === "metric" ? "metric" : "imperial";
  } catch {
    return "imperial";
  }
}

const state = {
  view: { ...BOSTON, bearing: 20, fov: 90, radiusKm: 35 } satisfies ViewRequest,
  units: savedUnits(),
  located: "default" as "default" | "device" | "pin",
  result: null as LoadResult | null,
  lastGood: null as VisibleResponse | null,
  selected: null as string | null,
  loading: false,
  nextAt: 0,
  manual: false,
  lastAnnounced: "",
};

const ui = {
  section: $("flights-section", HTMLElement),
  list: $("flights", HTMLOListElement),
  empty: $("empty", HTMLParagraphElement),
  notice: $("notice", HTMLParagraphElement),
  announcer: $("announcer", HTMLParagraphElement),
  updated: $("updated", HTMLParagraphElement),
  countdown: $("countdown", HTMLSpanElement),
  refresh: $("refresh", HTMLButtonElement),
  dot: $("data-dot", HTMLSpanElement),
  dataLabel: $("data-label", HTMLSpanElement),
  locate: $("locate", HTMLButtonElement),
  locationText: $("location-text", HTMLParagraphElement),
  compassButton: $("device-compass", HTMLButtonElement),
  compassNote: $("compass-note", HTMLParagraphElement),
};

// ---------- Loading ----------

let inflight: AbortController | null = null;
let viewTimer: number | undefined;

async function load(): Promise<void> {
  inflight?.abort();
  const controller = new AbortController();
  inflight = controller;
  state.loading = true;
  renderStatus();
  let result: LoadResult;
  try {
    result = await fetchVisible(state.view, { signal: controller.signal });
  } catch {
    return; // aborted by a newer request
  }
  if (inflight !== controller) return;
  inflight = null;
  state.loading = false;
  state.result = result;
  if (result.ok) state.lastGood = result.data;
  state.nextAt = Date.now() + nextRefreshDelay(result) * 1000;
  const flights = state.lastGood?.flights ?? [];
  if (state.selected && !flights.some((f) => f.hex === state.selected)) state.selected = null;
  render();
  announce();
  state.manual = false;
}

/** Reload soon after the view changes, once the dial or pin has settled. */
function viewChanged(): void {
  window.clearTimeout(viewTimer);
  viewTimer = window.setTimeout(() => void load(), VIEW_CHANGE_DELAY_MS);
}

function tick(): void {
  if (document.hidden || state.loading || state.nextAt === 0) return;
  const remaining = Math.ceil((state.nextAt - Date.now()) / 1000);
  if (remaining <= 0) void load();
  else ui.countdown.textContent = countdownText(remaining);
}

// ---------- Rendering ----------

function render(): void {
  renderStatus();
  const data = state.lastGood;
  const flights = data?.flights ?? [];
  renderFlights(ui.list, flights, state.units, state.selected, select);
  map.setFlights(flights, state.selected);
  ui.list.hidden = flights.length === 0;
  const emptyText = data && flights.length === 0 ? (data.message ?? "No planes in view right now.") : "";
  ui.empty.textContent = emptyText;
  ui.empty.hidden = emptyText === "";
}

function renderStatus(): void {
  const { result, lastGood: data, loading } = state;
  ui.section.setAttribute("aria-busy", String(loading));
  ui.refresh.disabled = loading;

  const live = data?.data.kind === "live";
  ui.dot.className = live ? "size-2 rounded-full bg-accent" : "size-2 rounded-full border border-mut";
  ui.dataLabel.textContent = data ? (live ? "Live data" : "Demo data") : loading ? "Loading" : "No data";

  if (loading) ui.countdown.textContent = "Refreshing…";
  if (!data) {
    ui.updated.textContent = loading ? "Looking for planes…" : "";
  } else if (live) {
    ui.updated.textContent = `Updated ${clockTime(new Date(data.data.fetched_at))}`;
  } else {
    ui.updated.textContent = `Recorded ${recordedAt(new Date(data.data.data_time))}`;
  }

  const notices: string[] = [];
  if (result && !result.ok) {
    const { error } = result;
    const wait = error.retryAfterS ? ` Trying again ${waitPhrase(error.retryAfterS)}.` : "";
    notices.push(error.message + (error.message.includes("Try again") ? "" : wait));
    if (data) notices.push(`Showing the last results, from ${clockTime(new Date(data.data.fetched_at))}.`);
  } else if (data?.data.fallback_reason) {
    notices.push(data.data.fallback_reason);
  }
  ui.notice.textContent = notices.join(" ");
  ui.notice.hidden = notices.length === 0;
}

function announce(): void {
  const data = state.lastGood;
  if (!data) return;
  const text = data.flights.length === 0 && data.message ? data.message : flightCount(data.flights.length);
  if (text !== state.lastAnnounced || state.manual) {
    ui.announcer.textContent = text;
    state.lastAnnounced = text;
  }
}

function select(hex: string): void {
  state.selected = state.selected === hex ? null : hex;
  const flights = state.lastGood?.flights ?? [];
  renderFlights(ui.list, flights, state.units, state.selected, select);
  map.setFlights(flights, state.selected);
  if (state.selected) {
    revealRow(ui.list, state.selected);
    map.reveal(state.selected);
  }
}

// ---------- View controls ----------

function moveTo(lat: number, lon: number, source: "device" | "pin", fit: boolean): void {
  state.view = { ...state.view, lat, lon };
  state.located = source;
  map.setView(state.view, fit);
  ui.locationText.textContent =
    source === "device"
      ? "Using your location. Drag the pin to adjust."
      : `Pin at ${lat.toFixed(2)}, ${lon.toFixed(2)}. Drag it or tap the map to move it.`;
  viewChanged();
}

function setBearing(bearing: number): void {
  if (bearing === state.view.bearing) return;
  state.view = { ...state.view, bearing };
  map.setView(state.view, false);
  viewChanged();
}

const map = new SkyMap($("map", HTMLElement), state.view, {
  onMove: (lat, lon) => {
    moveTo(lat, lon, "pin", false);
  },
  onSelect: select,
});

const dial = new Dial($("dial", HTMLElement), (bearing) => {
  if (compass.active) stopCompass();
  setBearing(bearing);
});
dial.set(state.view.bearing, state.view.fov);

const fovOptions = new OptionGroup<number>($("fov-options", HTMLElement), (fov) => {
  state.view = { ...state.view, fov };
  dial.set(state.view.bearing, fov);
  map.setView(state.view, false);
  viewChanged();
});
fovOptions.render(
  FOV_PRESETS.map((v) => ({ value: v, label: v === 360 ? "All around" : `${v}°` })),
  state.view.fov,
);

const radiusOptions = new OptionGroup<number>($("radius-options", HTMLElement), (radiusKm) => {
  state.view = { ...state.view, radiusKm };
  map.setView(state.view, true);
  viewChanged();
});
function renderRadiusOptions(): void {
  radiusOptions.render(
    RADIUS_PRESETS_KM.map((v) => ({ value: v, label: radiusLabel(v, state.units) })),
    state.view.radiusKm,
  );
}
renderRadiusOptions();

new OptionGroup<Units>($("unit-options", HTMLElement), (units) => {
  state.units = units;
  try {
    localStorage.setItem(UNITS_KEY, units);
  } catch {
    // Private mode: the choice lasts for this visit only.
  }
  renderRadiusOptions();
  render();
}).render(
  [
    { value: "imperial", label: "Feet, miles" },
    { value: "metric", label: "Metres, km" },
  ],
  state.units,
);

// ---------- Location ----------

ui.locate.addEventListener("click", () => {
  if (!("geolocation" in navigator)) {
    ui.locationText.textContent = geolocationMessage(2);
    return;
  }
  ui.locate.disabled = true;
  ui.locate.textContent = "Finding you…";
  navigator.geolocation.getCurrentPosition(
    (position) => {
      ui.locate.disabled = false;
      ui.locate.textContent = "Use my location";
      moveTo(position.coords.latitude, position.coords.longitude, "device", true);
    },
    (error) => {
      ui.locate.disabled = false;
      ui.locate.textContent = "Use my location";
      ui.locationText.textContent = geolocationMessage(error.code);
    },
    { enableHighAccuracy: false, timeout: 10_000, maximumAge: 60_000 },
  );
});

// ---------- Device compass ----------

let lastHeadingAt = 0;
const compass = new DeviceCompass(
  (heading) => {
    // Sensors fire many times a second; the dial redraws at most ten times a second.
    const now = performance.now();
    if (now - lastHeadingAt < 100) return;
    lastHeadingAt = now;
    dial.set(heading, state.view.fov);
    setBearing(snap(heading, BEARING_STEP));
  },
  () => {
    stopCompass();
    showCompassNote("Your device didn't report a compass heading. Turn the dial instead.");
  },
);

function showCompassNote(text: string): void {
  ui.compassNote.textContent = text;
  ui.compassNote.hidden = text === "";
}

function stopCompass(): void {
  compass.stop();
  ui.compassButton.textContent = "Use device compass";
  ui.compassButton.className = "btn-sm";
  ui.compassButton.setAttribute("aria-pressed", "false");
}

if (hasOrientationApi() && matchMedia("(pointer: coarse)").matches) {
  ui.compassButton.hidden = false;
  ui.compassButton.setAttribute("aria-pressed", "false");
  ui.compassButton.addEventListener("click", () => {
    if (compass.active) {
      stopCompass();
      return;
    }
    showCompassNote("");
    void compass.start().then((outcome) => {
      if (outcome === "started") {
        ui.compassButton.textContent = "Stop following compass";
        ui.compassButton.className = "btn-sm soft";
        ui.compassButton.setAttribute("aria-pressed", "true");
        showCompassNote("Hold your phone flat and point the top where you're looking.");
      } else if (outcome === "denied") {
        showCompassNote("Compass access was turned down. Turn the dial instead.");
      } else {
        showCompassNote("This device has no compass. Turn the dial instead.");
      }
    });
  });
}

// ---------- Refresh ----------

ui.refresh.addEventListener("click", () => {
  state.manual = true;
  void load();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && state.nextAt !== 0 && Date.now() >= state.nextAt) void load();
});
window.setInterval(tick, 1000);
void load();

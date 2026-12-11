/** The flight list: one button per plane, between hairlines, nearest first. */

import type { Flight, Units } from "../lib/types";
import { altitude, distance, flightId, operator, routeText, whereInSky } from "../lib/units";

function span(className: string, text: string): HTMLSpanElement {
  const node = document.createElement("span");
  node.className = className;
  node.textContent = text;
  return node;
}

function row(flight: Flight, units: Units, selected: boolean, onSelect: (hex: string) => void): HTMLLIElement {
  const item = document.createElement("li");
  item.className = "border-b border-line";
  item.dataset.hex = flight.hex;

  const button = document.createElement("button");
  button.type = "button";
  button.className = "flight-row";
  button.setAttribute("aria-pressed", String(selected));
  button.addEventListener("click", () => {
    onSelect(flight.hex);
  });

  const top = document.createElement("span");
  top.className = "flex items-baseline justify-between gap-3";
  const name = document.createElement("span");
  name.className = "flex min-w-0 flex-wrap items-baseline gap-x-2";
  name.append(span("font-display text-lg leading-tight", flightId(flight)));
  const op = operator(flight);
  if (op) name.append(span("text-sm text-mut", op));
  top.append(name, span("shrink-0 text-sm font-medium tabular-nums", distance(flight.distance_km, units)));

  const route = document.createElement("span");
  route.className = "text-[15px]";
  route.textContent = routeText(flight.route);
  if (flight.route?.plausible === false) {
    route.append(" ", span("kicker ml-1 bg-warn-soft px-1.5 py-0.5 text-warn", "Unconfirmed"));
    route.title = "This plane is not near the route on record, so the route may be out of date.";
  }

  const sky = span(
    "text-sm text-mut tabular-nums",
    `${whereInSky(flight.bearing_deg, flight.elevation_deg)} · ${altitude(flight.altitude_m, units)}`,
  );

  button.append(top, route, sky);
  item.append(button);
  return item;
}

export function renderFlights(
  list: HTMLOListElement,
  flights: readonly Flight[],
  units: Units,
  selected: string | null,
  onSelect: (hex: string) => void,
): void {
  const focusedHex = (document.activeElement?.closest("li[data-hex]") as HTMLElement | null)?.dataset.hex;
  list.replaceChildren(...flights.map((f) => row(f, units, f.hex === selected, onSelect)));
  if (focusedHex) {
    // Keep keyboard focus on the same plane across refreshes.
    list.querySelector<HTMLButtonElement>(`li[data-hex="${CSS.escape(focusedHex)}"] button`)?.focus({
      preventScroll: true,
    });
  }
}

export function revealRow(list: HTMLOListElement, hex: string): void {
  const item = list.querySelector<HTMLElement>(`li[data-hex="${CSS.escape(hex)}"]`);
  item?.scrollIntoView({
    block: "nearest",
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
  });
}

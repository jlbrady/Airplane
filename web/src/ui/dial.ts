/**
 * Compass dial: drag (mouse or touch) or use the arrow keys to set the direction you face.
 * The wedge shows the field of view, matching the cone on the map.
 */

import { bearingFromPointer, compassName, compassPoint, normalize, snap } from "../lib/compass";
import { BEARING_STEP } from "../lib/query";

const SVG_NS = "http://www.w3.org/2000/svg";
const SIZE = 200;
const C = SIZE / 2;
const R = 92;

function el<K extends keyof SVGElementTagNameMap>(
  name: K,
  attrs: Record<string, string | number>,
): SVGElementTagNameMap[K] {
  const node = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}

function polar(radius: number, bearing: number): [number, number] {
  const a = (bearing * Math.PI) / 180;
  return [C + radius * Math.sin(a), C - radius * Math.cos(a)];
}

function wedgePath(bearing: number, fov: number, radius: number): string {
  if (fov >= 360) {
    return `M ${C - radius} ${C} a ${radius} ${radius} 0 1 0 ${radius * 2} 0 a ${radius} ${radius} 0 1 0 ${-radius * 2} 0`;
  }
  const [x1, y1] = polar(radius, bearing - fov / 2);
  const [x2, y2] = polar(radius, bearing + fov / 2);
  const large = fov > 180 ? 1 : 0;
  return `M ${C} ${C} L ${x1} ${y1} A ${radius} ${radius} 0 ${large} 1 ${x2} ${y2} Z`;
}

export class Dial {
  readonly element: HTMLDivElement;
  private readonly wedge: SVGPathElement;
  private readonly needle: SVGLineElement;
  private readonly knob: SVGCircleElement;
  private readonly degrees: SVGTextElement;
  private readonly point: SVGTextElement;
  private bearing = 0;
  private fov = 90;

  constructor(
    host: HTMLElement,
    private readonly onInput: (bearing: number) => void,
  ) {
    this.element = document.createElement("div");
    this.element.className = "dial";
    this.element.tabIndex = 0;
    this.element.setAttribute("role", "slider");
    this.element.setAttribute("aria-label", "Direction you're facing");
    this.element.setAttribute("aria-valuemin", "0");
    this.element.setAttribute("aria-valuemax", "359");

    const svg = el("svg", { viewBox: `0 0 ${SIZE} ${SIZE}`, width: 184, height: 184 });
    svg.setAttribute("aria-hidden", "true");
    svg.append(el("circle", { cx: C, cy: C, r: R, fill: "var(--color-bg)", stroke: "var(--color-ink)" }));
    this.wedge = el("path", {
      fill: "var(--color-tint-soft)",
      stroke: "var(--color-accent)",
      "stroke-width": 1.5,
      "stroke-linejoin": "round",
    });
    svg.append(this.wedge);

    for (let b = 0; b < 360; b += 15) {
      const major = b % 90 === 0;
      const [x1, y1] = polar(R, b);
      const [x2, y2] = polar(R - (major ? 10 : 5), b);
      svg.append(
        el("line", {
          x1,
          y1,
          x2,
          y2,
          stroke: major ? "var(--color-ink)" : "var(--color-faint)",
          "stroke-width": major ? 1.5 : 1,
        }),
      );
    }
    for (const [label, b] of [["N", 0], ["E", 90], ["S", 180], ["W", 270]] as const) {
      const [x, y] = polar(R - 22, b);
      const text = el("text", {
        x,
        y,
        "text-anchor": "middle",
        "dominant-baseline": "central",
        "font-size": 13,
        "font-weight": 700,
        fill: b === 0 ? "var(--color-ink)" : "var(--color-mut)",
        "font-family": "var(--font-display)",
      });
      text.textContent = label;
      svg.append(text);
    }

    this.needle = el("line", {
      x1: C,
      y1: C,
      stroke: "var(--color-accent)",
      "stroke-width": 2,
      "stroke-linecap": "round",
    });
    this.knob = el("circle", { r: 8, fill: "var(--color-accent)", stroke: "var(--color-bg)", "stroke-width": 2 });
    svg.append(this.needle, this.knob);

    svg.append(el("circle", { cx: C, cy: C, r: 30, fill: "var(--color-bg)" }));
    this.degrees = el("text", {
      x: C,
      y: C - 5,
      "text-anchor": "middle",
      "dominant-baseline": "central",
      "font-size": 22,
      "font-weight": 600,
      fill: "var(--color-ink)",
      "font-family": "var(--font-display)",
    });
    this.point = el("text", {
      x: C,
      y: C + 15,
      "text-anchor": "middle",
      "dominant-baseline": "central",
      "font-size": 11,
      "font-weight": 700,
      "letter-spacing": "0.06em",
      fill: "var(--color-mut)",
    });
    svg.append(this.degrees, this.point);
    this.element.append(svg);
    host.append(this.element);

    this.bindPointer(svg);
    this.bindKeys();
    this.render();
  }

  set(bearing: number, fov: number): void {
    this.bearing = normalize(bearing);
    this.fov = fov;
    this.render();
  }

  private change(bearing: number): void {
    const next = snap(bearing, BEARING_STEP);
    if (next === this.bearing) return;
    this.bearing = next;
    this.render();
    this.onInput(next);
  }

  private bindPointer(svg: SVGSVGElement): void {
    const fromEvent = (event: PointerEvent): number => {
      const box = svg.getBoundingClientRect();
      return bearingFromPointer(box.left + box.width / 2, box.top + box.height / 2, event.clientX, event.clientY);
    };
    this.element.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      this.element.setPointerCapture(event.pointerId);
      this.element.focus({ preventScroll: true });
      this.change(fromEvent(event));
      event.preventDefault();
    });
    this.element.addEventListener("pointermove", (event) => {
      if (this.element.hasPointerCapture(event.pointerId)) this.change(fromEvent(event));
    });
  }

  private bindKeys(): void {
    const steps: Record<string, number> = {
      ArrowRight: BEARING_STEP,
      ArrowUp: BEARING_STEP,
      ArrowLeft: -BEARING_STEP,
      ArrowDown: -BEARING_STEP,
      PageUp: 45,
      PageDown: -45,
    };
    this.element.addEventListener("keydown", (event) => {
      const step = steps[event.key];
      if (step !== undefined) this.change(this.bearing + step);
      else if (event.key === "Home") this.change(0);
      else return;
      event.preventDefault();
    });
  }

  private render(): void {
    const [x, y] = polar(R - 10, this.bearing);
    this.wedge.setAttribute("d", wedgePath(this.bearing, this.fov, R - 1));
    this.needle.setAttribute("x2", String(x));
    this.needle.setAttribute("y2", String(y));
    this.knob.setAttribute("cx", String(x));
    this.knob.setAttribute("cy", String(y));
    const rounded = Math.round(this.bearing);
    this.degrees.textContent = `${rounded}°`;
    this.point.textContent = compassPoint(this.bearing);
    this.element.setAttribute("aria-valuenow", String(rounded));
    this.element.setAttribute("aria-valuetext", `${rounded} degrees, ${compassName(this.bearing)}`);
  }
}

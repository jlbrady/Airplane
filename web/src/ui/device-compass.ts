/**
 * "Use device compass": follows the phone's heading through DeviceOrientation events.
 * iOS needs a permission prompt from a tap; Android and others give absolute events.
 */

import { headingFromOrientation } from "../lib/compass";

type OrientationEvent = DeviceOrientationEvent & { webkitCompassHeading?: number };
interface PermissionApi { requestPermission?: () => Promise<"granted" | "denied"> }

/** How long to wait for a first heading before saying the device has no compass. */
const FIRST_READING_TIMEOUT_MS = 3000;

export type StartResult = "started" | "denied" | "unsupported";

export function hasOrientationApi(): boolean {
  return typeof window !== "undefined" && "DeviceOrientationEvent" in window;
}

function screenAngle(): number {
  return screen.orientation.angle;
}

export class DeviceCompass {
  private listener: ((event: Event) => void) | null = null;
  private eventName: "deviceorientationabsolute" | "deviceorientation" = "deviceorientation";
  private timeout: number | undefined;

  constructor(
    private readonly onHeading: (heading: number) => void,
    private readonly onSilent: () => void,
  ) {}

  get active(): boolean {
    return this.listener !== null;
  }

  /** Call from a click handler: iOS only shows its permission prompt during a user gesture. */
  async start(): Promise<StartResult> {
    if (!hasOrientationApi()) return "unsupported";
    const api = DeviceOrientationEvent as unknown as PermissionApi;
    if (typeof api.requestPermission === "function") {
      try {
        if ((await api.requestPermission()) !== "granted") return "denied";
      } catch {
        return "denied";
      }
    }
    this.stop();
    this.eventName = "ondeviceorientationabsolute" in window ? "deviceorientationabsolute" : "deviceorientation";
    let heard = false;
    this.listener = (event: Event) => {
      const heading = headingFromOrientation(event as OrientationEvent, screenAngle());
      if (heading === null) return;
      heard = true;
      this.onHeading(heading);
    };
    window.addEventListener(this.eventName, this.listener);
    this.timeout = window.setTimeout(() => {
      if (!heard) {
        this.stop();
        this.onSilent();
      }
    }, FIRST_READING_TIMEOUT_MS);
    return "started";
  }

  stop(): void {
    if (this.listener) window.removeEventListener(this.eventName, this.listener);
    this.listener = null;
    window.clearTimeout(this.timeout);
  }
}

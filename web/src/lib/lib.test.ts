import { describe, expect, it } from "vitest";

import {
  bearingFromPointer,
  compassName,
  compassPoint,
  headingFromOrientation,
  normalize,
  snap,
} from "./compass";
import { conePolygon, destinationPoint } from "./geo";
import { countdownText, flightCount, waitPhrase } from "./messages";
import { nearestPreset, visibleQuery, visibleUrl } from "./query";
import type { Flight } from "./types";
import { altitude, distance, flightId, operator, radiusLabel, routeText, whereInSky } from "./units";

describe("compass", () => {
  it.each([
    [0, "N"],
    [22.4, "N"],
    [22.6, "NE"],
    [180, "S"],
    [337.6, "N"],
    [359.9, "N"],
    [-45, "NW"],
    [765, "NE"],
  ])("compassPoint(%s) = %s", (bearing, expected) => {
    expect(compassPoint(bearing)).toBe(expected);
  });

  it("names points in words for screen readers", () => {
    expect(compassName(20)).toBe("north");
    expect(compassName(225)).toBe("south-west");
  });

  it("normalizes and snaps across 0/360", () => {
    expect(normalize(-10)).toBe(350);
    expect(normalize(360)).toBe(0);
    expect(snap(358, 5)).toBe(0);
    expect(snap(2.4, 5)).toBe(0);
    expect(snap(2.6, 5)).toBe(5);
    expect(snap(-7, 5)).toBe(355);
  });

  it("reads a pointer position relative to the dial centre", () => {
    expect(bearingFromPointer(50, 50, 50, 0)).toBeCloseTo(0);
    expect(bearingFromPointer(50, 50, 100, 50)).toBeCloseTo(90);
    expect(bearingFromPointer(50, 50, 50, 100)).toBeCloseTo(180);
    expect(bearingFromPointer(50, 50, 0, 50)).toBeCloseTo(270);
    expect(bearingFromPointer(50, 50, 60, 40)).toBeCloseTo(45);
  });

  it("reads iOS compass headings and corrects for screen rotation", () => {
    expect(headingFromOrientation({ alpha: 10, absolute: false, webkitCompassHeading: 30 }, 0)).toBe(30);
    expect(headingFromOrientation({ alpha: 10, absolute: false, webkitCompassHeading: 300 }, 90)).toBe(30);
  });

  it("reads absolute alpha elsewhere and ignores relative events", () => {
    expect(headingFromOrientation({ alpha: 90, absolute: true }, 0)).toBe(270);
    expect(headingFromOrientation({ alpha: 0, absolute: true }, 0)).toBe(0);
    expect(headingFromOrientation({ alpha: 90, absolute: false }, 0)).toBeNull();
    expect(headingFromOrientation({ alpha: null, absolute: true }, 0)).toBeNull();
  });
});

describe("query rounding", () => {
  const base = { lat: 42.365833, lon: -71.061944, bearing: 20, fov: 90, radiusKm: 35 };

  it("builds a canonical URL", () => {
    expect(visibleUrl(base)).toBe("/api/visible?lat=42.37&lon=-71.06&bearing=20&fov=90&radius_km=35");
  });

  it("gives nearby visitors the same URL", () => {
    const near = { ...base, lat: 42.3712, lon: -71.0571, bearing: 21.9 };
    expect(visibleQuery(near)).toBe(visibleQuery(base));
  });

  it("separates visitors about a kilometre apart", () => {
    expect(visibleQuery({ ...base, lat: 42.38 })).not.toBe(visibleQuery(base));
  });

  it("wraps bearing and snaps presets", () => {
    const q = visibleQuery({ ...base, bearing: 358.4, fov: 100, radiusKm: 30 });
    expect(q).toContain("bearing=0&fov=90&radius_km=35");
  });

  it("clamps coordinates and avoids negative zero and float noise", () => {
    expect(visibleQuery({ ...base, lat: 95, lon: -0.001 })).toMatch(/^lat=90\.00&lon=0\.00&/);
    expect(visibleQuery({ ...base, lat: 0.1 + 0.2 })).toMatch(/^lat=0\.30&/);
  });

  it("finds the nearest preset", () => {
    expect(nearestPreset(50, [10, 20, 35, 60])).toBe(60);
    expect(nearestPreset(27, [10, 20, 35, 60])).toBe(20);
  });
});

describe("units", () => {
  it("formats altitude", () => {
    expect(altitude(3000, "imperial")).toBe("9,800 ft");
    expect(altitude(10668, "imperial")).toBe("35,000 ft");
    expect(altitude(947, "metric")).toBe("950 m");
    expect(altitude(null, "metric")).toBe("Altitude unknown");
  });

  it("formats distance and radius", () => {
    expect(distance(13.2, "imperial")).toBe("8.2 mi");
    expect(distance(13.2, "metric")).toBe("13 km");
    expect(distance(9.94, "metric")).toBe("9.9 km");
    expect(radiusLabel(35, "imperial")).toBe("22 mi");
    expect(radiusLabel(35, "metric")).toBe("35 km");
  });

  it("says where to look", () => {
    expect(whereInSky(44, 12.4)).toBe("NE, 12° above horizon");
    expect(whereInSky(44, null)).toBe("NE");
    expect(whereInSky(200, 87)).toBe("Almost straight up");
  });

  const flight: Flight = {
    hex: "a1b2c3",
    callsign: null,
    registration: "N824AH",
    type_code: "C172",
    lat: 0,
    lon: 0,
    altitude_m: 500,
    on_ground: false,
    track_deg: null,
    ground_speed_mps: null,
    position_age_s: 1,
    distance_km: 1,
    bearing_deg: 0,
    compass: "N",
    elevation_deg: 20,
    airline: null,
    route: null,
  };

  it("names flights and operators", () => {
    expect(flightId(flight)).toBe("N824AH");
    expect(flightId({ ...flight, registration: null })).toBe("A1B2C3");
    expect(operator(flight)).toBe("C172");
    expect(operator({ ...flight, airline: { icao: "JBU", iata: "B6", name: "JetBlue Airways" } })).toBe(
      "JetBlue Airways",
    );
  });

  it("describes routes by city", () => {
    const airport = (city: string | null, name: string, code: string) => ({
      code,
      icao: null,
      iata: code,
      name,
      city,
      country: null,
    });
    expect(routeText(null)).toBe("Route unknown");
    expect(
      routeText({
        origin: airport("Boston", "Logan", "BOS"),
        destination: airport(null, "Pearson", "YYZ"),
        source: "adsbdb",
        plausible: true,
      }),
    ).toBe("Boston → Pearson");
  });
});

describe("geo", () => {
  it("round-trips a destination point", () => {
    const [lat, lon] = destinationPoint(0, 0, 90, 111.195);
    expect(lat).toBeCloseTo(0, 6);
    expect(lon).toBeCloseTo(1, 3);
  });

  it("wraps across the antimeridian", () => {
    const [, lon] = destinationPoint(0, 179.9, 90, 22.24);
    expect(lon).toBeCloseTo(-179.9, 2);
  });

  it("draws a wedge from the observer, or a full circle at 360°", () => {
    const wedge = conePolygon(42, -71, 20, 90, 35);
    expect(wedge[0]).toEqual([42, -71]);
    expect(wedge.length).toBe(1 + 31);
    const circle = conePolygon(42, -71, 20, 360, 35);
    expect(circle[0]).not.toEqual([42, -71]);
    expect(circle.length).toBe(121);
  });
});

describe("messages", () => {
  it("phrases waits", () => {
    expect(waitPhrase(30)).toBe("in 30 s");
    expect(waitPhrase(75)).toBe("in about a minute");
    expect(waitPhrase(240)).toBe("in about 4 minutes");
  });

  it("counts and counts down", () => {
    expect(flightCount(0)).toBe("No planes in view");
    expect(flightCount(1)).toBe("1 plane in view");
    expect(flightCount(3)).toBe("3 planes in view");
    expect(countdownText(18)).toBe("Next refresh in 18 s");
    expect(countdownText(0)).toBe("Refreshing…");
  });
});

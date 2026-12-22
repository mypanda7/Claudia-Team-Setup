import { ZONES } from './zones.ts';

const R = Math.PI / 180;

export function isLightAt(lat: number, lon: number, at: Date): boolean {
  const d = at.getTime() / 86400000 - 10957.5;
  const g = (357.528 + 0.9856003 * d) * R;
  const lambda = (280.46 + 0.9856474 * d) * R + (1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * R;
  const eps = (23.439 - 0.0000004 * d) * R;
  const ra = Math.atan2(Math.cos(eps) * Math.sin(lambda), Math.cos(lambda));
  const dec = Math.asin(Math.sin(eps) * Math.sin(lambda));
  const h = (280.46061837 + 360.98564736629 * d + lon) * R - ra;
  const alt = Math.asin(Math.sin(lat * R) * Math.sin(dec) + Math.cos(lat * R) * Math.cos(dec) * Math.cos(h));
  return alt > -0.833 * R;
}

export function zoneLight(zone: string, at: Date): boolean | null {
  const p = ZONES[zone];
  return p ? isLightAt(p[0], p[1], at) : null;
}

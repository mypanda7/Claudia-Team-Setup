export function keepOpener<E extends object>(prev: E | null, active: E | null, insidePanel: boolean): E | null {
  return active && !insidePanel ? active : prev;
}

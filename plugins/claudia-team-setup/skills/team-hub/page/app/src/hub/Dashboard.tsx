import { useEffect, useRef, type ReactNode } from 'react';
import { focusControl } from './focusBack';

export interface Tile {
  title: string;
  number?: number | string;
  note?: string;
  bars?: [string, number][];
  rows?: { label: string; value?: string | number; go?: () => void }[];
  empty?: string;
}

export const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toLocaleDateString('en-CA');
export const today = () => new Date().toLocaleDateString('en-CA');
export function countBy<R>(rows: R[], key: (r: R) => string): [string, number][] {
  const n = new Map<string, number>();
  rows.forEach((r) => n.set(key(r), (n.get(key(r)) ?? 0) + 1));
  return [...n].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

export function Dashboard({ label, back, tiles, extra }: { label: string; back: string; tiles: Tile[]; extra?: ReactNode }) {
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => head.current?.focus(), []);
  return (
    <>
      <div className="pc-board-bar">
        <a className="btn ghost small" href={back} onClick={() => focusControl(`.pc-board-bar > .icon-btn[href="${back}-dashboard"]`)}>Back to the board</a>
        <h2 ref={head} tabIndex={-1} className="pc-dash-title">{label}</h2>
        {extra}
      </div>
      <Tiles tiles={tiles} />
    </>
  );
}

function Tiles({ tiles }: { tiles: Tile[] }) {
  return (
    <>
      <div className="pc-dash">
        {tiles.map((t) => {
          const most = Math.max(1, ...(t.bars ?? []).map(([, n]) => n));
          return (
            <section key={t.title} className="card pc-dash-tile">
              <h3>{t.title}</h3>
              {t.number !== undefined && <p className="pc-dash-number">{t.number}</p>}
              {t.note && <p className="note">{t.note}</p>}
              {t.bars && (t.bars.length === 0 ? <p className="note">{t.empty}</p> : (
                <ul className="pc-dash-bars">
                  {t.bars.map(([name, n]) => (
                    <li key={name}>
                      <span>{name}</span>
                      <span className="pc-dash-track" aria-hidden="true"><span style={{ width: `${(n / most) * 100}%` }} /></span>
                      <strong>{n}</strong>
                    </li>
                  ))}
                </ul>
              ))}
              {t.rows && (t.rows.length === 0 ? <p className="note">{t.empty}</p> : (
                <ul className="pc-dash-rows">
                  {t.rows.map((r, i) => (
                    <li key={i}>
                      {r.go ? <button type="button" className="pc-dash-go" onClick={r.go}>{r.label}</button> : <span>{r.label}</span>}
                      {r.value !== undefined && <strong>{r.value}</strong>}
                    </li>
                  ))}
                </ul>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}

import { useState } from 'react';
import { Sheet } from '../components/ui';
import { FIELDS, countRules, type Field, type Rule } from './filters';

export type Options = Partial<Record<Field, [value: string, label: string][]>>;

export function Filter({ rules, set, options }: { rules: Rule[]; set: (rules: Rule[]) => void; options: Options }) {
  const [open, setOpen] = useState(false);
  const n = countRules(rules);
  const change = (i: number, next: Rule) => set(rules.map((r, j) => (j === i ? next : r)));
  return (
    <>
      <button type="button" className="btn ghost small" aria-haspopup="dialog" onClick={() => setOpen(true)}>{n ? `Filter (${n})` : 'Filter'}</button>
      <Sheet open={open} onClose={() => setOpen(false)} title="Filter" variant={matchMedia('(min-width: 768px)').matches ? 'side' : 'bottom'}>
        {rules.map((r, i) => {
          const picks = options[r.field];
          return (
            <div className="pc-filter-row" key={i}>
              <div className="field">
                <select aria-label={`Field ${i + 1}`} value={r.field} onChange={(e) => change(i, { field: e.target.value as Field, value: '' })}>
                  {FIELDS.map(([f, name]) => <option key={f} value={f}>{name}</option>)}
                </select>
              </div>
              <div className="field">
                {picks ? (
                  <select aria-label={`Value ${i + 1}`} value={r.value} onChange={(e) => change(i, { ...r, value: e.target.value })}>
                    <option value="">Choose…</option>
                    {picks.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                  </select>
                ) : (
                  <input aria-label={`Value ${i + 1}`} type="text" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Type…" value={r.value} onChange={(e) => change(i, { ...r, value: e.target.value })} />
                )}
              </div>
              <button type="button" className="icon-btn" aria-label={`Remove filter ${i + 1}`} onClick={() => set(rules.filter((_, j) => j !== i))}><span aria-hidden="true">✕</span></button>
            </div>
          );
        })}
        <button type="button" className="btn ghost block" onClick={() => set([...rules, { field: 'stage', value: '' }])}>Add filter</button>
        {rules.length > 0 && <button type="button" className="btn ghost block" onClick={() => set([])}>Clear all</button>}
      </Sheet>
    </>
  );
}

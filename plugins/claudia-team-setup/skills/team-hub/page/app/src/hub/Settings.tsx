import { useState } from 'react';
import { BackIcon } from '../components/icons';
import { focusControl } from './focusBack';
import { DAYS_MAX, LAST_MAX, loadKeep, saveKeep, validDays, validLast, type Keep } from './archive';

export function Settings() {
  const [keep, setKeep] = useState<Keep>(loadKeep);
  const [days, setDays] = useState(String(keep.mode === 'days' ? keep.days : 30));
  const [last, setLast] = useState(String(keep.mode === 'last' ? keep.last : 50));
  const [bad, setBad] = useState<'days' | 'last' | null>(null);
  const choose = (next: Keep) => (setKeep(next), saveKeep(next));
  const type = (which: 'days' | 'last', text: string) => {
    (which === 'days' ? setDays : setLast)(text);
    const n = Number(text);
    if (!(which === 'days' ? validDays(n) : validLast(n))) return void setBad(which);
    setBad(null);
    choose(which === 'days' ? { mode: 'days', days: n } : { mode: 'last', last: n });
  };
  return (
    <>
      <div className="row">
        <a className="icon-btn" href="#tech-dashboard" aria-label="Back" onClick={() => focusControl('.pc-board-bar > .icon-btn[href="#settings"]')}><BackIcon size={20} /></a>
        <h1>Settings</h1>
      </div>
      <section className="card stack">
        <fieldset className="field">
          <legend>Done tasks</legend>
          <label className="pc-radio"><input type="radio" name="done-keep" checked={keep.mode === 'all'} onChange={() => (setBad(null), choose({ mode: 'all' }))} /> Keep all done tasks</label>
          <label className="pc-radio">
            <input type="radio" name="done-keep" checked={keep.mode === 'days'} onChange={() => type('days', days)} /> Keep done tasks for the last{' '}
            <input type="number" inputMode="numeric" min={1} max={DAYS_MAX} aria-label="Days" aria-invalid={bad === 'days'} value={days} onChange={(e) => type('days', e.target.value)} /> days
          </label>
          {bad === 'days' && <p className="msg err" role="status">{`Enter a number from 1 to ${DAYS_MAX}.`}</p>}
          <label className="pc-radio">
            <input type="radio" name="done-keep" checked={keep.mode === 'last'} onChange={() => type('last', last)} /> Keep the last{' '}
            <input type="number" inputMode="numeric" min={1} max={LAST_MAX} aria-label="Number of tasks" aria-invalid={bad === 'last'} value={last} onChange={(e) => type('last', e.target.value)} /> done tasks
          </label>
          {bad === 'last' && <p className="msg err" role="status">{`Enter a number from 1 to ${LAST_MAX}.`}</p>}
        </fieldset>
        <p className="note">{"Older done tasks are archived. Nothing is deleted; they stay in your project's board file."}</p>
      </section>
    </>
  );
}

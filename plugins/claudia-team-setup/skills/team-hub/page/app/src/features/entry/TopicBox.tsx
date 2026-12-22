import { useEffect, useState, type KeyboardEvent } from 'react';
import { graphemes, TOPIC_MAX, TOPIC_MIN, type Interest } from '@app/shared';
import { copy, fill } from '../../copy';

export const topicTidy = (s: string) => s.replace(/\s+/gu, ' ').trim();
const key = (s: string) => topicTidy(s).replace(/[‌‍️]/g, '').toLocaleLowerCase();

export function readTopic(text: string, topics: Interest[]): { empty: true } | { slug: string } | { unknown: string } {
  const name = topicTidy(text);
  if (graphemes(name).length < TOPIC_MIN) return { empty: true };
  const hit = topics.find((t) => key(t.label) === key(name));
  if (hit) return { slug: hit.slug };
  const [first = '', ...rest] = name;
  return { unknown: first.toUpperCase() + rest.join('') };
}

export function TopicBox({ id, value, onChange, topics, open, setOpen, invalid, onLeft }: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  topics: Interest[];
  open: boolean;
  setOpen: (open: boolean) => void;
  invalid: boolean;
  onLeft: () => void;
}) {
  const [typed, setTyped] = useState(false);
  const [active, setActive] = useState(-1);
  const found = typed ? topics.filter((t) => key(t.label).includes(key(value))) : topics;
  const shown = open && found.length > 0;
  const pick = (t: Interest) => (onChange(t.label), setOpen(false), setActive(-1));
  useEffect(() => {
    if (shown) document.getElementById(active < 0 ? `${id}-list` : `${id}-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [shown, active, id]);
  const [press] = useState(() => ({ leaving: false }));
  useEffect(() => {
    const down = (e: Event) => (press.leaving = Boolean((e.target as Element).closest?.('[data-close], [data-leave]')));
    const typing = () => (press.leaving = false);
    document.addEventListener('pointerdown', down, true);
    document.addEventListener('keydown', typing, true);
    return () => {
      document.removeEventListener('pointerdown', down, true);
      document.removeEventListener('keydown', typing, true);
    };
  }, [press]);

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!shown) return setOpen(true);
      setActive((i) => (e.key === 'ArrowDown' ? (i + 1) % found.length : (i <= 0 ? found.length : i) - 1));
    } else if (e.key === 'Escape' && shown) {
      e.stopPropagation();
      setOpen(false);
    } else if (e.key === 'Enter') {
      if (shown && found[active]) return e.preventDefault(), pick(found[active]);
      const read = readTopic(value, topics);
      if (!shown && 'slug' in read) return;
      e.preventDefault();
      setOpen(false);
      if ('slug' in read) onChange(topics.find((t) => t.slug === read.slug)!.label);
      else onLeft();
    }
  };

  return (
    <div className="pc-topic">
      <input
        id={id}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={shown}
        aria-controls={`${id}-list`}
        aria-activedescendant={shown && active >= 0 ? `${id}-${active}` : undefined}
        aria-describedby={`${id}-err`}
        aria-invalid={invalid}
        autoComplete="off"
        dir="auto"
        value={value}
        onFocus={(e) => (e.target.select(), setTyped(false), setActive(-1), setOpen(true))}
        onClick={() => setOpen(true)}
        onChange={(e) => (onChange(graphemes(e.target.value).slice(0, TOPIC_MAX).join('')), setTyped(true), setActive(-1), setOpen(true))}
        onKeyDown={onKey}
        onBlur={(e) => {
          if (document.activeElement === e.target) return;
          setOpen(false);
          if (!press.leaving && !(e.relatedTarget as Element | null)?.closest('[data-close], [data-leave]')) onLeft();
        }}
      />
      {
}
      <ul id={`${id}-list`} className="pc-topic-opts" role="listbox" aria-label={copy.create.topic} tabIndex={-1} hidden={!shown} onMouseDown={(e) => e.preventDefault()}>
        {shown &&
          found.map((t, i) => (
            <li key={t.slug} id={`${id}-${i}`} role="option" aria-selected={i === active} onClick={() => pick(t)}>
              <bdi>{t.label}</bdi>
            </li>
          ))}
      </ul>
      <p className="visually-hidden" aria-live="polite">
        {open && typed ? (found.length ? fill(copy.create.topicMatches, { n: found.length }) : copy.create.topicNoMatch) : ''}
      </p>
    </div>
  );
}

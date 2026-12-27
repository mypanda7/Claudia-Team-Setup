type Row = { avatar: string; name?: string; text?: string; picture?: React.ReactNode; reactions?: string[] };

const NOODLES = (
  <svg className="pc-peek-pic" viewBox="0 0 200 140">
    <rect width="200" height="140" fill="var(--vote-line)" />
    <ellipse cx="100" cy="76" rx="72" ry="48" fill="var(--card)" />
    <ellipse cx="100" cy="70" rx="60" ry="34" fill="var(--star)" />
    <g fill="none" stroke="var(--vote-bg)" strokeWidth="5" strokeLinecap="round"><path d="M55 68q15-14 30 0t30 0t28 0" /><path d="M62 80q14-12 28 0t28 0t20-2" /></g>
    <ellipse cx="78" cy="60" rx="15" ry="11" fill="var(--card)" />
    <circle cx="79" cy="60" r="6" fill="var(--vote-line)" />
    <g fill="var(--accent)"><circle cx="120" cy="58" r="8" /><circle cx="131" cy="66" r="6" /></g>
    <path d="M118 20L190 64M128 14L196 52" stroke="var(--fg)" strokeWidth="4" strokeLinecap="round" />
  </svg>
);
const SUNSET = (
  <svg className="pc-peek-pic" viewBox="0 0 200 140">
    <rect width="200" height="140" fill="var(--error)" />
    <rect width="200" height="50" fill="var(--muted)" />
    <circle cx="140" cy="78" r="22" fill="var(--star)" />
    <path d="M0 105Q50 70 100 100T200 92V140H0Z" fill="var(--line)" />
    <path d="M0 122Q70 100 130 122T200 116V140H0Z" fill="var(--bg)" />
  </svg>
);
const ROWS: Row[] = [
  { avatar: '🦊', name: 'MiaMoon', text: 'Who else is still up? 🌙', reactions: ['❤️ 3', '😂 1'] },
  { avatar: '🐼', name: 'Jas', text: 'Me! Making noodles again 🍜' },
  { avatar: '🐼', picture: NOODLES, reactions: ['😍 5', '🤤 2'] },
  { avatar: '🐨', name: 'KikoK', text: 'Save me some 😂', reactions: ['😂 4'] },
  { avatar: '🦊', name: 'MiaMoon', text: 'Sunset from my window earlier' },
  { avatar: '🦊', picture: SUNSET, reactions: ['❤️ 6'] },
  { avatar: '🐨', name: 'KikoK', text: 'Karaoke night Friday, who is in? 🎤', reactions: ['🙌 3'] },
];

export function Frost() {
  return ROWS.map(({ avatar, name, text, picture, reactions }, i) => (
    <div key={i} className="pc-row first last">
      <span className="pc-avatar">{avatar}</span>
      <div className="pc-bubble-wrap">
        {name && <span className="note">{name}</span>}
        {picture ?? <div className="pc-bubble text">{text}</div>}
        {reactions && <div className="pc-peek-react">{reactions.map((r) => <span key={r}>{r}</span>)}</div>}
      </div>
    </div>
  ));
}

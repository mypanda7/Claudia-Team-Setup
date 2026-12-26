import type { ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { useSession } from '../lib/sessionContext';
import { levelLine, levelOf } from '../lib/stars';
import { copy, fill } from '../copy';
import { Star } from './Star';

export const starsPath = (userId: number, groupId: number, meId: number) => (userId === meId ? '/me/stars' : `/stars/${groupId}/${userId}`);

export const starName = (key: string): string | null => {
  const level = levelOf(key);
  return level ? levelLine(level) : (copy.stars.ways[key as keyof typeof copy.stars.ways]?.[0] ?? null);
};

export function StarRow({ done, name, hint, side, children }: { done: boolean; name: string; hint?: string; side?: ReactNode; children?: ReactNode }) {
  return (
    <li className="pc-stars-row">
      <span className={done ? 'pc-stars-tick' : 'pc-stars-tick off'} aria-hidden="true">{done ? '✓' : '○'}</span>
      <span className="pc-stars-text">
        <b>{name}</b>
        {done && <span className="visually-hidden"> {copy.stars.done}</span>}
        {hint && <small>{hint}</small>}
        {children}
      </span>
      {side}
    </li>
  );
}

export const TheirList = ({ earned }: { earned: { key: string }[] }) => (
  <ul className="pc-stars-list">
    {earned.map(({ key }) => {
      const name = copy.stars.theirWays[key] ?? starName(key);
      const level = levelOf(key);
      return name && <StarRow key={key} done name={name} side={<span className="pc-stars-plus">+1</span>} hint={level ? fill(copy.stars.level, { n: String(level.step), of: String(level.of) }) : undefined} />;
    })}
  </ul>
);

export function TheirStars({ userId, groupId, name, stars, onOpen }: { userId: number; groupId: number; name: string; stars: number | undefined; onOpen?: () => void }) {
  const { me } = useSession();
  const navigate = useNavigate();
  if (!stars) return null;
  const label = stars === 1 ? copy.stars.one : fill(copy.stars.count, { n: String(stars) });
  if (!me || me.isGuest) return <span className="pc-stars-ro" role="img" aria-label={label}>{stars} <Star /></span>;
  const open = () => {
    onOpen?.();
    navigate(starsPath(userId, groupId, me.id), { state: { name, stars } });
  };
  return <button type="button" className="pc-stars-btn" aria-label={label} onClick={open}>{stars} <Star /></button>;
}

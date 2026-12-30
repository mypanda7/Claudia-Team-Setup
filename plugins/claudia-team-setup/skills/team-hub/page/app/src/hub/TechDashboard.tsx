import { GearIcon } from '../components/icons';
import { Loading } from '../components/Loading';
import { RetryButton } from '../components/ui';
import { NoBoard, useBoard, withIds } from './Board';
import { showCard } from './CardPanel';
import { Dashboard } from './Dashboard';
import { isRestarted } from './link';
import { boardTiles } from './tiles';

export function TechDashboard() {
  const { doc, down, load } = useBoard();
  const banner = down && (
    <div className="pc-banner row spread wrap-row" role="alert">
      <span>{down}</span>
      {!isRestarted() && <RetryButton onClick={() => void load()} />}
    </div>
  );
  if (!doc) return banner || <Loading />;
  if (doc.state === 'none') return <NoBoard banner={banner} />;
  return (
    <>
      {banner}
      <Dashboard
        label="Dashboard"
        back="#tech"
        tiles={boardTiles(withIds(doc.rows), showCard, new Date().toISOString(), undefined, doc.agents)}
        extra={<a className="icon-btn" href="#settings" aria-label="Board settings"><GearIcon /></a>}
      />
    </>
  );
}

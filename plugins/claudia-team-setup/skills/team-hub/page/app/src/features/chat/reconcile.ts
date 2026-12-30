export function reconcilePlan(loaded: readonly number[], noted: ReadonlySet<number>, page: readonly { id: number }[], hasOlder = false): { drop: number[]; put: number[]; reload: boolean } {
  const inPage = new Set(page.map((m) => m.id));
  const oldest = page.length ? Math.min(...inPage) : 0;
  const newest = noted.size ? Math.max(...noted) : 0;
  const have = new Set(loaded);
  const drop = [...noted].filter((id) => id >= oldest && !inPage.has(id));
  const kept = loaded.filter((id) => !drop.includes(id));
  const floor = hasOlder && kept.length ? Math.min(...kept) : 0;
  const put: number[] = [];
  let reload = false;
  for (const id of inPage) {
    if (have.has(id) || id > newest) put.push(id);
    else if (id >= floor) reload = true;
  }
  return { drop, put, reload };
}

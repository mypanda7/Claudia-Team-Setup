
export function queueAt(ids: number[], currentId: number | null, lastIndex: number): number {
  if (!ids.length) return -1;
  if (currentId == null) return 0;
  const i = ids.indexOf(currentId);
  return i >= 0 ? i : Math.min(Math.max(lastIndex, 0), ids.length - 1);
}

export function placeRecords(groupTimes: number[], answeredAt: number[]): number[] {
  return answeredAt.map((t) => {
    let at = -1;
    for (let i = 0; i < groupTimes.length; i++) if (groupTimes[i]! <= t) at = i;
    return at;
  });
}

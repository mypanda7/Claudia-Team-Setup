export function edges(list: Element, box: Element, screen: number) {
  const bottom = list.getBoundingClientRect().bottom;
  const card = box.querySelector<HTMLElement>(':scope > .pc-push-ask');
  const up = card ? card.offsetHeight + 8 : 0;
  const own = box.getBoundingClientRect().bottom - bottom;
  return { box: own, pill: own + up, edge: screen - bottom + up };
}

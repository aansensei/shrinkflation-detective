export function activeSection(tops: number[], height: number, atBottom: boolean): number {
  if (!tops.length) return -1;
  if (atBottom) return tops.length - 1;
  return tops.reduce((active, top, index) => top <= height * 0.35 ? index : active, 0);
}

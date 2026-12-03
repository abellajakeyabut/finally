// Squarified treemap (Bruls, Huizing & van Wijk): lays items out inside a
// width x height box, keeping each rectangle as close to square as possible.

export interface TreemapItem<T> {
  value: number;
  data: T;
}

export interface TreemapRect<T> {
  x: number;
  y: number;
  w: number;
  h: number;
  data: T;
}

interface Cell<T> {
  area: number;
  data: T;
}

function worstRatio<T>(row: Cell<T>[], side: number): number {
  let sum = 0,
    max = 0,
    min = Infinity;
  for (const r of row) {
    sum += r.area;
    max = Math.max(max, r.area);
    min = Math.min(min, r.area);
  }
  const s2 = side * side,
    sum2 = sum * sum;
  return Math.max((s2 * max) / sum2, sum2 / (s2 * min));
}

export function squarify<T>(items: TreemapItem<T>[], width: number, height: number): TreemapRect<T>[] {
  const positive = items.filter((i) => i.value > 0).sort((a, b) => b.value - a.value);
  const total = positive.reduce((s, i) => s + i.value, 0);
  if (!positive.length || width <= 0 || height <= 0) return [];

  const scale = (width * height) / total;
  const queue: Cell<T>[] = positive.map((i) => ({ area: i.value * scale, data: i.data }));
  const out: TreemapRect<T>[] = [];
  let x = 0,
    y = 0,
    w = width,
    h = height;

  const layoutRow = (row: Cell<T>[]) => {
    const sum = row.reduce((s, r) => s + r.area, 0);
    if (w >= h) {
      const colW = sum / h; // column down the left edge
      let cy = y;
      for (const r of row) {
        const rh = r.area / colW;
        out.push({ x, y: cy, w: colW, h: rh, data: r.data });
        cy += rh;
      }
      x += colW;
      w -= colW;
    } else {
      const rowH = sum / w; // row along the top edge
      let cx = x;
      for (const r of row) {
        const rw = r.area / rowH;
        out.push({ x: cx, y, w: rw, h: rowH, data: r.data });
        cx += rw;
      }
      y += rowH;
      h -= rowH;
    }
  };

  let row: Cell<T>[] = [];
  while (queue.length) {
    const side = Math.min(w, h);
    const next = queue[0];
    if (!row.length || worstRatio([...row, next], side) <= worstRatio(row, side)) {
      row.push(next);
      queue.shift();
    } else {
      layoutRow(row);
      row = [];
    }
  }
  if (row.length) layoutRow(row);
  return out;
}

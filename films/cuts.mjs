// node cuts.mjs <one|two> <time>...  Finds pictures that jump at a cut: the change there against the change before and after.
import { createCanvas } from "./lib/kit.mjs";
const [film, ...times] = process.argv.slice(2);
const { draw } = await import(`./${film}.mjs`);
const big = createCanvas(1920, 1080), small = createCanvas(192, 108), y = small.getContext("2d", { willReadFrequently: true });
const look = (f) => { const x = big.getContext("2d"); draw(x, f / 60, 0); y.drawImage(big, 0, 0, 192, 108); return y.getImageData(0, 0, 192, 108).data; };
const gap = (a, b) => { let s = 0; for (let i = 0; i < a.length; i += 4) s += Math.abs(a[i] + a[i + 1] + a[i + 2] - b[i] - b[i + 1] - b[i + 2]) / 3; return s / (a.length / 4); };
for (const t of times.map(Number)) {
  const f = Math.ceil(t * 60 - 1e-6), p = [-3, -2, -1, 0, 1, 2].map((d) => look(f + d));
  const d = p.slice(1).map((q, i) => gap(p[i], q)), calm = Math.max(d[0], d[1], d[3], d[4]);
  const at = d[2];
  console.log(`${t}: ${at.toFixed(2)} at the cut, ${calm.toFixed(2)} around it ${at > 2 * calm + 0.6 ? " <-- JUMP" : ""}`);
}

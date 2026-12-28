// node still.mjs <film> <out.png> <columns> <t> <t> ...  A sheet of moments, to look at.
import fs from "node:fs";
import { createCanvas, H, W } from "./lib/kit.mjs";
const [film, out, cols, ...times] = process.argv.slice(2);
const { draw } = await import(`./${film}.mjs`);
const n = Number(cols), w = n === 1 ? 1600 : Math.floor(1920 / n), h = Math.round((w * 9) / 16);
const sheet = createCanvas(w * n, h * Math.ceil(times.length / n)), s = sheet.getContext("2d");
const c = createCanvas(W, H), x = c.getContext("2d");
const a = Date.now();
times.forEach((t, i) => {
  x.reset?.(); x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1;
  draw(x, Number(t), Math.round(t * 60));
  const [px, py] = [(i % n) * w, Math.floor(i / n) * h];
  s.drawImage(c, px, py, w - 4, h - 4);
  s.fillStyle = "#c00"; s.font = "18px Mono"; s.fillText(t, px + 8, py + 20);
});
console.log(((Date.now() - a) / times.length).toFixed(0), "ms a frame");
fs.writeFileSync(out, sheet.toBuffer("image/png"));

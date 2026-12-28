// Jackets from web/components/jacket.tsx, and a book that opens with pages that bend.
import { C, E, H, Path2D, W, at, box, clamp, createCanvas, dot, lerp, logo, seg, text, width, wrap } from "./kit.mjs";

const TONES = ["aqua", "teal", "sand", "ink", "mist"];
const CLOTH = {
  aqua: ["#80d1cf", "#16302f", "#163d3c"], teal: ["#163d3c", "#dcefeb", "#80d1cf"],
  sand: ["#cbbca4", "#2c2a22", "#1d5653"], mist: ["#dcefeb", "#163d3c", "#1d5653"],
  ink: ["#20504e", "#c4e9e6", "#cbbca4"],
};
const plain = (s) => s.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, "");
const numberOf = (s) => {
  let n = 30406;
  for (const c of s) n = (n * 31 + c.codePointAt(0)) >>> 0;
  return n;
};
const drawing = (x, n) => {
  const cx = 20 + (n % 61), cy = 74 + ((n >>> 6) % 40);
  const drop = (a, b, rings) => {
    for (let r = 0; r < rings; r++) {
      x.globalAlpha = 0.75 - r * 0.055;
      dot(x, a, b, 2.5 + r * 5.2 + r * r * 0.55, null, x.strokeStyle, 0.95 - r * 0.055);
    }
  };
  const kind = (n >>> 9) % 4;
  if (kind === 0) drop(cx, cy, 11);
  else if (kind === 1) drop(16 + (n % 14), 78, 9), drop(72 + (n % 13), 106, 9);
  else if (kind === 2)
    for (let l = 0; l < 11; l++) {
      x.globalAlpha = 0.8 - l * 0.05;
      x.lineWidth = 0.95 - l * 0.045;
      x.stroke(new Path2D(`M${-((n + l * 9) % 50)} ${72 + l * 5.4}q12.5 ${-(9 - l * 0.7)} 25 0${"t25 0".repeat(6)}`));
    }
  else {
    x.globalAlpha = 0.85;
    dot(x, cx, 76, 13, x.strokeStyle);
    for (let l = 0; l < 10; l++) {
      const half = 9 + ((n >>> l) % 7) * 2.6 + l * 1.5;
      x.globalAlpha = 0.8 - l * 0.05;
      x.lineWidth = 1.3 - l * 0.07;
      x.stroke(new Path2D(`M${cx - half} ${95 + l * 4}h${half * 2}`));
    }
  }
};
const jackets = new Map();
/** A cover as a picture, 2 to 3. A title of "" gives an empty cover. */
export const cover = (title, author = "", tone) => {
  const key = title + author + tone;
  if (jackets.has(key)) return jackets.get(key);
  const w = 800, h = 1200, c = createCanvas(w, h), x = c.getContext("2d");
  const n = numberOf(plain(title || "yours"));
  const [cloth, print] = CLOTH[tone ?? TONES[(n >>> 3) % 5]];
  x.beginPath(); x.roundRect(0, 0, w, h, [10, 20, 20, 10]); x.clip();
  x.fillStyle = cloth; x.fillRect(0, 0, w, h);
  x.save(); x.scale(8, 8); x.strokeStyle = print; drawing(x, title ? n : 22 + 61 * 3 + (12 << 6)); x.restore();
  const g = x.createLinearGradient(0, h * 0.72, 0, h * 0.86);
  g.addColorStop(0, cloth + "00"); g.addColorStop(1, cloth);
  x.fillStyle = g; x.fillRect(0, h * 0.72, w, h);
  if (title) {
    const long = Math.max(...title.split(" ").map((s) => s.length));
    const size = Math.min(title.length > 34 ? 88 : 116, 944 / Math.max(long, 6));
    wrap(title, "DisplayM", size, w * 0.8).forEach((l, i) => text(x, l, 104, 88 + size * 0.8 + i * size * 1.08, { font: "DisplayM", size, color: print }));
    text(x, author, 104, h - 78, { size: 47, color: print });
  }
  const hinge = x.createLinearGradient(0, 0, w * 0.09, 0);
  for (const [s, col] of [[0, "rgba(255,255,255,.16)"], [0.28, "rgba(255,255,255,0)"], [0.55, "rgba(10,30,30,0)"], [0.73, "rgba(10,30,30,.28)"], [1, "rgba(10,30,30,0)"]]) hinge.addColorStop(s, col);
  x.fillStyle = hinge; x.fillRect(0, 0, w * 0.09, h);
  jackets.set(key, c);
  return c;
};
export const ribbonOf = (title) => CLOTH[TONES[(numberOf(plain(title || "yours")) >>> 3) % 5]][2];

export const ribbon = (x, left, top, w, h, color) => {
  x.beginPath();
  x.moveTo(left, top); x.lineTo(left + w, top); x.lineTo(left + w, top + h);
  x.lineTo(left + w / 2, top + h - w * 0.5); x.lineTo(left, top + h);
  x.closePath(); x.fillStyle = color; x.fill();
};

/**
 * One leaf that turns around the spine at x = 0. `turn` goes from 0 (right) to 1 (left). The leaf
 * bends: its free edge follows later. It is drawn in thin upright strips, each with its own depth.
 */
export const leaf = (x, front, back, w, h, turn, { bend = 0.9, depth = 2600, stiff = false } = {}) => {
  if (turn <= 0) return x.drawImage(front, 0, -h / 2, w, h);
  if (turn >= 1) return x.drawImage(back, -w, -h / 2, w, h);
  const strips = 96;
  const strain = stiff ? 0 : Math.sin(turn * Math.PI) * bend;
  let px = 0, pz = 0;
  const out = [];
  for (let i = 0; i < strips; i++) {
    const u = (i + 0.5) / strips;
    const angle = clamp(turn * Math.PI + strain * (0.5 - u) * 1.6, 0, Math.PI);
    const x0 = px, z0 = pz;
    px += Math.cos(angle) * (w / strips);
    pz += Math.sin(angle) * (w / strips);
    out.push([x0, z0, px, pz, angle, i]);
  }
  // Far strips first.
  out.sort((a, b) => a[1] - b[1]);
  for (const [x0, z0, x1, z1, angle, i] of out) {
    const k0 = depth / (depth - z0), k1 = depth / (depth - z1);
    const a = x0 * k0, b = x1 * k1, k = (k0 + k1) / 2;
    const left = Math.min(a, b), wide = Math.abs(b - a);
    if (wide < 0.02) continue;
    const seen = b > a ? front : back;
    const sw = seen.width / strips;
    const from = b > a ? i * sw : seen.width - (i + 1) * sw;
    x.drawImage(seen, from, 0, sw, seen.height, left - 0.4, (-h / 2) * k, wide + 0.8, h * k);
    const dark = b > a ? 0.34 * Math.sin(angle) : 0.22 * Math.sin(angle) ** 0.8;
    x.fillStyle = `rgba(18,48,47,${dark})`;
    x.fillRect(left - 0.4, (-h / 2) * k, wide + 0.8, h * k);
  }
};

export const PAGE = { w: 520, h: 740 };
/** The lines of the page. The fifth is the line of the film. */
export const LINES = [
  "There was nothing so very remarkable in that; nor did",
  "Alice think it so very much out of the way to hear the",
  "Rabbit say to itself, “Oh dear! Oh dear! I shall be late!”;",
  "but when the Rabbit actually",
  "took a watch out of its waistcoat-pocket,",
  "and looked at it, and then hurried on, Alice started to",
  "her feet, for it flashed across her mind that she had",
  "never before seen a rabbit with either a waistcoat-pocket,",
  "or a watch to take out of it, and burning with curiosity,",
  "she ran across the field after it, and fortunately was just",
  "in time to see it pop down a large rabbit-hole under the",
  "hedge.",
  "In another moment down went Alice after it, never",
  "once considering how in the world she was to get out",
  "again.",
  "The rabbit-hole went straight on like a tunnel for some",
  "way, and then dipped suddenly down, so suddenly that",
  "Alice had not a moment to think about stopping",
];
export const TYPE = { size: 18.4, left: 48, top: 96, step: 31.5, key: 4 };
export const lineY = (i) => TYPE.top + i * TYPE.step + (i > 11 ? 9 : 0) + (i > 14 ? 9 : 0);
export const KEY = "took a watch out of its waistcoat-pocket";
export const keyBox = () => ({ x: TYPE.left, y: lineY(TYPE.key), w: width(KEY, "Book", TYPE.size) });
/** The right page, from its top left corner. `other` is the strength of all lines but the one. */
export const rightPage = (x, { other = 1, mark = 0, key = 1, color = "#fdfcf8", folio = true } = {}) => {
  x.fillStyle = color; x.fillRect(0, 0, PAGE.w, PAGE.h);
  const g = x.createLinearGradient(0, 0, 60, 0);
  g.addColorStop(0, "rgba(20,50,50,.2)"); g.addColorStop(0.4, "rgba(20,50,50,.06)"); g.addColorStop(1, "rgba(20,50,50,0)");
  x.fillStyle = g; x.fillRect(0, 0, 60, PAGE.h);
  if (mark > 0) {
    const k = keyBox();
    x.fillStyle = "#a9dedb"; x.fillRect(k.x - 2, k.y - 17, (k.w + 4) * mark, 23.5);
  }
  LINES.forEach((l, i) => text(x, l, TYPE.left, lineY(i), { font: "Book", size: TYPE.size, alpha: i === TYPE.key ? key : other }));
  if (folio) text(x, "43", PAGE.w / 2 + 12, PAGE.h - 34, { font: "Book", size: 14, color: C.soft, align: "center", alpha: other });
};
export const chapterPage = (x) => {
  x.fillStyle = "#fdfcf8"; x.fillRect(0, 0, PAGE.w, PAGE.h);
  const g = x.createLinearGradient(PAGE.w, 0, PAGE.w - 60, 0);
  g.addColorStop(0, "rgba(20,50,50,.24)"); g.addColorStop(0.4, "rgba(20,50,50,.07)"); g.addColorStop(1, "rgba(20,50,50,0)");
  x.fillStyle = g; x.fillRect(PAGE.w - 60, 0, 60, PAGE.h);
  logo(x, PAGE.w / 2, 262, 46, C.teal, C.aqua);
  text(x, "Chapter one", PAGE.w / 2, 352, { size: 22, color: C.soft, align: "center" });
  text(x, "Down the", PAGE.w / 2, 412, { font: "Display", size: 48, align: "center" });
  text(x, "Rabbit-Hole", PAGE.w / 2, 464, { font: "Display", size: 48, align: "center" });
};
const pictures = new Map();
export const picture = (name, draw, scale = 2, w = PAGE.w, h = PAGE.h) => {
  if (!pictures.has(name)) {
    const c = createCanvas(w * scale, h * scale), x = c.getContext("2d");
    x.scale(scale, scale); draw(x); pictures.set(name, c);
  }
  return pictures.get(name);
};
export const blank = (x) => {
  x.fillStyle = "#fbf9f2"; x.fillRect(0, 0, PAGE.w, PAGE.h);
  for (let i = 0; i < 19; i++) {
    x.fillStyle = "rgba(25,43,42,.13)";
    x.fillRect(48, 86 + i * 31.5, (i % 7 === 6 ? 190 : 412) - ((i * 37) % 26), 5.5);
  }
};

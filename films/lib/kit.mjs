// Small tools to draw a film: easing, text, water, one living line, and a book with real pages.
import { fileURLToPath } from "node:url";
import { createCanvas, GlobalFonts, Path2D } from "@napi-rs/canvas";
import { svgPathProperties } from "svg-path-properties";

export { createCanvas, Path2D };
export const W = 1920;
export const H = 1080;
const here = (path) => fileURLToPath(new URL(path, import.meta.url));

for (const [file, name] of Object.entries({
  display: "Display", displaym: "DisplayM", book: "Book", italic: "BookItalic",
  ui: "Ui", uim: "UiM", mono: "Mono", kn: "Kn", hi: "Hi",
})) GlobalFonts.registerFromPath(here(`../fonts/${file}.ttf`), name);

// The colours of web/app/globals.css.
export const C = {
  paper: "#f7f8f5", leaf: "#ffffff", ink: "#192b2a", soft: "#536664", rule: "#d5dcd8", field: "#7d8f8c",
  teal: "#163d3c", voice: "#1d5653", wash: "#dcefeb", aqua: "#80d1cf", mark: "#c4e9e6",
  sand: "#b7a58a", sandText: "#705f45", brick: "#9a3b2e",
  lo: "#6cc5c3", hi: "#c8efec",
  night: "#0f1b1b", nightLeaf: "#162625", nightInk: "#e3eae6", nightSoft: "#9db0ac", nightRule: "#2a3d3b",
  nightMark: "#24524f", nightBrick: "#f0a091", nightSand: "#cbbb9f",
  thread: "#4bb8b5", // Aqua, a little deeper, for a line on paper.
};

/* ---- Numbers ---- */
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, p) => a + (b - a) * p;
export const E = {
  line: (p) => p,
  in: (p) => p * p * p,
  out: (p) => 1 - (1 - p) ** 4,
  soft: (p) => 1 - (1 - p) ** 2.4,
  swing: (p) => (p < 0.5 ? 8 * p ** 4 : 1 - (-2 * p + 2) ** 4 / 2),
  sine: (p) => 0.5 - Math.cos(p * Math.PI) / 2,
  back: (p) => 1 + 2.4 * (p - 1) ** 3 + 1.4 * (p - 1) ** 2,
  spring: (p) => (p <= 0 ? 0 : p >= 1 ? 1 : 1 - Math.exp(-7 * p) * Math.cos(13 * p)),
};
/** 0 before `a`, 1 after `b`, eased between. */
export const seg = (t, a, b, ease = E.out) => ease(clamp((t - a) / (b - a)));
/** In at `a`, out at `b`. */
export const hold = (t, a, b, fadeIn = 0.5, fadeOut = 0.4) =>
  seg(t, a, a + fadeIn, E.soft) * (1 - seg(t, b - fadeOut, b, E.sine));
export const noise = (n) => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
export const mix = (a, b, p) => {
  const [x, y] = [rgb(a), rgb(b)];
  return "#" + x.map((v, i) => Math.round(lerp(v, y[i], clamp(p))).toString(16).padStart(2, "0")).join("");
};
export const fade = (hex, alpha) => `rgba(${rgb(hex).join(",")},${clamp(alpha)})`;

/* ---- Drawing ---- */
export const at = (x, alpha, draw) => {
  if (alpha <= 0.002) return;
  x.save();
  x.globalAlpha *= clamp(alpha);
  draw(x);
  x.restore();
};
export const move = (x, dx, dy, scale, angle, draw) => {
  x.save();
  x.translate(dx, dy);
  if (angle) x.rotate(angle);
  if (scale !== 1) x.scale(scale, scale);
  draw(x);
  x.restore();
};
export const box = (x, left, top, w, h, r, fill, stroke, line = 2) => {
  x.beginPath();
  x.roundRect(left, top, w, h, r);
  if (fill) (x.fillStyle = fill), x.fill();
  if (stroke) (x.strokeStyle = stroke), (x.lineWidth = line), x.stroke();
};
export const dot = (x, cx, cy, r, fill, stroke, line = 2) => {
  x.beginPath();
  x.arc(cx, cy, Math.max(0, r), 0, 7);
  if (fill) (x.fillStyle = fill), x.fill();
  if (stroke) (x.strokeStyle = stroke), (x.lineWidth = line), x.stroke();
};
const shades = new Map();
/** A soft shadow below a sheet. It is blurred one time and then used again. */
export const lift = (x, left, top, w, h, r = 14, strength = 0.3, spread = 34, color = "#0e2d2c", drop = 22) => {
  const [kw, kh] = [Math.round(w), Math.round(h)];
  const key = [kw, kh, r, spread, color].join();
  const pad = spread * 3;
  if (!shades.has(key)) {
    const c = createCanvas(Math.ceil((kw + pad * 2) / 4), Math.ceil((kh + pad * 2) / 4));
    const s = c.getContext("2d");
    s.scale(0.25, 0.25);
    s.filter = `blur(${spread / 4}px)`;
    box(s, pad, pad, kw, kh, r, color);
    shades.set(key, c);
  }
  at(x, strength, () => x.drawImage(shades.get(key), left - pad, top - pad + drop, w + pad * 2, h + pad * 2));
};
export const icon = (x, d, cx, cy, size, color, line = 1.7, fill = false) => {
  x.save();
  x.translate(cx - size / 2, cy - size / 2);
  x.scale(size / 24, size / 24);
  x.lineCap = x.lineJoin = "round";
  x.lineWidth = line;
  x.strokeStyle = x.fillStyle = color;
  const p = new Path2D(d);
  if (fill) x.fill(p);
  x.stroke(p);
  x.restore();
};
export const ICON = {
  mic: "M12 3.5a3 3 0 0 0-3 3V11a3 3 0 0 0 6 0V6.5a3 3 0 0 0-3-3ZM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  play: "M8 5.2v13.6L18.8 12z",
  check: "m5 12.5 4.5 4.5L19 7.5",
  close: "m6 6 12 12M18 6 6 18",
  trash: "M4.5 6.5h15M9.5 6.5V4h5v2.5M6.5 6.5l1 13.5h9l1-13.5M10.5 10.5V16M13.5 10.5V16",
  note: "M5 4.5h14V14l-5.5 5.5H5zM19 14h-5.5v5.5M8.5 9h7M8.5 12.5h3",
  pause: "M8.5 6v12M15.5 6v12",
};
/** Two leaves of an open book. `open` closes and opens them. */
export const logo = (x, cx, cy, height, a, b, open = 1) => {
  move(x, cx, cy, height / 20, 0, () => {
    for (const [side, color] of [[-1, a], [1, b]]) {
      x.save();
      x.scale(side * open, 1);
      x.fillStyle = color;
      x.fill(new Path2D("M10.5 -10 1 -3.5V10l9.5-6.5z"));
      x.restore();
    }
  });
};

/* ---- Text ---- */
const ruler = createCanvas(8, 8).getContext("2d");
const FALLBACK = ", Kn, Hi, Book";
export const width = (text, font, size) => {
  ruler.font = `${size}px ${font}${FALLBACK}`;
  return ruler.measureText(text).width;
};
export const text = (x, words, left, base, { font = "Ui", size = 32, color = C.ink, align = "left", alpha = 1 } = {}) => {
  if (alpha <= 0.002) return;
  x.save();
  x.globalAlpha *= clamp(alpha);
  x.font = `${size}px ${font}${FALLBACK}`;
  x.textAlign = align;
  x.fillStyle = color;
  x.fillText(words, left, base);
  x.restore();
};
/**
 * Words that come up from behind their own line, one after the other. `t` is the time since the
 * first word. `leave` is the time when they go.
 */
export const rise = (x, line, left, base, o) => {
  const { t, font = "Display", size = 90, step = 0.07, took = 0.7, align = "left", leave = 1e9, color = C.ink, colors } = o;
  const parts = line.split(" ");
  const gap = width(" ", font, size);
  const wide = parts.map((p) => width(p, font, size));
  const all = wide.reduce((a, b) => a + b, 0) + gap * (parts.length - 1);
  let go = align === "center" ? left - all / 2 : align === "right" ? left - all : left;
  parts.forEach((word, i) => {
    const up = seg(t, i * step, i * step + took);
    const out = seg(t, leave + i * step * 0.35, leave + i * step * 0.35 + 0.4, E.in);
    if (up > 0 && out < 1) {
      x.save();
      x.beginPath();
      x.rect(go - size * 0.2, base - size * 1.12, wide[i] + size * 0.4, size * 1.52);
      x.clip();
      x.globalAlpha *= clamp(up * 1.6) * (1 - out);
      x.translate(go, base + (1 - up) * size * 1.1 - out * size * 0.7);
      x.rotate((1 - up) * 0.05);
      x.font = `${size}px ${font}${FALLBACK}`;
      x.fillStyle = colors?.[i] ?? color;
      x.fillText(word, 0, 0);
      x.restore();
    }
    go += wide[i] + gap;
  });
  return all;
};
/** Breaks a text into lines of at most `most` px. */
export const wrap = (words, font, size, most) => {
  const lines = [];
  let line = "";
  for (const word of words.split(" ")) {
    const next = line ? `${line} ${word}` : word;
    if (line && width(next, font, size) > most) lines.push(line), (line = word);
    else line = next;
  }
  return [...lines, line];
};

/* ---- Water: the shader of web/lib/water.worker.ts, small and then made larger ---- */
const WW = 384, WH = 216, TABLE = 8192;
const SIN = Float32Array.from({ length: TABLE }, (_, i) => Math.sin((i / TABLE) * Math.PI * 2));
const sin = (a) => SIN[(a * (TABLE / 6.283185307) + 1048576) & (TABLE - 1)];
const small = createCanvas(WW, WH);
const sx = small.getContext("2d");
const wet = sx.createImageData(WW, WH);
export const water = (x, t, { lo = C.lo, mid = C.aqua, hi = C.hi, drops = [], dx = 0, dy = 0, zoom = 1, left = 0, top = 0, w = W, h = H } = {}) => {
  const [l, m, g] = [lo, mid, hi].map(rgb);
  const live = drops.map(([px, py, born]) => [(px / H) * zoom, (py / H) * zoom, t - born]).filter((d) => d[2] > 0 && d[2] < 6);
  const data = wet.data;
  const T = t * 1.5 + 40;
  for (let j = 0, o = 0; j < WH; j++)
    for (let i = 0; i < WW; i++, o += 4) {
      const px = ((i / WH) + dx / H) * zoom, py = ((j / WH) + dy / H) * zoom;
      let ring = 0;
      for (const [ax, ay, gone] of live) {
        const d = Math.sqrt((px - ax) ** 2 + (py - ay) ** 2) - gone * 0.3;
        const near = d < 0 ? -d : d;
        if (near < 0.22) ring += sin(d * 70) * Math.exp(-near * 22 - gone * 0.8);
      }
      let qx = px * 4.2 + ring * 0.22, qy = py * 4.2 + ring * 0.22, net = 0;
      for (let k = 0; k < 3; k++) {
        const ax = sin(qy * 1.4 + T * 0.42 + k * 1.9), ay = sin(qx * 1.2 - T * 0.34 + k * 2.6 + 1.5708);
        qx += 0.62 * ax; qy += 0.62 * ay;
        const s = sin(qx * 0.9 + qy * 0.7 + k);
        const v = 1 - (s < 0 ? -s : s);
        net += v * v * v * v * v * v;
      }
      net /= 3;
      const deep = 0.5 + 0.5 * sin(px * 1.7 - py * 1.3 + T * 0.09);
      let a = clamp((deep * 0.7 + net) / 0.6); a = a * a * (3 - 2 * a);
      let b = clamp((net - 0.16) / 0.69); b = clamp(b * b * (3 - 2 * b) * 0.85 + ring * 0.4);
      for (let c = 0; c < 3; c++) {
        const base = l[c] + (m[c] - l[c]) * a;
        data[o + c] = base + (g[c] - base) * b + ((i * 7 + j * 13 + c * 5) % 11) / 11 - 0.5;
      }
      data[o + 3] = 255;
    }
  sx.putImageData(wet, 0, 0);
  x.save();
  x.imageSmoothingEnabled = true;
  x.imageSmoothingQuality = "high";
  x.drawImage(small, left, top, w, h);
  x.restore();
};
export const NIGHT = { lo: "#0b1716", mid: "#112423", hi: "#24504e" };

/* ---- One living line. A shape is a list of N points. ---- */
export const N = 420;
export const shape = (f) => Array.from({ length: N }, (_, i) => f(i / (N - 1), i));
export const straight = (x0, y0, x1, y1) => shape((u) => [lerp(x0, x1, u), lerp(y0, y1, u)]);
const traced = new Map();
/** The points of an SVG path, moved and scaled. */
export const trace = (d, left = 0, top = 0, scale = 1) => {
  if (!traced.has(d)) {
    const path = new svgPathProperties(d);
    const long = path.getTotalLength();
    traced.set(d, shape((u) => { const p = path.getPointAtLength(u * long); return [p.x, p.y]; }));
  }
  return traced.get(d).map(([a, b]) => [left + a * scale, top + b * scale]);
};
/** From one shape to another. The start of the line goes first and the rest follows, like a string. */
export const morph = (a, b, p, { lag = 0.5, ease = E.swing, swell = 0, from = 0 } = {}) => {
  if (p <= 0) return a;
  if (p >= 1) return b;
  return a.map(([ax, ay], i) => {
    const u = Math.abs(i / (N - 1) - from) / Math.max(from, 1 - from);
    const q = ease(clamp(p * (1 + lag) - lag * u));
    const lift = swell * Math.sin(q * Math.PI);
    return [lerp(ax, b[i][0], q), lerp(ay, b[i][1], q) - lift];
  });
};
export const thread = (x, points, { color = C.aqua, w = 6, glow = 0, head = 1, tail = 0, alpha = 1 } = {}) => {
  const first = Math.floor(clamp(tail) * (N - 1)), last = clamp(head) * (N - 1);
  if (alpha <= 0.002 || last <= first) return points[first];
  const whole = Math.floor(last), rest = last - whole;
  x.save();
  x.globalAlpha *= clamp(alpha);
  x.lineCap = x.lineJoin = "round";
  x.beginPath();
  x.moveTo(...points[first]);
  for (let i = first + 1; i <= whole; i++) x.lineTo(...points[i]);
  let end = points[whole];
  if (rest > 0 && whole < N - 1) {
    end = [lerp(points[whole][0], points[whole + 1][0], rest), lerp(points[whole][1], points[whole + 1][1], rest)];
    x.lineTo(...end);
  }
  if (glow) for (const [k, a] of [[7, 0.05], [4.2, 0.09], [2.3, 0.16]]) {
    x.strokeStyle = fade(color, a * glow);
    x.lineWidth = w * k;
    x.stroke();
  }
  x.strokeStyle = color;
  x.lineWidth = w;
  x.stroke();
  x.restore();
  return end;
};

/* ---- Film finish ---- */
const grain = createCanvas(512, 512);
{
  const g = grain.getContext("2d");
  const d = g.createImageData(512, 512);
  for (let i = 0; i < d.data.length; i += 4) {
    const v = noise(i * 0.137) > 0.5 ? 255 : 0;
    d.data[i] = d.data[i + 1] = d.data[i + 2] = v;
    d.data[i + 3] = noise(i * 0.271 + 5) * 9;
  }
  g.putImageData(d, 0, 0);
}
export const finish = (x, frame, dark = 0) => {
  if (dark > 0) {
    const v = x.createRadialGradient(W / 2, H / 2, H * 0.45, W / 2, H / 2, H * 1.08);
    v.addColorStop(0, "rgba(4,14,14,0)");
    v.addColorStop(1, `rgba(4,14,14,${dark})`);
    x.fillStyle = v;
    x.fillRect(0, 0, W, H);
  }
  const still = Math.floor(frame / 3); // The grain moves at 20 pictures a second.
  const ox = Math.floor(noise(still) * 512), oy = Math.floor(noise(still + 0.5) * 512);
  for (let a = -ox; a < W; a += 512) for (let b = -oy; b < H; b += 512) x.drawImage(grain, a, b);
};

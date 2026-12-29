// Film 1, "One line". The aqua line is the reader. It never leaves the picture for long.
import fs from "node:fs";
import {
  C, E, H, ICON, N, NIGHT, Path2D, W, at, box, clamp, createCanvas, dot, fade, finish, hold, icon, lerp, lift, logo,
  mix, morph, move, noise, rise, seg, shape, straight, text, thread, trace, water, width, wrap,
} from "./lib/kit.mjs";
import * as B from "./lib/book.mjs";

const here = (p) => new URL(p, import.meta.url);
const V = JSON.parse(fs.readFileSync(here("./cues.json"))).one;
const peaks = JSON.parse(fs.readFileSync(here("./audio/answer-peaks.json")));
export const length = V.length;

const SHELF = [
  ["War and Peace", "Leo Tolstoy"], ["Gitanjali", "Rabindranath Tagore"], ["Moby-Dick", "Herman Melville"],
  ["Middlemarch", "George Eliot"], ["Don Quixote", "Miguel de Cervantes"], ["Ulysses", "James Joyce"],
  ["Jane Eyre", "Charlotte Brontë"], ["The Home and the World", "Rabindranath Tagore"],
  ["Great Expectations", "Charles Dickens"], ["Crime and Punishment", "Fyodor Dostoevsky"],
  ["Alice's Adventures in Wonderland", "Lewis Carroll"], ["", ""],
  ["Anna Karenina", "Leo Tolstoy"], ["Dracula", "Bram Stoker"],
];
const LAST = 11;
const BW = 394, BH = 560;

const jacket = (x, title, author, cx, cy, scale, { read = 0.08, glow = 0, caret = 0, tone, shadow = 0.5, ribbon: mark = 1 } = {}) =>
  move(x, cx, cy, scale, 0, () => {
    lift(x, -BW / 2, -BH / 2, BW, BH, 8, shadow, 40, "#020808", 34);
    x.drawImage(B.cover(title, author, tone), -BW / 2, -BH / 2, BW, BH);
    const color = title ? B.ribbonOf(title) : C.aqua;
    if (glow > 0) {
      const g = x.createRadialGradient(BW / 2 - 60, -BH / 2 + 30, 0, BW / 2 - 60, -BH / 2 + 30, 170);
      g.addColorStop(0, fade(C.aqua, 0.55 * glow)); g.addColorStop(1, fade(C.aqua, 0));
      x.fillStyle = g; x.fillRect(BW / 2 - 240, -BH / 2 - 150, 360, 360);
    }
    at(x, mark, () => B.ribbon(x, BW / 2 - 70, -BH / 2 - 8, 25, 26 + BH * read, color));
    if (caret > 0) {
      x.fillStyle = fade("#dcefeb", caret);
      x.fillRect(-BW / 2 + 52, -BH / 2 + 46, 4, 58);
    }
  });

/* ---- 1. The book that you never finished ---- */
const night = (x, t, alpha = 1) => at(x, alpha, () => {
  water(x, t, NIGHT);
  const g = x.createRadialGradient(W / 2, 430, 60, W / 2, 430, 900);
  g.addColorStop(0, "rgba(62,126,122,.42)"); g.addColorStop(1, "rgba(6,16,16,.62)");
  x.fillStyle = g; x.fillRect(0, 0, W, H);
});
const beat = (t) => { const p = (t * 1.12) % 1; return Math.exp(-p * 6) + 0.5 * Math.exp(-(((p - 0.22 + 1) % 1)) * 9); };

const shelf = (x, t) => {
  night(x, t);
  const now = LAST * seg(t, -0.35, 2.55, (p) => 1 - (1 - p) ** 3.1);
  const away = seg(t, 3.95, 4.62, E.in), calm = 1 - seg(t, 4.3, 4.68, E.sine);
  const push = 1 + 0.1 * seg(t, 2.4, 4.7, E.sine);
  SHELF.forEach(([title, author], i) => {
    const d = i - now;
    if (Math.abs(d) > 2.6 || (i === LAST && t > 4.7)) return;
    const near = 1 - Math.min(1, Math.abs(d)) * 0.16;
    const rest = i === LAST ? 0 : seg(t, 2.3, 3.2, E.sine);
    at(x, (1 - 0.62 * rest) * (i === LAST ? 1 : 1 - away), () =>
      jacket(x, title, author, W / 2 + d * 500 + Math.sign(d) * away * 700, 410 + Math.sin(t * 1.3 + i) * 5 * calm, near * (i === LAST ? push : 1), {
        ribbon: i === LAST ? calm : 1,
        glow: i === LAST ? calm * seg(t, 2.4, 2.9) * (0.45 + 0.55 * beat(t)) : 0,
        caret: i === LAST ? calm * seg(t, 2.5, 2.7) * (Math.sin((t - 2.5) * 7) > -0.2 ? 0.95 : 0) : 0,
        tone: title ? undefined : "teal",
      }));
  });
  rise(x, "There’s a book you never finished.", W / 2, 910, { t: t - 0.42, size: 92, step: 0.17, align: "center", color: C.nightInk, leave: 2.35 });
  rise(x, "You just thought of it.", W / 2, 910, { t: t - 3.02, size: 92, step: 0.13, align: "center", color: C.nightInk, leave: 1.08, colors: [, , , , C.aqua] });
};

/* ---- 2. One line ---- */
const key = B.keyBox();
const ZOOM = 4.1;
const eye = { x: key.x + key.w / 2, y: key.y - 6 - B.PAGE.h / 2 };
const camera = (t) => {
  const open = seg(t, 4.7, 6.2, E.swing), dive = seg(t, 6.45, 7.95, E.swing);
  const z0 = (BH / 760) * 1.1;
  const z = z0 * (1.0 / z0) ** open * (ZOOM / 1.0) ** dive * (1 + 0.035 * seg(t, 7.7, 10.6, E.line));
  const fx = lerp(lerp(264.5, 0, open), eye.x, dive), fy = lerp(0, eye.y, dive);
  return { z, x: W / 2 - fx * z, y: lerp(lerp(410, 425, open), 520, dive) - fy * z, dive };
};
// Where the words of the line are on the screen.
const onScreen = (cam, px, py) => [cam.x + px * cam.z, cam.y + (py - B.PAGE.h / 2) * cam.z];
const HARD = "took a watch out of its ";

const knot = (cam, t) => {
  const [x0, y0] = onScreen(cam, key.x, key.y + 5.5);
  const wx = x0 + width(HARD, "Book", B.TYPE.size) * cam.z;
  const ww = width("waistcoat-pocket", "Book", B.TYPE.size) * cam.z;
  const shake = 1 + 0.05 * Math.sin(t * 9);
  return shape((u) => {
    if (u < 0.22) return [lerp(x0, wx, u / 0.22), y0];
    const k = (u - 0.22) / 0.78, a = k * 34, r = Math.min(1, k * 5);
    return [
      wx + ww * 0.5 * r * (1 + 0.86 * Math.sin(a * 0.93 - 1.5)) * shake + 14 * Math.sin(a * 2.7 + t * 2),
      y0 - 26 * r + (46 + 40 * k) * r * Math.sin(a * 1.31 + 0.6) * shake + 10 * Math.cos(a * 3.1 - t * 3),
    ];
  });
};
const reading = (t) => {
  // The eye goes along the line, stops at the hard word, goes back, and tries again.
  if (t < 8.35) return 0.2 * seg(t, 7.75, 8.35, E.sine);
  if (t < 8.75) return lerp(0.2, 0.03, seg(t, 8.4, 8.72, E.sine));
  if (t < 9.15) return lerp(0.03, 0.22, seg(t, 8.75, 9.12, E.sine));
  return lerp(0.22, 1, seg(t, 9.12, 10.5, E.soft));
};
const open = (x, t) => {
  const cam = camera(t);
  if (t < 8) night(x, t); else (x.fillStyle = "#fdfcf8"), x.fillRect(0, 0, W, H);
  const { w, h } = B.PAGE;
  const cover = B.cover("", "", "teal");
  const inside = B.picture("inside", (c) => { c.fillStyle = C.aqua; c.fillRect(0, 0, w, h); }, 1);
  const turnCover = seg(t, 4.7, 6.0, E.swing);
  x.save();
  x.translate(cam.x, cam.y);
  x.scale(cam.z, cam.z);
  x.transform(1, 0.02 * (1 - cam.dive) * turnCover, 0, 1, 0, 0);
  const focus = seg(t, 7.3, 8.1, E.sine);
  if (cam.z < 3) {
    lift(x, -lerp(0, w, turnCover), -h / 2, w * (1 + turnCover), h, 8, 0.6 * (1 - focus), 40, "#020808", 34);
    x.fillStyle = C.teal; x.beginPath(); x.roundRect(-3, -h / 2 - 9, w + 12, h + 18, 8); x.fill();
    if (turnCover > 0.5) { x.beginPath(); x.roundRect(-w - 9, -h / 2 - 9, w + 12, h + 18, 8); x.fill(); }
    for (let i = 3; i > 0; i--) { x.fillStyle = i % 2 ? "#dedacd" : "#fbfaf5"; x.fillRect(0, -h / 2 - 1, w + i * 1.7, h + 2); }
  }
  x.save(); x.translate(0, -h / 2); B.rightPage(x, { other: lerp(1, 0.13, focus), key: 1 }); x.restore();
  const white = B.picture("blank", B.blank), chapter = B.picture("chapter", B.chapterPage);
  const PAGES = 9;
  const turned = Array.from({ length: PAGES }, (_, i) => seg(t, 5.05 + i * 0.085, 5.95 + i * 0.085, E.swing));
  const all = [
    [turnCover, cover, inside, true],
    ...turned.map((p, i) => [p, white, i === PAGES - 1 ? chapter : white, false]),
  ];
  // Leaves on the left lie in the order in which they came, leaves on the right in the other order.
  all.filter(([p]) => p >= 0.5).forEach(([p, a, b, stiff]) => at(x, 1 - 0.8 * focus * (p === 1), () => B.leaf(x, a, b, stiff ? w + 9 : w, stiff ? h + 18 : h, p, { stiff })));
  all.filter(([p]) => p < 0.5).reverse().forEach(([p, a, b, stiff]) => B.leaf(x, a, b, stiff ? w + 9 : w, stiff ? h + 18 : h, p, { stiff }));
  // The ribbon marks this page.
  const drop = seg(t, 5.7, 6.5, E.out);
  if (t > 4.7) {
    const s = turnCover < 0.4 ? 0.1 : 0.1 + 0.16 * drop;
    at(x, 1 - focus, () => B.ribbon(x, w - 92, -h / 2 - 14, 33, h * s, C.aqua));
  }
  x.restore();
  // The hard word trembles.
  if (t > 9.1) {
    const [wx, wy] = onScreen(cam, key.x + width(HARD, "Book", B.TYPE.size), key.y);
    const size = B.TYPE.size * cam.z, a = seg(t, 9.1, 10.2, E.sine);
    x.fillStyle = "#fdfcf8";
    x.fillRect(wx - 6, wy - size * 0.86, width("waistcoat-pocket,", "Book", size) + 14, size * 1.2);
    let go = wx;
    [..."waistcoat-pocket"].forEach((c, i) => {
      move(x, go, wy, 1, 0, () => {
        x.translate(a * 7 * Math.sin(t * 17 + i * 2.1), a * 9 * Math.cos(t * 13 + i * 1.7));
        x.rotate(a * 0.13 * Math.sin(t * 11 + i));
        text(x, c, 0, 0, { font: "Book", size, color: mix(C.ink, C.brick, a * 0.9) });
      });
      go += width(c, "Book", size);
    });
  }
  if (t > 7.7) thread(x, knot(cam, t), { color: C.thread, w: 7, head: reading(t), glow: 0.5 });
  rise(x, "Maybe it wasn’t the book.", W / 2, 958, { t: t - V.b1, size: 92, step: 0.12, align: "center", color: C.nightInk, leave: 1.2 });
  const quiet = seg(t, 7.7, 8.2, E.sine);
  const band = x.createLinearGradient(0, 700, 0, 860);
  band.addColorStop(0, fade("#fdfcf8", 0)); band.addColorStop(1, fade("#fdfcf8", quiet));
  x.fillStyle = band; x.fillRect(0, 700, W, H - 700);
  rise(x, "Maybe it was one line.", W / 2, 930, { t: t - V.b2, size: 92, step: 0.13, align: "center", leave: 2.2 });
};

/* ---- 3. Two languages, one surface ---- */
const LINE = 560;
const PAIRS = [["rabbit", "ಮೊಲ", 470], ["watch", "ಗಡಿಯಾರ", 960], ["pocket", "ಜೇಬು", 1450]];
const pluck = (t, from, strength = 60) => (u) => {
  const s = t - from;
  if (s < 0) return 0;
  return strength * Math.exp(-s * 2.6) * Math.sin(u * Math.PI * 3) * Math.cos(s * 26) + 3 * Math.sin(u * 14 + t * 1.7) * clamp(s);
};
/** A picture seen in moving water: each row is a little to the side. */
const sprites = new Map();
const inWater = (x, name, draw, cx, top, w, h, wave, t, alpha) => {
  if (alpha <= 0.01) return;
  if (!sprites.has(name)) {
    const c = createCanvas(w, h);
    draw(c.getContext("2d"));
    sprites.set(name, c);
  }
  at(x, alpha, () => {
    for (let r = 0; r < h; r += 3)
      x.drawImage(sprites.get(name), 0, r, w, 3, cx - w / 2 + wave * Math.sin(r * 0.075 + t * 5) + wave * 0.5 * Math.sin(r * 0.19 - t * 7), top + r, w, 3.4);
  });
};
const surface = (x, t, level, drops, edge) => {
  // Water below a waved edge.
  x.save();
  x.beginPath();
  x.moveTo(0, H);
  for (let i = 0; i <= 48; i++) x.lineTo((i / 48) * W, level + (edge ? edge(i / 48) : 9 * Math.sin(i * 0.42 + t * 2.1) + 5 * Math.sin(i * 0.9 - t * 3)));
  x.lineTo(W, H);
  x.closePath();
  x.clip();
  if (typeof drops === "function") drops(); else water(x, t, { drops });
  x.restore();
};
const twoLanguages = (x, t) => {
  x.fillStyle = mix("#fdfcf8", C.paper, seg(t, 10.55, 11.4)); x.fillRect(0, 0, W, H);
  const cam = camera(10.55);
  const gone = 1 - seg(t, 10.55, 10.95, E.sine);
  at(x, gone, () => { x.translate(cam.x, cam.y); x.scale(cam.z, cam.z); x.translate(0, -B.PAGE.h / 2); B.rightPage(x, { other: 0.13, key: 0 }); });
  if (gone > 0) at(x, gone, () => {
    const band = x.createLinearGradient(0, 700, 0, 860);
    band.addColorStop(0, fade("#fdfcf8", 0)); band.addColorStop(1, "#fdfcf8");
    x.fillStyle = band; x.fillRect(0, 700, W, H - 700);
    const [lx, ly] = onScreen(cam, key.x, key.y), o = { font: "Book", size: B.TYPE.size * cam.z };
    const w = (s) => width(s, "Book", o.size);
    text(x, "took a", lx, ly, o);
    text(x, "out of its", lx + w("took a watch "), ly, o);
    text(x, "waistcoat-", lx + w("took a watch out of its "), ly, { ...o, color: C.brick });
  });
  const drops = PAIRS.map(([, , px], i) => [px, LINE + 130, V.c2 - 0.1 + i * 0.2]);
  const up = seg(t, 10.75, 11.6, E.swing), full = seg(t, 15.6, 16.56, E.swing);
  const level = lerp(lerp(H + 40, LINE, up), -60, full);
  surface(x, t, level, drops, (u) => pluck(t, 10.95, 80)(u) + (level - LINE) * 0.02 * Math.sin(u * 17 + t * 5));
  // Words of the line fly to their place on the surface.
  const size = 132;
  const [kx, ky] = onScreen(cam, key.x, key.y);
  const s0 = B.TYPE.size * cam.z;
  const starts = { watch: kx + width("took a ", "Book", s0), pocket: kx + width("took a watch out of its waistcoat-", "Book", s0) };
  const leaveUp = seg(t, 15.55, 16.05, E.in);
  PAIRS.forEach(([en, kn, px], i) => {
    const w = width(en, "Display", size);
    const go = seg(t, 10.6 + i * 0.12, 11.5 + i * 0.12, E.swing);
    const from = starts[en];
    const left = from === undefined ? px - w / 2 : lerp(from, px - w / 2, go);
    const base = from === undefined ? LINE - 26 + (1 - go) * 90 : lerp(ky, LINE - 26, go) - Math.sin(go * Math.PI) * 60;
    at(x, (from === undefined ? go : 1) * (1 - leaveUp), () => {
      const s = lerp(from === undefined ? size : s0, size, go);
      if (from !== undefined && go < 0.35) text(x, en, left, base - leaveUp * 60, { font: "Book", size: s, alpha: 1 - go / 0.35, color: en === "pocket" ? mix(C.brick, C.ink, clamp(go / 0.35)) : C.ink });
      text(x, en, left, base - leaveUp * 60, { font: "Display", size: s, alpha: from === undefined ? 1 : clamp(go / 0.35) });
    });
    const turn = seg(t, V.c2 + 0.1 + i * 0.2, V.c2 + 0.75 + i * 0.2, E.sine);
    const wave = 3 + 26 * Math.sin(Math.PI * seg(t, V.c2 - 0.05 + i * 0.2, V.c2 + 1.15 + i * 0.2, E.soft));
    const sink = 1 - seg(t, 15.6, 16.2, E.sine);
    inWater(x, en, (c) => { c.translate(280, 0); c.scale(1, -1); text(c, en, 0, -28, { font: "Display", size, align: "center" }); }, px, LINE + 8, 560, 170, wave, t, 0.42 * go * (1 - turn) * sink);
    inWater(x, kn, (c) => text(c, kn, 280, 128, { font: "Kn", size: 122, align: "center" }), px, LINE + 22, 560, 200, wave * 0.8, t + 1, turn * sink);
  });
  rise(x, "You read it in English.", W / 2, 236, { t: t - V.c1, size: 70, step: 0.12, align: "center", color: C.soft, leave: 4.5 });
  rise(x, "But you think in Kannada.", W / 2, 930, { t: t - V.c2, size: 70, step: 0.13, align: "center", color: C.ink, leave: 2.6 });
  const flat = shape((u) => [lerp(-30, W + 30, u), LINE + pluck(t, 10.95, 80)(u)]);
  const p = seg(t, 10.45, 11.05, E.line);
  const color = mix(C.thread, C.teal, seg(t, 15.7, 16.5));
  thread(x, morph(knot(cam, t), flat, p, { lag: 0.35, from: 0.5 }), { color, w: lerp(lerp(7, 6, p), 8, full), glow: 0.5 * (1 - full) });
};

/* ---- 4. Ask, and the answer ---- */
const speech = (u, t) => {
  const e = Math.max(0, Math.sin(t * 9.1) * 0.5 + Math.sin(t * 5.3 + 1) * 0.4 + 0.5) * (0.75 + 0.25 * Math.sin(t * 31));
  const shape = Math.sin(u * Math.PI) ** 2.2;
  return shape * e * (Math.sin(u * 60 + t * 22) * 70 + Math.sin(u * 127 - t * 31) * 58 + Math.sin(u * 211 + t * 17) * 34);
};
const WATCH = { x: 790, y: 650, r: 146 };
const ring = (t, r = WATCH.r) => shape((u) => {
  const a = -Math.PI / 2 + u * Math.PI * 2;
  return [WATCH.x + r * Math.cos(a), WATCH.y + r * Math.sin(a)];
});
// A rabbit in one line: neck, chest, foot, tail, back, ears, nose.
const smooth = (points) => {
  let d = `M${points[0]}`;
  for (let i = 0; i < points.length - 1; i++) {
    const [a, b, c, e] = [points[i - 1] ?? points[i], points[i], points[i + 1], points[i + 2] ?? points[i + 1]];
    d += `C${b[0] + (c[0] - a[0]) / 6} ${b[1] + (c[1] - a[1]) / 6} ${c[0] - (e[0] - b[0]) / 6} ${c[1] - (e[1] - b[1]) / 6} ${c[0]} ${c[1]}`;
  }
  return d;
};
const RABBIT = smooth([
  [330, 282], [306, 300], [280, 318], [262, 352], [281, 398], [284, 452], [262, 508], [268, 548], [318, 566], [330, 584], [300, 594], [220, 596], [158, 594],
  [140, 560], [118, 548], [92, 560], [72, 538], [78, 508], [104, 500], [120, 512], [112, 460], [122, 390], [150, 322], [168, 282], [150, 246], [150, 200], [172, 162],
  [150, 110], [140, 50], [152, 8], [176, 20], [196, 80], [206, 146], [216, 146], [214, 84], [226, 22], [250, 2], [264, 34], [258, 100], [244, 156],
  [276, 182], [306, 212], [314, 230], [300, 246], [262, 262], [236, 268],
]);
const ARM = smooth([[218, 322], [244, 352], [286, 340], [330, 296], [360, 268], [382, 268], [380, 288], [352, 304], [318, 336]]);
const VEST = smooth([[176, 296], [206, 330], [226, 384], [232, 440], [222, 486]]);
const CHAIN = (sway) => shape((u) => {
  const a = [150 + 378 * 1.177, 214 + 274 * 1.06], b = [WATCH.x + sway, WATCH.y - WATCH.r - 34];
  return [lerp(a[0], b[0], u), lerp(a[1], b[1], u) + Math.sin(u * Math.PI) * 34];
});
const SPOKEN = [
  ["ಮೊಲ", 0.06], ["ತನ್ನ", 0.39], ["ಸೊಂಟದ", 0.64], ["ಜೇಬಿನಿಂದ", 1.2], ["ಒಂದು", 1.95], ["ಗಡಿಯಾರವನ್ನು", 2.3], ["ತೆಗೆಯಿತು.", 3.3],
  ["ಆ", 4.14], ["ಗಡಿಯಾರವನ್ನು", 4.32], ["ನೋಡಿ", 5.25], ["ಆಲಿಸ್", 5.78], ["ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.", 6.32], ["", 7.72],
];
const CARD = { x: 1030, y: 210, w: 760, h: 560 };
const lines = (() => {
  const size = 43, out = [];
  let left = 0, row = 0;
  SPOKEN.slice(0, -1).forEach(([word, from], i) => {
    const w = width(word, "Kn", size);
    if (left + w > CARD.w - 110) (left = 0), row++;
    out.push({ word, from, to: SPOKEN[i + 1][1], left, row, w });
    left += w + 15;
  });
  return out;
})();
const card = (x, t, dx = 0) => {
  const s = t - V.answer;
  const inn = seg(t, V.answer - 0.35, V.answer + 0.45, E.out);
  if (inn <= 0) return;
  at(x, inn, () => {
    x.translate(CARD.x + dx, CARD.y + (1 - inn) * 70);
    lift(x, 0, 0, CARD.w, CARD.h, 20, 0.34, 36);
    box(x, 0, 0, CARD.w, CARD.h, 20, C.leaf);
    logo(x, 72, 66, 25, C.teal, C.aqua);
    text(x, "Mitro", 98, 76, { font: "DisplayM", size: 33 });
    text(x, "answers in Kannada", CARD.w - 54, 74, { size: 23, color: C.soft, align: "right" });
    for (const { word, from, to, left, row, w } of lines) {
      const on = seg(s, from - 0.06, from + 0.1, E.soft), off = seg(s, to, to + 0.35, E.sine);
      const base = 168 + row * 70;
      if (on * (1 - off) > 0) box(x, 55 + left - 6, base - 45, w + 12, 62, 7, fade(C.mark, on * (1 - off)));
      text(x, word, 55 + left, base, { font: "Kn", size: 43, color: mix("#a9bab6", C.voice, on) });
    }
    const y = 482, r = 40;
    dot(x, 54 + r, y, r, C.aqua);
    const playing = s > 0 && s < 7.8;
    icon(x, playing ? ICON.pause : ICON.play, 54 + r, y, 32, C.ink, playing ? 3 : 1.6, !playing);
    peaks.bars.forEach((p, i) => {
      const u = i / peaks.bars.length, past = s / 7.84 > u;
      const h = 6 + p * 66 * (past ? 1 : 0.55);
      box(x, 158 + u * 548, y - h / 2, 6, h, 3, past ? C.voice : "#b9cfcb");
    });
  });
};
const ask = (x, t) => {
  const drops = [[W / 2, 850, 17.35], [WATCH.x, WATCH.y, 21.45], [1300, 300, 25.6], [400, 800, 27.5]];
  water(x, t, { drops, dy: (t - 16.6) * 6 });
  rise(x, "So, ask.", W / 2 - 24, 352, { t: t - 16.6, size: 128, step: 0.2, align: "right", leave: 1.45 });
  rise(x, "Out loud.", W / 2 + 24, 352, { t: t - V.d1 - 0.72, size: 128, step: 0.16, leave: 0.76 });
  // The button of the microphone.
  const mic = seg(t, 16.8, 17.4, E.back) * (1 - seg(t, 20.2, 20.6, E.in));
  if (mic > 0) {
    const press = Math.sin(Math.PI * seg(t, 17.25, 17.5, E.sine));
    move(x, W / 2, 860, mic * (1 - 0.12 * press), 0, () => {
      const talk = seg(t, 17.5, 17.8) * (1 - seg(t, 20.0, 20.3));
      for (let i = 0; i < 3; i++) { const p = (t * 0.8 + i / 3) % 1; dot(x, 0, 0, 62 + p * 80, null, fade(C.teal, 0.4 * (1 - p) * talk), 3); }
      dot(x, 0, 0, 62, C.teal);
      icon(x, ICON.mic, 0, 0, 52, "#fff", 1.7);
    });
  }
  const q = "ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?";
  rise(x, q, W / 2, 330, { t: t - 18.05, font: "Kn", size: 94, step: 0.33, took: 0.6, align: "center", leave: 2.05 });
  rise(x, "“What did the rabbit take out of its pocket?”", W / 2, 420, { t: t - 18.9, font: "Ui", size: 40, step: 0.05, align: "center", leave: 1.25 });
  // The voice, then the thought, then the watch.
  const talk = seg(t, 17.7, 18.1) * (1 - seg(t, 20.0, 20.45, E.sine));
  const voice = shape((u) => [lerp(-30, W + 30, u), LINE + talk * speech(u, t) + 12 * Math.sin(u * 9 - t * 4) * seg(t, 17, 18) + 3 * Math.sin(u * 14 + t * 1.7)]);
  const curl = seg(t, 20.25, 21.35, E.line);
  const spin = t < 21.5 ? 1 : 0;
  const round = ring(t, WATCH.r * (1 + 0.06 * Math.sin(t * 6) * (1 - seg(t, 21.3, 21.6))));
  const quiet = 1 - seg(t, 29.1, 29.58, E.in);
  const tick = t - V.answer;
  const sway = Math.sin(tick * 2.2) * 9 * Math.exp(-tick * 0.16) * (tick > 0);
  if (t < 30) at(x, quiet, () => {
    x.save();
    if (t > V.answer) x.translate(sway, 0);
    const face = seg(t, 21.45, 21.9, E.soft);
    dot(x, WATCH.x, WATCH.y, WATCH.r, fade("#fdfcf8", 0.94 * face));
    thread(x, morph(voice, round, curl, { lag: 0.6, from: 0.5 }), { color: C.teal, w: 8 });
    if (spin && t > 21.0) thread(x, round, { color: C.leaf, w: 8, tail: ((t * 1.4) % 1) * 0.8, head: ((t * 1.4) % 1) * 0.8 + 0.2, alpha: seg(t, 21, 21.2) });
    // The face of the watch.
    const parts = seg(t, 21.6, 22.3, E.back);
    if (parts > 0) {
      for (let i = 0; i < 12; i++) {
        const a = (i / 12) * Math.PI * 2, r0 = WATCH.r - 18, r1 = WATCH.r - (i % 3 ? 28 : 40);
        const show = seg(t, 21.6 + i * 0.035, 21.9 + i * 0.035);
        x.strokeStyle = fade(C.teal, show); x.lineWidth = i % 3 ? 4 : 7; x.lineCap = "round";
        x.beginPath(); x.moveTo(WATCH.x + r0 * Math.cos(a), WATCH.y + r0 * Math.sin(a)); x.lineTo(WATCH.x + r1 * Math.cos(a), WATCH.y + r1 * Math.sin(a)); x.stroke();
      }
      const hand = (angle, long, w, c) => { x.strokeStyle = c; x.lineWidth = w; x.lineCap = "round"; x.beginPath(); x.moveTo(WATCH.x, WATCH.y); x.lineTo(WATCH.x + long * parts * Math.sin(angle), WATCH.y - long * parts * Math.cos(angle)); x.stroke(); };
      const run = tick * 1.2 + 7 * seg(t, 21.6, 23.2, E.out);
      hand(run / 12 + 5.1, 62, 9, C.teal); hand(run + 0.4, 92, 6, C.teal);
      hand(Math.floor(tick * 2) * 0.5236 / 1 + 0.5236 * seg((tick * 2) % 1, 0, 0.3, E.back), 100, 2.5, C.brick);
      dot(x, WATCH.x, WATCH.y, 9, C.teal);
      box(x, WATCH.x - 13, WATCH.y - WATCH.r - 24, 26, 20, 5, C.teal);
      dot(x, WATCH.x, WATCH.y - WATCH.r - 34, 13 * parts, null, C.teal, 6);
    }
    x.restore();
    const pull = 1 - seg(t, 21.95, 22.7, E.swing);
    thread(x, CHAIN(sway), { color: C.teal, w: 6, tail: pull });
    const [rx, ry, rs] = [150, 214, 1.06];
    x.save(); x.translate(rx, ry); x.scale(rs * 1.11, rs);
    const draw = (d, a, b, w = 7) => thread(x, trace(d), { color: C.teal, w, head: seg(t, a, b, E.sine) });
    draw(ARM, 22.6, 23.1); draw(RABBIT, 22.9, 25.3); draw(VEST, 25.0, 25.6, 5);
    const more = seg(t, 25.2, 25.7, E.back);
    dot(x, 262, 208, 7.5 * more * (Math.sin(t * 1.9) > 0.985 ? 0.2 : 1), C.teal);
    x.strokeStyle = fade(C.teal, more * 0.8); x.lineWidth = 3.4; x.lineCap = "round";
    for (const [a, b, c, d] of [[292, 236, 336, 226], [292, 241, 338, 243], [290, 246, 330, 260]]) { x.beginPath(); x.moveTo(a, b); x.lineTo(lerp(a, c, more), lerp(b, d, more)); x.stroke(); }
    for (let i = 0; i < 3; i++) dot(x, 252 - i * 1.5, 388 + i * 38, 5 * seg(t, 25.4 + i * 0.1, 25.8 + i * 0.1, E.back), C.teal);
    x.restore();
  });
  card(x, t);
  const sub = { font: "Display", size: 50, step: 0.1, align: "center" };
  rise(x, "The rabbit took a watch out of its waistcoat pocket.", W / 2, 948, { ...sub, t: t - V.answer - 0.5, leave: 3.45 });
  rise(x, "Alice looked at the watch, astonished.", W / 2, 948, { ...sub, t: t - V.answer - 4.2, leave: 3.3 });
};

/* ---- 5. The words that it came from ---- */
const PG = { x: 96, y: 64, s: 1.6 };
const source = (x, t) => {
  water(x, t, { drops: [[1300, 300, 25.6], [400, 800, 27.5], [500, 420, 32.8]], dy: (t - 16.6) * 6 });
  const inn = seg(t, 29.6, 30.7, E.out);
  const out = seg(t, 34.25, 34.95, E.in);
  const mark = seg(t, 32.65, 33.5, E.swing);
  at(x, inn, () => move(x, PG.x - (1 - inn) * 260 - out * 1150, PG.y, PG.s, -(1 - inn) * 0.09 - out * 0.12, () => {
    lift(x, 0, 0, B.PAGE.w, B.PAGE.h, 6, 0.4, 36);
    x.save(); x.beginPath(); x.roundRect(0, 0, B.PAGE.w, B.PAGE.h, 5); x.clip();
    B.rightPage(x, { other: lerp(1, 0.3, seg(t, 32.2, 33.2, E.sine)), mark });
    x.restore();
  }));
  at(x, 1 - seg(t, 34.4, 34.95, E.sine), () => {
    x.translate(out * 260, 0);
    card(x, t);
    rise(x, "That’s Mitro’s real voice.", CARD.x + CARD.w / 2, 882, { t: t - V.e1, size: 54, step: 0.1, align: "center", leave: 1.95 });
    rise(x, "The words it came from.", CARD.x + CARD.w / 2, 882, { t: t - V.e2 - 0.25, size: 54, step: 0.13, align: "center" });
    // From the watch in the answer to the watch in the book.
    const w = lines[5];
    const a = [CARD.x + 55 + w.left, CARD.y + 178 + w.row * 70];
    const kx = PG.x + (key.x - 2) * PG.s, ky = PG.y + (key.y + 7) * PG.s, kw = (key.w + 4) * PG.s;
    const path = shape((u) => {
      if (u < 0.18) return [a[0] + w.w * (1 - u / 0.18), a[1]];
      if (u < 0.72) {
        const p = (u - 0.18) / 0.54, q = 1 - p;
        const [c1, c2] = [[a[0] - 210, a[1] + 150], [kx + kw + 210, ky - 60]];
        return [0, 1].map((k) => q ** 3 * a[k] + 3 * q * q * p * c1[k] + 3 * q * p * p * c2[k] + p ** 3 * [kx + kw, ky][k]);
      }
      return [lerp(kx + kw, kx, (u - 0.72) / 0.28), ky];
    });
    thread(x, path, { color: C.voice, w: 5, head: seg(t, 31.85, 33.4, E.swing) });
  });
};

/* ---- 6. As far as you have read ---- */
const BARS = 34, STOP = 11, GAP = 74;
const barX = (i) => 190 + i * GAP;
const barTop = (i) => 470 + Math.abs(Math.sin(i * 1.7)) * 34;
const FLOOR = 850;
const RIBBON = barX(STOP) - 32;
const pages = (x, t) => {
  x.fillStyle = C.paper; x.fillRect(0, 0, W, H);
  const pour = seg(t, 35.0, 35.9, E.swing);
  // The light runs to the ribbon and no further.
  const run = seg(t, V.f2 + 0.1, V.f2 + 2.35, E.sine);
  const light = lerp(barX(0) - 60, RIBBON, run);
  const hit = t - (V.f2 + 2.35);
  const pan = 150 * seg(t, V.f2 + 0.2, V.f2 + 2.6, E.sine) + (hit > 0 ? -26 * Math.exp(-hit * 4) * Math.sin(hit * 15) : 0);
  const fold = seg(t, 43.5, 44.38, E.in);
  x.save(); x.translate(-pan * (1 - fold), 0);
  for (let i = 0; i < BARS; i++) {
    const up = seg(t, 35.2 + i * 0.03, 35.95 + i * 0.03, E.back);
    if (up <= 0) continue;
    const seen = i < STOP ? seg(light, barX(i) - 40, barX(i) + 30, E.sine) : 0;
    const left = lerp(barX(i), W / 2 - BW / 2 + 30 + i * 10, fold), w = lerp(46, 9, fold);
    const top = lerp(FLOOR - (FLOOR - barTop(i)) * up, 420, fold), bottom = lerp(FLOOR, 420 + BH - 30, fold);
    x.globalAlpha = i > STOP ? lerp(clamp(1.15 - (i - STOP) * 0.055), 1, fold) : 1;
    box(x, left, top, w, bottom - top, 6, seen > 0 ? mix(C.paper, C.aqua, seen) : C.paper, seen > 0.9 ? null : mix("#9fb0ac", C.aqua, seen), 2.5);
    if (w > 30) for (let l = 0; l < 7 && top + 34 + l * 38 < bottom - 12; l++) { x.fillStyle = fade(i < STOP ? C.teal : C.field, 0.24 * up); x.fillRect(left + 10, top + 34 + l * 38, w - 20 - (l % 3) * 5, 4); }
  }
  x.globalAlpha = 1;
  // The ribbon comes down like a curtain.
  const drop = seg(t, 36.1, 36.9, E.back) * (1 - fold);
  if (drop > 0) B.ribbon(x, RIBBON - 4, 330, 34, 580 * drop, C.teal);
  if (t > V.f2 - 0.2 && fold < 0.2) {
    const shake = hit > 0 ? 34 * Math.exp(-hit * 3.4) * Math.cos(hit * 34) : 0;
    const beam = shape((u) => [lerp(-60 + pan, light, u), 430 + 4 * Math.sin(u * 20 - t * 8) + shake * Math.sin(u * Math.PI * 2.5) * u]);
    thread(x, beam, { color: C.thread, w: 7, glow: 0.6, alpha: 1 - fold * 5 });
    const glow = 1 - seg(t, V.f2 + 3.4, V.f2 + 4.4, E.sine);
    const g = x.createRadialGradient(light, 430, 0, light, 430, 150);
    g.addColorStop(0, fade(C.aqua, 0.75 * glow)); g.addColorStop(1, fade(C.aqua, 0));
    x.fillStyle = g; x.fillRect(light - 150, 280, 300, 300);
    dot(x, light, 430, 13, "#fff", C.thread, 5);
  }
  x.restore();
  if (pour < 1) surface(x, t, lerp(-40, H + 60, pour), () => water(x, t, { dy: (t - 16.6) * 6 }));
  const bye = 1 - seg(t, 43.4, 43.9, E.sine);
  at(x, bye, () => {
    const under = { size: 30, align: "center", alpha: seg(t, 36.9, 37.5) };
    text(x, "Pages you have read", (barX(0) + RIBBON) / 2 - pan, 918, { ...under, color: C.voice });
    text(x, "Pages you have not", RIBBON - pan + 440, 918, { ...under, color: C.soft });
    text(x, "You ask", 190, 118, { size: 27, color: C.soft, alpha: seg(t, 35.6, 36.1) });
    rise(x, "“What happens to Alice at the end?”", 190, 190, { t: t - V.f1 - 0.15, size: 68, step: 0.09 });
    const s = t - (V.f2 + 2.55);
    text(x, "Mitro", RIBBON - 150 + 70, 296, { size: 27, color: C.soft, alpha: seg(s, 0, 0.4) });
    rise(x, "That part is ahead of where you are,", RIBBON - 80, 352, { t: s, font: "Book", size: 43, step: 0.05, color: C.voice });
    rise(x, "so I will not tell you. Read on to find out.", RIBBON - 80, 408, { t: s - 0.35, font: "Book", size: 43, step: 0.05, color: C.voice });
  });
};

/* ---- 7. Life, and the way back ---- */
const CHIPS = [
  ["Meetings", 800, 905, -0.05], ["Exams", 1110, 900, 0.06], ["Traffic", 960, 830, 0.03], ["A wedding", 740, 818, 0.1], ["Bills", 1180, 812, -0.09],
  ["One more episode", 965, 742, -0.04], ["Laundry", 1190, 722, 0.08], ["Cricket", 760, 730, -0.08], ["“Tomorrow”", 1010, 652, 0.05], ["More meetings", 860, 566, -0.06], ["Someday", 1090, 562, 0.07],
];
const DAYS = 7;
const busy = (x, t) => {
  // Days and nights go by.
  const s = t - 44.6;
  const cycle = clamp(s / 3.1) * DAYS;
  const dark = s < 0 ? 0 : (0.5 - 0.5 * Math.cos(cycle * Math.PI * 2)) * seg(s, 0, 0.3) * (1 - seg(t, 47.7, 48.3));
  x.fillStyle = mix(C.paper, "#8fb3ae", dark); x.fillRect(0, 0, W, H);
  if (s > 0 && t < 48.4) {
    const p = (cycle % 1), a = Math.PI * (1 + p);
    dot(x, W / 2 + 1050 * Math.cos(a), 900 + 760 * Math.sin(a), 46, mix("#e3bd77", "#f7f8f5", dark), null);
  }
  const wave = seg(t, 47.55, 48.9, E.swing);
  const level = lerp(H + 60, -80, wave);
    rise(x, "Then, life gets busy.", W / 2, 196, { t: t - V.g1, size: 92, step: 0.16, align: "center", leave: 3.1 });
  const book = seg(t, 44.35, 44.72, E.sine);
  const float = seg(t, 48.0, 49.5, E.swing);
  const bx = lerp(W / 2, 430, float), by = lerp(685, 520 + Math.sin(t * 1.1) * 9, float);
  if (level < H) surface(x, t, level, [[430, 520, 48.6], [430, 640, 52.0], [900, 900, 55]]);
  // The cover closes over the pages that have just come together.
  if (book < 1) for (let i = 0; i < BARS; i++) box(x, W / 2 - BW / 2 + 30 + i * 10, 420, 9, BH - 30, 6, i < STOP ? C.aqua : C.paper, i < STOP ? null : "#9fb0ac", 2.5);
  if (book > 0) move(x, bx, by, lerp(0.98, 1.06, float) * (1 + 0.035 * Math.sin(Math.PI * seg(t, 44.62, 44.95, E.sine))), Math.sin(t * 0.9) * 0.014 * float, () => {
    x.translate(-BW / 2, 0);
    x.transform(book, -0.1 * Math.sin(Math.PI * book), 0, 1, 0, 0);
    x.translate(BW / 2, 0);
    jacket(x, "Alice's Adventures in Wonderland", "Lewis Carroll", 0, 0, 1, { read: 0.1, shadow: 0.4 * book });
  });
  CHIPS.forEach(([word, cx, cy, tilt], i) => {
    const fall = seg(t, 44.95 + i * 0.2, 45.4 + i * 0.2, (p) => (p < 0.7 ? (p / 0.7) ** 2 : 1 - 0.09 * Math.sin(((p - 0.7) / 0.3) * Math.PI)));
    if (fall <= 0) return;
    const wash = seg(t, 47.75 + (900 - cy) / 1400 + i * 0.02, 48.9 + (900 - cy) / 1400, E.in);
    if (wash >= 1) return;
    const w = width(word, "UiM", 42) + 76;
    move(x, cx + wash * (cx > W / 2 ? 1100 : 600) + wash * 500, lerp(-120, cy, fall) - Math.sin(wash * 3) * 160, 1, tilt + wash * (i % 2 ? 2 : -2), () => {
      lift(x, -w / 2, -43, w, 86, 18, 0.25, 14);
      box(x, -w / 2, -43, w, 86, 18, [C.leaf, C.sand, C.wash, "#e9dcc4"][i % 4]);
      text(x, word, 0, 14, { font: "UiM", size: 42, align: "center" });
    });
  });
  // Thirty seconds.
  const bye = 1 - seg(t, 57.5, 58.0, E.sine);
  at(x, bye, () => {
    rise(x, "Thirty seconds", 800, 212, { t: t - V.g2 - 0.7, size: 104, step: 0.16 });
    rise(x, "to catch you up.", 800, 318, { t: t - V.g2 - 1.05, size: 104, step: 0.12 });
    const inn = seg(t, 50.0, 50.6, E.back);
    if (inn > 0) {
      move(x, 846, 430, inn, 0, () => { dot(x, 0, 0, 46, C.teal); icon(x, ICON.pause, 0, 0, 38, "#fff", 3); });
      const p = seg(t, 50.4, 57.0, E.line);
      const talk = (u) => 24 * Math.sin(u * 160 + t * 3) * (0.35 + 0.65 * Math.abs(Math.sin(u * 23 + 1) * Math.sin(u * 9)));
      const line = shape((u) => [lerp(930, 1640, u), 430 + (u < p ? talk(u) : 0)]);
      thread(x, line, { color: fade(C.teal, 0.28), w: 5, alpha: inn });
      const end = thread(x, line, { color: C.teal, w: 6, head: p, alpha: inn });
      if (end) dot(x, end[0], 430, 10, C.teal);
      text(x, `0:${String(Math.round(p * 30)).padStart(2, "0")}`, 1672, 442, { font: "UiM", size: 34, alpha: inn });
    }
    const row = (when, label, lines, y, mark) => {
      const s = t - when;
      if (s < 0) return;
      text(x, label, 800, y, { size: 26, color: C.voice, alpha: seg(s, 0, 0.4) });
      lines.forEach((l, i) => {
        if (mark) box(x, 794, y + 21 + i * 58, (width(l, "Book", 42) + 14) * seg(s, 0.35 + i * 0.35, 0.95 + i * 0.35, E.swing), 54, 5, "#e3f6f4");
        rise(x, l, 800, y + 60 + i * 58, { t: s - 0.08 - i * 0.18, font: "Book", size: 42, step: 0.035 });
      });
    };
    row(V.g3, "Where you stopped", ["You stopped in the chapter “The Pool of Tears”."], 546);
    row(V.g4, "What happened there", ["Alice cries until there is a pool around her."], 684);
    row(V.g5, "What you said yourself", ["“I argue with myself like Alice does,", "most of all before a big meeting.”"], 822, true);
    text(x, "An example reader. Their history is scripted.", 800, 1024, { size: 27, color: C.teal, alpha: 0.9 * seg(t, 55.6, 56.2) });
  });
};

/* ---- 8. Ten minutes ---- */
const ten = (x, t) => {
  const pour = seg(t, 57.6, 58.5, E.swing);
  const cover = seg(t, 63.7, 64.5, E.swing);
  x.save();
  x.fillStyle = C.paper; x.fillRect(0, 0, W, H);
  const cx = 1330, cy = 520, r = 215;
  rise(x, "Only ten minutes today?", 180, 232, { t: t - V.g6, size: 88, step: 0.13 });
  // The page, and the way that ten minutes go.
  const left = 180, top = 330, step = 40, rows = 22;
  const scroll = 150 * seg(t, V.g7 - 0.5, V.g7 + 1.6, E.sine);
  const goal = 11, at0 = 1;
  const walk = seg(t, V.g7 - 0.55, V.g7 + 0.75, E.swing);
  x.save(); x.beginPath(); x.rect(0, 290, 1050, H); x.clip();
  x.translate(0, -scroll * 0.4);
  const long = [760, 720, 744, 700, 410, 0, 750, 716, 738, 752, 706, 380, 0, 744, 722, 760, 690, 736, 0, 748, 730, 700];
  for (let i = 0; i < rows; i++) {
    if (!long[i]) continue;
    const show = seg(t, 58.0 + i * 0.03, 58.6 + i * 0.03);
    const inside = i >= at0 && i <= goal ? seg(walk, (i - at0) / (goal - at0) - 0.04, (i - at0) / (goal - at0) + 0.05, E.sine) : 0;
    box(x, left + 44, top + i * step, long[i] * show, 15, 7, mix(i > goal ? "#dfe5e2" : "#cfd8d4", C.aqua, inside));
  }
  const y0 = top + at0 * step + 7, y1 = top + goal * step + 44;
  const down = shape((u) => (u < 0.42 ? [left, lerp(y0, y1, u / 0.42)] : [lerp(left, left + 820, (u - 0.42) / 0.58), y1]));
  dot(x, left, y0, 12 * seg(t, 58.6, 59.0, E.back), C.thread);
  thread(x, down, { color: C.thread, w: 7, head: walk * 0.42 + 0.58 * seg(t, V.g7 + 0.7, V.g7 + 1.35, E.swing), glow: 0.5 });
  const label = seg(t, V.g7 + 1.05, V.g7 + 1.6, E.back);
  if (label > 0) move(x, left + 700, y1, label, 0, () => { box(x, -152, -30, 304, 60, 30, C.teal); text(x, "Your stop for today", 0, 10, { font: "UiM", size: 28, color: "#fff", align: "center" }); });
  x.restore();
  // Ten minutes on a clock.
  const inn = seg(t, 58.3, 59.0, E.back);
  move(x, cx + 60, cy + 40, inn, 0, () => {
    dot(x, 0, 0, r, null, "#dfe5e2", 26);
    x.strokeStyle = C.aqua; x.lineWidth = 26; x.lineCap = "round";
    x.beginPath(); x.arc(0, 0, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * (0.0001 + walk * 0.9999)); x.stroke();
    text(x, String(Math.round(walk * 10)), 0, 42, { font: "Display", size: 190, align: "center" });
    text(x, "minutes", 0, 100, { size: 36, color: C.soft, align: "center" });
  });
  rise(x, "It marks a stop that fits.", cx + 60, 910, { t: t - V.g7 - 0.1, size: 60, step: 0.1, align: "center", color: C.voice });
  x.restore();
  if (pour < 1) surface(x, t, lerp(-40, H + 60, pour), () => busy(x, t));
  if (cover > 0) at(x, cover, () => close(x, t));
};

/* ---- 9. Back to your book ---- */
const M = "M0 0 9.5 6.5V20L0 13.5zM21 0 11.5 6.5V20l9.5-6.5z";
const LOGO = { x: W / 2, y: 340, h: 200 };
const leafLine = (side) => trace("M10.5 -10 1 -3.5V10l9.5-6.5z").map(([a, b]) => [LOGO.x + (side * a * LOGO.h) / 20, LOGO.y + (b * LOGO.h) / 20]);
const close = (x, t) => {
  const dawn = seg(t, 68.9, 70.4, E.swing);
  const wake = () => {
    if (dawn <= 0) return;
    x.save(); x.beginPath(); x.arc(W / 2, 410, 1250 * dawn, 0, 7); x.clip();
    water(x, t, { drops: [[W / 2, 340, 69.4], [W / 2, 340, 70.6], [600, 800, 73]] });
    x.restore();
  };
  const go = seg(t, 68.7, 69.6, E.in);
  const lid = 0.17 * seg(t, V.h2 - 0.1, V.h2 + 1.5, E.sine) + 0.1 * go;
  const zoom = (1.04 + 0.05 * seg(t, 64, 69, E.line)) * (1 - 0.25 * go);
  const book = () => move(x, W / 2, 410, zoom, 0, () => {
    lift(x, -BW / 2, -BH / 2, BW, BH, 8, 0.5, 40, "#020808", 34);
    x.drawImage(B.picture("blank", B.blank), -BW / 2 + 4, -BH / 2 + 6, BW - 8, BH - 12);
    if (lid > 0) {
      const g = x.createRadialGradient(BW / 2 - 40, 0, 10, BW / 2 - 40, 0, 420);
      g.addColorStop(0, fade("#c8efec", 2.6 * lid)); g.addColorStop(1, fade(C.aqua, 0));
      x.save(); x.globalCompositeOperation = "screen"; x.fillStyle = g; x.fillRect(-500, -500, 1200, 1000); x.restore();
    }
    x.save(); x.translate(-BW / 2, 0); B.leaf(x, B.cover("", "", "teal"), B.picture("inside", () => {}, 1), BW, BH, lid, { stiff: true, depth: 1700 }); x.restore();
    const caret = lid < 0.02 && Math.sin((t - 64.5) * 7) > -0.2;
    if (caret) { x.fillStyle = "#dcefeb"; x.fillRect(-BW / 2 + 52, -BH / 2 + 46, 4, 58); }
    at(x, 1 - seg(t, 68.4, 68.8), () => B.ribbon(x, BW / 2 - 70 - lid * 40, -BH / 2 - 8, 25, 26 + BH * 0.08, C.aqua));
  });
  if (dawn < 1) night(x, t), book();
  wake();
  rise(x, "So, that book you thought of?", W / 2, 910, { t: t - V.h1, size: 92, step: 0.13, align: "center", color: C.nightInk, leave: 2.1 });
  rise(x, "It’s still waiting, at your line.", W / 2, 910, { t: t - V.h2, size: 92, step: 0.15, align: "center", color: C.nightInk, leave: 2.15, colors: [, , , , , C.aqua] });
  // The ribbon becomes the line, and the line becomes the mark.
  if (t > 68.4) {
    const rx = W / 2 + (BW / 2 - 58) * zoom, ry = 410 - (BH / 2) * zoom;
    const from = straight(rx, ry, rx, ry + 60);
    const p = seg(t, 68.55, 70.0, E.line);
    const full = seg(t, 69.9, 70.5, E.soft);
    for (const side of [-1, 1]) thread(x, morph(from, leafLine(side), p, { lag: 0.7, swell: 120 }), { color: mix(C.aqua, C.teal, dawn), w: lerp(20, 7, seg(p, 0, 0.35)), alpha: 1 - full });
    if (full > 0) at(x, full, () => logo(x, LOGO.x, LOGO.y, LOGO.h, C.teal, "#f7f8f5", 0.72 + 0.28 * seg(t, 69.9, 71.0, E.spring)));
  }
  rise(x, "Mitro", W / 2, 600, { t: t - 70.35, font: "DisplayM", size: 150, align: "center" });
  rise(x, "Read in English. Ask in English or ten Indian languages.", W / 2, 706, { t: t - 70.95, size: 58, step: 0.07, align: "center" });
  const pill = seg(t, 71.9, 72.5, E.back);
  if (pill > 0) move(x, W / 2, 824, pill, 0, () => {
    const w = width("mitro-reads.vercel.app", "UiM", 38) + 96;
    lift(x, -w / 2, -44, w, 88, 18, 0.35, 20);
    box(x, -w / 2, -44, w, 88, 18, C.teal);
    text(x, "mitro-reads.vercel.app", 0, 13, { font: "UiM", size: 38, color: "#fff", align: "center" });
  });
  text(x, "Mitro can be wrong, so its answers show the words they come from. Narration: a synthetic voice. Language and speech: Sarvam AI.", W / 2, 1010, { size: 26, align: "center", alpha: 0.85 * seg(t, 72.4, 73.2) });
};

const SCENES = [[0, 4.7, shelf], [4.7, 10.55, open], [10.55, 16.6, twoLanguages], [16.6, 29.6, ask], [29.6, 35.0, source], [35.0, 44.35, pages], [44.35, 57.6, busy], [57.6, 64.5, ten], [64.5, 99, close]];
export const draw = (x, t, frame) => {
  SCENES.find(([a, b]) => t >= a && t < b)[2](x, t);
  const dark = 1 - seg(t, 6.6, 7.6) + seg(t, 63.8, 64.5) * (1 - seg(t, 68.9, 70));
  finish(x, frame, 0.55 * dark);
  const black = seg(t, V.length - 0.5, V.length, E.sine);
  if (black > 0) (x.fillStyle = `rgba(10,24,24,${black})`), x.fillRect(0, 0, W, H);
};
// The moments that move fast get a real motion blur.
export const FAST = [[0, 2.6, 10], [3.9, 8], [10.4, 11.6], [15.5, 16.6], [20.2, 22.4], [29.5, 30.8], [34.2, 37], [39.5, 40.8], [43.4, 47], [57.5, 58.8], [68.6, 70.4]];

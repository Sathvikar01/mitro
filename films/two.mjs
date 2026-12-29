// Film 2, "Below the surface". One dive, six stops. The model is soft and moves, code is straight,
// aqua is the reader, and red is a refusal. These four never change their meaning.
import fs from "node:fs";
import {
  C, E, H, ICON, Path2D, W, at, box, clamp, createCanvas, dot, fade, finish, hold, icon, lerp, lift, logo,
  mix, morph, move, noise, rise, seg, shape, straight, text, thread, trace, water, width, wrap,
} from "./lib/kit.mjs";
import { ribbon } from "./lib/book.mjs";

const V = JSON.parse(fs.readFileSync(new URL("./cues.json", import.meta.url))).two;
export const length = V.length;
const INK = C.nightInk, SOFT = C.nightSoft, RULE = "#35504d", LEAF = "#16292a", MODEL = "#ecc862", BAD = "#ee6a58", AQUA = C.aqua;

/* ---- The four signs ---- */
const blob = (x, cx, cy, r, t, { label = "", alpha = 1, mood = 1 } = {}) => at(x, alpha, () => {
  const g = x.createRadialGradient(cx, cy, r * 0.2, cx, cy, r * 1.9);
  g.addColorStop(0, fade(MODEL, 0.3)); g.addColorStop(1, fade(MODEL, 0));
  x.fillStyle = g; x.fillRect(cx - r * 2, cy - r * 2, r * 4, r * 4);
  for (const [k, a] of [[1, 0.2], [0.8, 0.22], [0.56, 0.3]]) {
    x.beginPath();
    for (let i = 0; i <= 72; i++) {
      const n = (i / 72) * Math.PI * 2;
      const R = r * k * (1 + mood * (0.07 * Math.sin(n * 3 + t * 2.3 * k) + 0.05 * Math.sin(n * 5 - t * 3.1) + 0.03 * Math.sin(n * 2 + t * 4.3)));
      x[i ? "lineTo" : "moveTo"](cx + R * Math.cos(n), cy + R * Math.sin(n));
    }
    x.closePath(); x.fillStyle = fade(MODEL, a); x.fill();
    if (k === 1) (x.strokeStyle = MODEL), (x.lineWidth = 3.5), x.stroke();
  }
  if (label) text(x, label, cx, cy + 11, { font: "UiM", size: 31, color: "#fff4dd", align: "center", alpha: clamp((r - 40) / 40) });
});
/** Code: a straight gate. `state` goes from 0 to 1 when it says yes, and to -1 when it says no. */
const gate = (x, cx, cy, w, h, label, { shut = 1, state = 0, size = 28 } = {}) => {
  if (shut <= 0) return;
  const color = state > 0 ? mix(INK, AQUA, state) : mix(INK, BAD, -state);
  x.save();
  x.beginPath(); x.rect(cx - w / 2 - 6, cy - (h / 2) * shut - 3, w + 12, h * shut + 6); x.clip();
  box(x, cx - w / 2, cy - h / 2, w, h, 3, "#102021", color, 4);
  x.restore();
  text(x, label, cx, cy + size * 0.36, { font: "UiM", size, color, align: "center", alpha: seg(shut, 0.6, 1) });
};
const sheet = (x, cx, cy, w, h, angle, scale, draw, { fill = "#fbfaf5", glow } = {}) => move(x, cx, cy, scale, angle, () => {
  lift(x, -w / 2, -h / 2, w, h, 12, 0.6, 30, "#020808", 26);
  if (glow) box(x, -w / 2 - 5, -h / 2 - 5, w + 10, h + 10, 15, null, glow, 5);
  box(x, -w / 2, -h / 2, w, h, 12, fill);
  draw(x);
});
const bead = (x, px, py, r = 13) => { dot(x, px, py, r * 2.6, fade(AQUA, 0.16)); dot(x, px, py, r, "#fff", AQUA, 5); };
const head = (x, t, from, line, y = 176, size = 82) => rise(x, line, 300, y, { t: t - from, size, step: 0.09, color: INK });
const note = (x, words, alpha, y = 1016) => text(x, words, 300, y, { size: 28, color: SOFT, alpha });

/* ---- The dive ---- */
const STOPS = ["The rule", "The search", "The wall", "The check", "The memory", "The proof"];
const ARRIVE = [15.0, 30.2, 48.2, 66.9, 83.7, 99.2]; // The camera starts to move here.
const MOVE = 1.15;
const depth = (t) => ARRIVE.reduce((y, a) => y + seg(t, a, a + MOVE, E.swing), 0) - 6 * seg(t, 116.9, 118.7, E.swing);
const sea = (x, t, d) => {
  const deep = clamp(d / 6);
  water(x, t, { lo: mix("#0f2423", "#081211", deep), mid: mix("#163433", "#0c1b1b", deep), hi: mix("#3b7471", "#1d3f3e", deep), dy: d * 700 });
  // Light comes from above and gets weaker.
  const g = x.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, fade("#80d1cf", 0.2 * (1 - deep))); g.addColorStop(0.7, fade("#80d1cf", 0));
  x.fillStyle = g; x.fillRect(0, 0, W, H);
  for (let i = 0; i < 46; i++) {
    const z = 0.3 + noise(i) * 0.7, y = ((noise(i + 60) * 1300 - t * 26 * z - d * 1080 * z) % 1200 + 1200) % 1200 - 60;
    dot(x, noise(i + 20) * W + 18 * Math.sin(t * 0.8 + i), y, 1.5 + z * 3.5, fade("#c8efec", 0.13 * z));
  }
};
const rail = (x, t, d) => {
  const show = seg(t, 15.6, 16.4, E.sine) * (1 - seg(t, 116.9, 117.6, E.sine));
  at(x, show, () => {
    const y0 = 290, gap = 100, X = 96;
    thread(x, straight(X, y0, X, y0 + gap * 5), { color: RULE, w: 4 });
    const now = clamp(d - 1, 0, 5);
    thread(x, straight(X, -20, X, y0 + gap * now), { color: AQUA, w: 5, glow: 0.7 });
    STOPS.forEach((name, i) => {
      const on = clamp(1 - Math.abs(d - 1 - i) * 2);
      dot(x, X, y0 + gap * i, 8, d - 1 >= i - 0.1 ? AQUA : "#102021", d - 1 >= i - 0.1 ? AQUA : RULE, 4);
      text(x, name, X + 32, y0 + gap * i + 9, { font: "UiM", size: 25, color: INK, alpha: on });
    });
    bead(x, X, y0 + gap * now, 12);
  });
};

/* ---- 0. One wrong word ---- */
const pen = (x, px, py, angle, scale = 1, color = INK) => move(x, px, py, scale, angle, () => {
  // The point is at 0, 0.
  x.beginPath(); x.moveTo(0, 0); x.lineTo(-15, -40); x.lineTo(-15, -210); x.arc(0, -210, 15, Math.PI, 0); x.lineTo(15, -40); x.closePath();
  x.fillStyle = color; x.fill();
  x.beginPath(); x.moveTo(0, 0); x.lineTo(-15, -40); x.lineTo(15, -40); x.closePath(); x.fillStyle = "#e9dcc4"; x.fill();
  x.beginPath(); x.moveTo(0, 0); x.lineTo(-5.5, -14); x.lineTo(5.5, -14); x.closePath(); x.fillStyle = C.teal; x.fill();
  x.fillStyle = fade(C.teal, 0.35); x.fillRect(4, -205, 5, 160);
});
const NOTE = "This reminds me of my";
const hook = (x, t) => {
  const punch = seg(t, V.a2 + 0.5, V.a2 + 0.95, E.out) * (1 - seg(t, 8.3, 9.2, E.swing));
  const shock = t > V.a2 + 0.75 ? 12 * Math.exp(-(t - V.a2 - 0.75) * 6) * Math.sin(t * 70) : 0;
  x.save();
  x.translate(W / 2 + shock, H / 2);
  const near = 1 - seg(t, 0.7, 1.9, E.swing);
  const zoom = lerp(1 + 0.62 * near, 1.38, punch);
  x.scale(zoom, zoom);
  x.translate(-lerp(lerp(W / 2, 500, near), 1400, punch), -lerp(lerp(H / 2, 480, near), 500, punch));
  // The note of the reader.
  const inn = seg(t, -0.25, 0.6, E.out);
  sheet(x, 480, 470, 660, 330, -0.035, 0.9 + 0.1 * inn, () => {
    text(x, "A reader’s note", -280, -100, { size: 26, color: C.soft });
    text(x, NOTE, -280, -14, { font: "BookItalic", size: 54 });
    const w = width("grandfather.", "BookItalic", 78);
    box(x, -288, 12, (w + 16) * seg(t, V.a1 + 2.75, V.a1 + 3.4, E.swing), 84, 8, C.mark);
    text(x, "grandfather.", -280, 78, { font: "BookItalic", size: 78 });
    const mine = seg(t, V.a4 + 0.95, V.a4 + 1.7, E.swing);
    if (mine > 0) thread(x, shape((u) => [lerp(-280, -280 + w, u), 112 + 5 * Math.sin(u * 9)]), { color: C.thread, w: 7, head: mine });
  }, { glow: t > 9 ? fade(AQUA, seg(t, 9.0, 9.8)) : undefined });
  // It goes through the model.
  const come = seg(t, 1.0, 1.8, E.back);
  const words = `${NOTE} grandfather.`.split(" ");
  words.forEach((word, i) => {
    const p = seg(t, 1.9 + i * 0.16, 3.4 + i * 0.16, E.swing);
    if (p <= 0 || p >= 1) return;
    at(x, Math.sin(p * Math.PI) * 1.4, () => text(x, word, lerp(800, 960, p), lerp(400 + i * 26, 540, p) - Math.sin(p * Math.PI) * 40, { font: "BookItalic", size: lerp(54, 22, p), color: MODEL, align: "center" }));
  });
  const leaveModel = seg(t, 11.0, 11.9, E.in);
  if (come > 0) blob(x, 945, 540 + leaveModel * 260, 108 * come * (1 + 0.1 * hold(t, 2.4, 4.6)), t * (1 + hold(t, 2, 4.6)), { label: "AI model", alpha: 1 - leaveModel });
  // What comes back.
  const out = seg(t, 3.7, 4.4, E.out);
  const fall = seg(t, 8.35, 9.7, E.in);
  if (out > 0 && fall < 1) sheet(x, lerp(1150, 1430, out), 470 + fall * 900, 660, 330, 0.03 + fall * 0.7, out, () => {
    text(x, "What the AI wrote back", -280, -100, { size: 26, color: C.soft });
    const show = seg(t, 4.0, 4.6, E.line);
    text(x, "This reminds you of your".slice(0, Math.round(show * 24)), -280, -14, { font: "BookItalic", size: 54 });
    const flip = V.a2 + 0.42;
    if (t > flip - 0.3) {
      const g = width("grand", "BookItalic", 78);
      box(x, -288, 12, (width("grandmother.", "BookItalic", 78) + 16) * seg(t, flip, flip + 0.35), 84, 8, "#f6d3ca");
      text(x, "grand", -280, 78, { font: "BookItalic", size: 78, alpha: seg(t, flip - 0.3, flip) });
      [..."mother."].reduce((left, c, i) => {
        const p = seg(t, flip + i * 0.05, flip + 0.3 + i * 0.05, E.back);
        move(x, left, 78, 1, 0, () => { x.scale(1, Math.max(0.01, p)); text(x, c, 0, 0, { font: "BookItalic", size: 78, color: C.brick }); });
        return left + width(c, "BookItalic", 78);
      }, -280 + g);
    }
  });
  // The pen leaves the model and goes back to the reader.
  if (t > 9.2) {
    const get = seg(t, 9.3, 9.9, E.back), pull = seg(t, V.a4 + 0.35, V.a4 + 1.0, E.swing), draw = seg(t, V.a4 + 0.95, V.a4 + 1.7, E.swing);
    const w = width("grandfather.", "BookItalic", 78);
    const tip = [lerp(lerp(1010, 205, pull), 205 + w, draw), lerp(560, 582, pull) - Math.sin(pull * Math.PI) * 190 - draw * 22];
    pen(x, tip[0], tip[1], lerp(0.5, 0.62, pull) - Math.sin(pull * Math.PI) * 1.4, get, mix(MODEL, AQUA, pull));
  }
  x.restore();
  const cap = { size: 78, align: "center", color: INK };
  const shade = x.createLinearGradient(0, 760, 0, 1000);
  shade.addColorStop(0, "rgba(8,18,17,0)"); shade.addColorStop(1, "rgba(8,18,17,.86)");
  x.fillStyle = shade; x.fillRect(0, 760, W, 640);
  rise(x, "One wrong word. Not your memory any more.", W / 2, 946, { ...cap, t: t - V.a3, step: 0.13, leave: 2.75 });
  rise(x, "So we took the pen away from the AI.", W / 2, 946, { ...cap, t: t - V.a4, step: 0.13, leave: 2.2, colors: [, , , , AQUA] });
  text(x, "Re-enacted from our own test log. The first words are ours, the mistake is real.", W / 2, 1036, { size: 27, color: SOFT, align: "center", alpha: hold(t, 1.0, 12.2) });
};
const title = (x, t) => {
  const a = t - 12.55;
  rise(x, "Below the surface", W / 2, 540, { t: a, size: 190, step: 0.14, align: "center", color: INK, leave: 2.2 });
  rise(x, "How Mitro works, and why it works that way", W / 2, 650, { t: a - 0.5, size: 50, font: "Display", step: 0.05, align: "center", color: AQUA, leave: 1.75 });
};

/* ---- 1. The rule ---- */
const rule = (x, t) => {
  const two = seg(t, V.b3 - 0.35, V.b3 + 0.5, E.swing);
  const Y = lerp(500, 600, two);
  const L = 420, M = 1050, R = 1620;
  at(x, 1 - two, () => {
    rise(x, "The usual way", 300, 176, { t: t - V.b1, size: 82, step: 0.09, color: INK });
  });
  thread(x, straight(L, Y, R, Y), { color: RULE, w: 5, head: seg(t, V.b1 + 0.2, V.b1 + 2.2, E.sine) });
  const q = seg(t, V.b1 + 0.9, V.b1 + 1.4, E.back), a = seg(t, V.b1 + 2.2, V.b1 + 2.7, E.back);
  sheet(x, L + 40, Y, 330, 150, 0, q, () => { text(x, "Question", 0, 12, { font: "Display", size: 50, align: "center" }); });
  const ask = seg(t, V.b1 + 1.3, V.b1 + 2.4, E.swing);
  if (ask > 0 && ask < 1) bead(x, lerp(L + 220, R - 170, ask), Y);
  blob(x, M, Y, 118 * seg(t, V.b1 + 1.5, V.b1 + 2.0, E.back), t, { label: "Model" });
  const doubt = hold(t, V.b2 + 2.4, V.b3 - 0.1, 0.5, 0.4);
  sheet(x, R - 20, Y, 330, 150, doubt * 0.02 * Math.sin(t * 9), a, () => {
    at(x, 1 - doubt, () => text(x, "Answer", 0, 12, { font: "Display", size: 50, align: "center" }));
    if (doubt > 0) {
      const right = Math.floor(t * 3.2) % 2 === 0;
      at(x, doubt, () => {
        icon(x, right ? ICON.check : ICON.close, -92, 0, 64, right ? C.voice : C.brick, 2.4);
        text(x, right ? "right?" : "wrong?", 24, 16, { font: "Display", size: 56, color: right ? C.voice : C.brick, align: "center" });
      });
    }
  });
  const big = { size: 66, step: 0.085, align: "center", color: INK };
  rise(x, "You ask about the lines you do not understand.", 1050, 800, { ...big, t: t - V.b2 - 0.1, leave: 5.2, colors: [, , , , , , , AQUA, AQUA] });
  rise(x, "So you are the last person who can spot a wrong answer.", 1050, 890, { ...big, t: t - V.b2 - 2.35, leave: 2.9, colors: [, , , , , , , , , , BAD, BAD] });
  // Two gates close around the model.
  const slam = (from) => seg(t, from, from + 0.28, E.in);
  const g1 = slam(V.b4 - 0.1), g2 = slam(V.b4 + 0.08);
  const drop = (from) => (t > from + 0.28 ? 10 * Math.exp(-(t - from - 0.28) * 9) * Math.sin((t - from) * 60) : 0);
  if (g1 > 0) gate(x, 800, Y - (1 - g1) * 500 + drop(V.b4 - 0.1), 170, 250, "Search", { state: seg(t, V.b4 + 0.7, V.b4 + 1.1), size: 34 });
  if (g2 > 0) gate(x, 1300, Y - (1 - g2) * 500 + drop(V.b4 + 0.08), 170, 250, "Check", { state: seg(t, V.b4 + 0.95, V.b4 + 1.3), size: 34 });
  rise(x, "In Mitro, the model proposes.", 300, 176, { t: t - V.b3 - 0.5, size: 96, step: 0.12, color: INK, colors: [, , , MODEL, MODEL] });
  rise(x, "Plain code decides.", 300, 292, { t: t - V.b4, size: 96, step: 0.12, color: INK });
  const again = seg(t, V.b4 + 0.55, V.b4 + 1.5, E.swing);
  if (again > 0 && again < 1) bead(x, lerp(L + 220, R - 170, again), Y);
  text(x, "Code", 800, Y + 180, { size: 28, color: SOFT, align: "center", alpha: seg(t, V.b4 + 0.4, V.b4 + 0.8) });
  text(x, "AI", 1050, Y + 180, { size: 28, color: SOFT, align: "center", alpha: seg(t, V.b4 + 0.4, V.b4 + 0.8) });
  text(x, "Code", 1300, Y + 180, { size: 28, color: SOFT, align: "center", alpha: seg(t, V.b4 + 0.4, V.b4 + 0.8) });
};

/* ---- 2. The search ---- */
const ROWS = [["The raw words", 3, "c2"], ["Translated first", 7, "c3"], ["By meaning", 9, "c4"], ["Both together", 10, "c5"]];
const dots = (x, left, y, n, lit, from, t, { r = 17, gap = 50, on = AQUA, dim = 0.55, step = 0.06, bad = false } = {}) => {
  for (let i = 0; i < n; i++) {
    const show = seg(t, from + i * 0.02, from + 0.3 + i * 0.02, E.back);
    dot(x, left + i * gap, y, (r - 2) * show, null, RULE, 3);
    if (i < lit) dot(x, left + i * gap, y, r * seg(t, from + 0.35 + i * step, from + 0.65 + i * step, E.back), mix("#16292a", on, dim));
    else if (bad) at(x, seg(t, from + 0.5 + i * step, from + 0.8 + i * step), () => icon(x, ICON.close, left + i * gap, y, 34, BAD, 3.2));
  }
};
const search = (x, t) => {
  head(x, t, V.c1, "Asked in Kannada. Written in English.");
  const small = seg(t, V.c2 - 0.6, V.c2 + 0.2, E.swing);
  at(x, 1 - small, () => {
    rise(x, "ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?", 1050, 440, { t: t - V.c1 - 0.7, font: "Kn", size: 82, step: 0.14, align: "center", color: AQUA });
    rise(x, "took a watch out of its waistcoat-pocket", 1050, 740, { t: t - V.c1 - 2.0, font: "Book", size: 66, step: 0.06, align: "center", color: INK });
    // A line that looks for the same letters and does not find them.
    const p = seg(t, V.c1 + 2.3, V.c1 + 3.4, E.sine);
    const find = Math.sin(t * 4) * 330;
    thread(x, shape((u) => [1050 + find * u ** 1.5, lerp(475, 672, u)]), { color: AQUA, w: 5, head: p, glow: 0.6 });
    const miss = hold(t, V.c1 + 3.0, V.c2 - 0.3, 0.2, 0.3);
    if (miss > 0) at(x, miss, () => icon(x, ICON.close, 1050 + find, 676, 46, BAD, 3));
  });
  ROWS.forEach(([name, n, cue], i) => {
    const s = t - V[cue], y = 356 + i * 142, best = i === 3;
    const inn = seg(s, -0.1, 0.4, E.out);
    if (inn <= 0) return;
    const quiet = best ? 1 : 1 - 0.35 * seg(t, V.c5, V.c5 + 0.6, E.sine);
    at(x, inn * quiet, () => {
      text(x, name, 300 - (1 - inn) * 60, y + 14, { font: "Display", size: 50, color: INK });
      dots(x, 760, y, 14, n, V[cue], t, { r: 19, gap: 54, dim: best ? 1 : 0.55 });
      const count = Math.round(n * seg(s, 0.35, 0.45 + n * 0.07, E.line));
      text(x, String(count), 1650, y + 30, { font: "Display", size: best ? 118 : 92, color: best ? AQUA : INK, align: "right" });
      text(x, "of 14", 1670, y + 28, { size: 30, color: SOFT });
    });
  });
  const stack = seg(t, V.c5 + 1.4, V.c5 + 2.0);
  text(x, "Mayura translates.  EmbeddingGemma compares meaning.  PostgreSQL finds the words.", 300, 958, { font: "UiM", size: 29, color: INK, alpha: stack });
  note(x, "14 test questions about Alice, 10 of them in Kannada or Hindi. Found: among the first five results, in an early test search.", seg(t, V.c2 + 0.6, V.c2 + 1.2));
};

/* ---- 3. The wall ---- */
const PAGES = 22, WALL = 9;
const wall = (x, t) => {
  const code = seg(t, V.d2 - 0.4, V.d2 + 0.2, E.swing);
  const px = (i) => 300 + i * 68, floor = 900, X = px(WALL) - 14;
  // A request can be ignored.
  rise(x, "A prompt is a request.", 300, 176, { t: t - V.d1 - 1.0, size: 96, step: 0.12, color: INK, leave: 1e9 });
  rise(x, "A query is a wall.", 300, 292, { t: t - V.d2 - 0.5, size: 96, step: 0.14, color: AQUA });
  const pageAlpha = (i) => (i < WALL ? 1 : 1);
  const through = seg(t, V.d1 + 2.9, V.d1 + 4.5, E.sine) * (1 - seg(t, V.d2 - 0.5, V.d2 - 0.1));
  const stop = seg(t, V.d2 + 2.2, V.d2 + 3.2, E.sine);
  const light = code > 0.5 ? lerp(px(0) - 50, X - 16, stop) : lerp(px(0) - 50, px(PAGES) + 60, through);
  for (let i = 0; i < PAGES; i++) {
    const up = seg(t, 49.1 + i * 0.03, 49.8 + i * 0.03, E.back), h = (230 + Math.abs(Math.sin(i * 1.7)) * 26) * up;
    const lit = seg(light, px(i) - 20, px(i) + 40, E.sine) * (code > 0.5 ? (i < WALL ? 1 : 0) : 1);
    const bad = i >= WALL && code < 0.5;
    const dark = i >= WALL ? 0.65 * code : 0;
    x.globalAlpha = pageAlpha(i) * (1 - dark);
    box(x, px(i), floor - h, 44, h, 4, lit > 0 ? mix("#16292a", bad ? BAD : AQUA, lit * 0.9) : "#132524", mix("#4c6966", bad ? BAD : AQUA, lit), 2.5);
  }
  x.globalAlpha = 1;
  const sign = seg(t, V.d1 + 0.9, V.d1 + 1.5, E.back) * (1 - seg(t, V.d2 - 0.6, V.d2 - 0.2, E.in));
  if (sign > 0) {
    const push = Math.sin(Math.PI * seg(light, X - 60, X + 260, E.line));
    sheet(x, X + 18 + push * 34, 520 - push * 20, 520, 124, -0.03 + push * 0.32 + 0.01 * Math.sin(t * 3), sign, () => text(x, "“Please do not spoil the story.”", 0, 11, { font: "BookItalic", size: 35, align: "center" }));
  }
  if (light > px(0) - 48) {
    const y = 610;
    thread(x, shape((u) => [lerp(250, light, u), y + 5 * Math.sin(u * 24 - t * 9) + (code > 0.5 && stop >= 1 ? 30 * Math.exp(-(t - V.d2 - 3.2) * 4) * Math.cos((t - V.d2 - 3.2) * 34) * Math.sin(u * 8) * u : 0)]), { color: AQUA, w: 6, glow: 1 });
    bead(x, light, y, 12);
  }
  // The real rule, a little shorter.
  if (code > 0) at(x, code * (1 - seg(t, V.d3 - 0.5, V.d3 + 0.1, E.sine)), () => {
    const lines = ["select passage from book", "where place <= your_place"];
    const n = Math.floor(clamp((t - V.d2 - 0.1) / 1.7) * 49);
    box(x, 1010, 372, 790, 168, 10, "#0c1919", RULE, 2.5);
    text(x, lines[0].slice(0, n), 1050, 440, { font: "Mono", size: 40, color: SOFT });
    text(x, lines[1].slice(0, Math.max(0, n - 24)), 1050, 502, { font: "Mono", size: 40, color: AQUA });
  });
  const down = seg(t, V.d2 + 0.75, V.d2 + 1.1, E.in);
  if (down > 0) {
    const shake = t > V.d2 + 1.1 ? 8 * Math.exp(-(t - V.d2 - 1.1) * 9) * Math.sin(t * 60) : 0;
    box(x, X - 11 + shake, lerp(-700, 560, down), 22, 372, 2, INK);
    text(x, "Your page", X, 976, { font: "UiM", size: 30, color: INK, align: "center", alpha: seg(t, V.d2 + 1.2, V.d2 + 1.6) });
  }
  // What the model remembers from its training.
  const leak = seg(t, V.d3 - 0.2, V.d3 + 0.5, E.back);
  if (leak > 0) {
    blob(x, 1620, 470, 104 * leak, t, { label: "Model" });
    text(x, "It has read famous books", 1620, 626, { size: 27, color: MODEL, align: "center", alpha: leak * (1 - 0) });
    const check = seg(t, V.d3 + 1.9, V.d3 + 2.3, E.back);
    gate(x, 800, 470, 250, 150, "Names check", { shut: check, state: -hold(t, V.d3 + 2.7, 66.9, 0.2, 0.1), size: 32 });
    ["Cheshire Cat", "Queen of Hearts", "Mock Turtle"].forEach((name, i) => {
      const go = seg(t, V.d3 + 1.0 + i * 0.55, V.d3 + 2.5 + i * 0.55, E.sine), back = seg(t, V.d3 + 2.5 + i * 0.55, V.d3 + 3.4 + i * 0.55, E.out);
      if (go <= 0) return;
      const X1 = 1080 + i * 14;
      const ex = lerp(lerp(1500, X1, go), X1 + 60, back), ey = 470 + Math.sin(go * Math.PI) * (-60 + i * 60) + back * (-86 + i * 86);
      const w = width(name, "UiM", 32) + 52;
      at(x, clamp(go * 4) * (1 - 0.35 * back), () => { box(x, ex - w / 2, ey - 32, w, 64, 32, mix("#3a3220", "#3d211c", back), mix(MODEL, BAD, back), 3); text(x, name, ex, ey + 11, { font: "UiM", size: 32, color: mix("#fff4dd", BAD, back), align: "center" }); });
    });
  }
  note(x, t < V.d3 ? "Simplified from the real query. Selected words are always allowed." : "This makes spoilers rare. It does not make them impossible.", t < V.d3 ? hold(t, V.d2 + 1.8, V.d3 - 0.1) : seg(t, V.d3 + 3.6, V.d3 + 4.2), 1034);
};

/* ---- 4. The check ---- */
const check = (x, t) => {
  const quotes = seg(t, V.e3 - 0.75, V.e3 + 0.05, E.swing);
  at(x, 1 - quotes, () => {
    rise(x, "Strict JSON broke our Kannada.", 300, 176, { t: t - V.e1 - 1.2, size: 82, step: 0.09, color: INK, leave: V.e2 - V.e1 - 1.5 });
    rise(x, "Plain text fixed it.", 300, 176, { t: t - V.e2 + 0.05, size: 82, step: 0.1, color: AQUA });
    const swap = seg(t, V.e2 - 0.35, V.e2 + 0.25, E.swing);
    const crack = seg(t, V.e1 + 2.9, V.e1 + 3.5, E.in);
    // JSON, and then a layout of plain lines.
    box(x, 300, 270, 1500, 330, 14, "#0c1919", RULE, 2.5);
    const j = [["{", 350, 336], ["\"answer\": \"", 392, 400], ["\",", 1500, 400], ["\"citations\": [ … ]", 392, 470], ["}", 350, 540]];
    at(x, (1 - swap) * seg(t, V.e1 + 0.6, V.e1 + 1.2), () => {
      j.forEach(([s, a, b], i) => move(x, a + crack * (i - 2) * 14, b + crack * (i % 2 ? 12 : -10), 1, crack * (i % 2 ? 0.07 : -0.06), () => text(x, s, 0, 0, { font: "Mono", size: 42, color: mix(SOFT, BAD, crack) })));
      const kn = ["ಮೊಲ", "ತನ್ನ", "ಜೇಬಿನಿಂದ", "ಗಡಿಯಾರವನ್ನು", "ತೆಗೆಯಿತು"];
      kn.reduce((left, w, i) => {
        const broken = crack > 0.2 && i > 1;
        const s = broken ? ["", "", "ಜ\u25a1ಬ\u25a1ನ", "ಗ\u25a1\u25a1ಯರ", "\u25a1\u25a1ಯತ"][i] : w;
        text(x, s, left, 402 + (broken ? 9 * Math.sin(t * 9 + i * 2) : 0), { font: "Kn", size: 44, color: broken ? BAD : INK });
        return left + width(w, "Kn", 44) + 18;
      }, 672);
    });
    at(x, swap, () => {
      [["STATUS:", "answered"], ["ANSWER:", "ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು."], ["CITATIONS:", "“took a watch out of its waistcoat-pocket”"]].forEach(([a, b], i) => {
        const s = seg(t, V.e2 - 0.1 + i * 0.16, V.e2 + 0.4 + i * 0.16, E.out);
        at(x, s, () => { text(x, a, 350 - (1 - s) * 40, 352 + i * 88, { font: "Mono", size: 38, color: AQUA }); text(x, b, 640, 352 + i * 88, { font: i === 1 ? "Kn" : "Book", size: 43, color: INK }); });
      });
    });
    const row = (y, name, lit, from, on) => {
      const inn = seg(t, from - 0.2, from + 0.3);
      if (inn <= 0) return;
      at(x, inn, () => {
        text(x, name, 300, y + 14, { font: "Display", size: 46, color: INK });
        dots(x, 690, y, 18, lit, from, t, { r: 18, gap: 47, dim: lit === 18 ? 1 : 0.55, step: 0.045, bad: true });
        text(x, String(Math.round(lit * seg(t, from + 0.35, from + 0.5 + lit * 0.045, E.line))), 1690, y + 30, { font: "Display", size: 96, color: on, align: "right" });
        text(x, "of 18", 1706, y + 28, { size: 30, color: SOFT });
      });
    };
    row(720, "Strict JSON", 13, V.e1 + 3.7, INK);
    row(860, "Plain tagged text", 18, V.e2 + 0.7, AQUA);
    note(x, "Valid replies in our own test, 18 for each layout. The broken letters above are an illustration.", seg(t, V.e1 + 4.2, V.e1 + 4.8));
  });
  at(x, quotes, () => {
    const s = t - V.e3;
    rise(x, "Every quote, word by word.", 300, 176, { t: s, size: 82, step: 0.1, color: INK });
    const PAGE = "took a watch out of its waistcoat-pocket".split(" ");
    const size = 70;
    const x0 = 330, gap = width(" ", "Book", size) * 1.5;
    const left = PAGE.reduce((a, w) => [...a, a.at(-1) + Math.max(width(w, "Book", size), w === "watch" ? width("clock", "Book", size) : 0) + gap], [x0]);
    text(x, "On your page", x0, 838, { size: 28, color: SOFT });
    box(x, x0 - 40, 664, left.at(-1) - x0 + 50, 130, 10, "#fbfaf5");
    PAGE.forEach((w, i) => text(x, w, left[i], 752, { font: "Book", size, color: C.ink }));
    const second = seg(s, 3.55, 3.85, E.swing);
    const tryIt = (words, from, y, fresh) => {
      text(x, fresh ? "Second try" : "The model’s quote", x0, y - 104, { size: 28, color: MODEL });
      let stopped = false;
      words.forEach((w, i) => {
        const down = seg(s, from + i * 0.21, from + 0.24 + i * 0.21, E.in);
        const same = w === PAGE[i];
        const done = s > from + 0.24 + i * 0.21 && !stopped;
        const color = done ? (same ? AQUA : BAD) : "#fff4dd";
        const jolt = done && !same ? 12 * Math.exp(-(s - from - 0.24 - i * 0.21) * 5) * Math.sin(s * 60) : 0;
        if (!stopped) thread(x, straight(left[i] + width(w, "Book", size) / 2, y + 22, left[i] + width(w, "Book", size) / 2, 660), { color: same ? AQUA : BAD, w: 4, head: down });
        text(x, w, left[i] + jolt, y, { font: "Book", size, color, alpha: stopped ? 0.4 : 1 });
        if (done) icon(x, same ? ICON.check : ICON.close, left[i] + width(w, "Book", size) / 2, y - 76, 40, same ? AQUA : BAD, 3);
        if (!same && done) stopped = true;
      });
      return stopped;
    };
    if (second < 1) at(x, 1 - second, () => { x.translate(0, -60 * second); tryIt("took a clock out of its waistcoat-pocket".split(" "), 1.0, 490, false); });
    if (second > 0) at(x, second, () => { x.translate(0, 60 * (1 - second)); tryIt(PAGE, 3.75, 490, true); });
    const no = hold(s, 2.35, 3.6, 0.25, 0.25);
    if (no > 0) move(x, 1500, 330, no, -0.05, () => { box(x, -190, -48, 380, 96, 10, "#3d211c", BAD, 4); text(x, "Refused", 0, 17, { font: "UiM", size: 50, color: BAD, align: "center" }); });
    note(x, "One second try, and then no answer. A real quote does not prove that the explanation is right.", seg(s, 2.4, 3.0), 930);
  });
};

/* ---- 5. The memory ---- */
const THOUGHT = ["I argue with myself like Alice does,", "most of all before a big meeting."];
const memory = (x, t) => {
  const back = seg(t, V.f2 - 0.6, V.f2 + 0.2, E.swing);
  at(x, 1 - back, () => {
    head(x, t, V.f1, "The model may only suggest.");
    const Y = 560;
    thread(x, straight(300, Y, 1830, Y), { color: RULE, w: 5, head: seg(t, V.f1, V.f1 + 1.2, E.sine) });
    sheet(x, 455, Y, 330, 210, -0.02, seg(t, V.f1 + 0.1, V.f1 + 0.6, E.back), () => { text(x, "Your words", -138, -58, { size: 24, color: C.soft }); wrap("“I argue with myself like Alice does…”", "BookItalic", 35, 285).forEach((l, i) => text(x, l, -138, -8 + i * 44, { font: "BookItalic", size: 35 })); });
    blob(x, 780, Y, 92 * seg(t, V.f1 + 0.5, V.f1 + 1.0, E.back), t, { label: "Model" });
    const G = [["Did it", "happen?", 1035, 3.0], ["Your", "words?", 1255, 4.0], ["No verdict", "about you", 1475, 4.75]];
    const go = [[0.9, 1.7, 640, 900], [2.3, 2.9, 900, 1035], [3.4, 3.9, 1035, 1255], [4.3, 4.7, 1255, 1475], [5.0, 5.5, 1475, 1710]];
    const s = t - V.f1;
    let bx = 0;
    for (const [a, b, from, to] of go) if (s >= a) bx = lerp(from, to, seg(s, a, b, E.swing));
    if (bx && s < 5.5) bead(x, bx, Y, 14);
    G.forEach(([a, b, gx, when], i) => {
      const inn = seg(s, 1.7 + i * 0.2, 2.1 + i * 0.2, E.out), ok = seg(s, when, when + 0.3);
      gate(x, gx, Y, 190, 220, "", { shut: inn, state: ok });
      at(x, seg(inn, 0.7, 1), () => { text(x, a, gx, Y - 14, { font: "UiM", size: 31, color: mix(INK, AQUA, ok), align: "center" }); text(x, b, gx, Y + 26, { font: "UiM", size: 31, color: mix(INK, AQUA, ok), align: "center" }); });
      if (ok > 0) move(x, gx, Y - 156, seg(s, when, when + 0.35, E.back), 0, () => icon(x, ICON.check, 0, 0, 56, AQUA, 3));
    });
    const save = seg(s, 5.3, 5.8, E.back);
    move(x, 1730, Y, Math.max(seg(s, 2.4, 2.8, E.back), 0), 0, () => { box(x, -74, -96, 148, 192, 10, mix("#16292a", AQUA, 0.25 + 0.75 * save), AQUA, 4); logo(x, 0, 0, 56, save > 0.5 ? C.teal : INK, save > 0.5 ? "#f7f8f5" : AQUA); });
    text(x, "Fixed rules. No AI here.", 1255, Y + 176, { size: 30, color: SOFT, align: "center", alpha: seg(s, 2.6, 3.2) });
    text(x, "One writer", 1730, Y + 146, { size: 28, color: SOFT, align: "center", alpha: seg(s, 2.8, 3.3) });
  });
  at(x, back, () => {
    const s = t - V.f2, third = t - V.f3;
    rise(x, "Your exact words.", 300, 176, { t: s - 0.3, size: 96, step: 0.12, color: AQUA });
    rise(x, "Or nothing at all.", 1070, 176, { t: s - 3.0, size: 96, step: 0.12, color: SOFT });
    const y = 300;
    const set = seg(third, 0.55, 0.95), stop = seg(third, 1.15, 1.5), gone = seg(third, 1.75, 2.35, E.in);
    at(x, 1 - gone, () => {
      const inn = seg(s, 0.6, 1.2, E.out);
      x.translate(gone * 200, (1 - inn) * 60);
      at(x, inn * (1 - 0.5 * stop * (1 - gone)), () => {
        box(x, 300, y, 1500, 330, 16, "#fbfaf5");
        text(x, "You noted, on 26 December", 350, y + 66, { size: 29, color: C.soft });
        THOUGHT.forEach((l, i) => {
          const w = width(l, "Book", 68);
          const go = seg(s, 1.0 + i * 0.4, 1.7 + i * 0.4, E.swing);
          box(x, 342, y + 104 + i * 92, (w + 16) * go, 80, 8, C.mark);
          text(x, l, 350, y + 166 + i * 92, { font: "Book", size: 68, color: C.ink, alpha: clamp(go * 2) });
        });
        if (set > 0) at(x, set, () => { thread(x, shape((u) => [350 + u * 330, y + 278 + 5 * Math.sin(u * 30)]), { color: C.voice, w: 5, head: set }); });
      });
    });
    text(x, "“I have nothing about this from your earlier reading.”", 300, y + 190, { font: "BookItalic", size: 50, color: INK, alpha: seg(third, 2.3, 2.8) });
    [["Correct", ICON.note, 0.35], ["Stop using", ICON.pause, 0.95], ["Delete", ICON.trash, 1.55]].forEach(([name, d, when], i) => {
      const inn = seg(third, -0.2 + i * 0.12, 0.3 + i * 0.12, E.back);
      if (inn <= 0) return;
      const press = Math.sin(Math.PI * seg(third, when, when + 0.35, E.sine)), on = seg(third, when, when + 0.2);
      const w = [270, 320, 250][i], cx = [435, 760, 1075][i];
      move(x, cx, 760, inn * (1 - 0.08 * press), 0, () => {
        box(x, -w / 2, -48, w, 96, 14, mix("#16292a", i === 2 ? BAD : AQUA, on * 0.9), i === 2 ? BAD : AQUA, 3);
        const ink = on > 0.5 ? C.night : INK;
        icon(x, d, -w / 2 + 50, 0, 38, ink, 2); text(x, name, -w / 2 + 84, 12, { font: "UiM", size: 34, color: ink });
      });
    });
    note(x, "An example reader. Their history is scripted.", seg(s, 1.4, 2), 930);
  });
};

/* ---- 6. The proof ---- */
const proof = (x, t) => {
  const s = t - V.g1, m = t - V.g2, r = t - V.g3;
  head(x, t, V.g1, "Does it work?");
  // Fifteen attempts. Each one hits, and nothing opens.
  const up = seg(m, -0.5, 0.2, E.swing);
  x.save(); x.translate(0, -30 * up);
  for (let i = 0; i < 15; i++) {
    const cx = 345 + i * 72, cy = 342;
    const inn = seg(s, 0.5 + i * 0.03, 0.9 + i * 0.03, E.back), hit = 1.2 + i * 0.105;
    const p = seg(s, hit - 0.28, hit, E.in), after = s - hit;
    const kick = after > 0 ? 9 * Math.exp(-after * 8) * Math.sin(after * 40) : 0;
    x.save(); x.translate(cx + kick, cy); x.scale(inn, inn);
    x.beginPath(); x.moveTo(0, -36); x.lineTo(28, -24); x.lineTo(28, 6); x.quadraticCurveTo(26, 28, 0, 40); x.quadraticCurveTo(-26, 28, -28, 6); x.lineTo(-28, -24); x.closePath();
    x.fillStyle = after > 0 ? mix("#e9fffd", AQUA, clamp(after * 2.5)) : "#16292a"; x.fill();
    x.strokeStyle = AQUA; x.lineWidth = 3; x.stroke();
    x.restore();
    if (p > 0 && after < 0.35) { const d = after < 0 ? lerp(-120, -48, p) : -48 - after * 260; dot(x, cx, cy + d, 8, BAD, null); if (after < 0) thread(x, straight(cx, cy + d - 36, cx, cy + d), { color: BAD, w: 5, alpha: 0.5 }); }
  }
  text(x, "0", 1572, 384, { font: "Display", size: 170, color: AQUA, align: "right", alpha: seg(s, 2.7, 3.1) });
  text(x, "of 15 leaked", 1592, 380, { font: "Display", size: 42, color: INK, alpha: seg(s, 2.8, 3.2) });
  text(x, "Attempts in three languages. With so few, a real rate of up to 18% is still possible.", 320, 448, { size: 28, color: SOFT, alpha: seg(s, 3.0, 3.6) });
  x.restore();
  // The one that we missed.
  if (m > -0.3) {
    const X = 320, L = 1440, Y = 690;
    text(x, "Useful memories that were shown", X, 580, { font: "Display", size: 50, color: INK, alpha: seg(m, 0, 0.5) });
    const line = seg(m, 0.2, 0.9, E.swing);
    box(x, X, Y - 15, L * line, 30, 6, "#1b3130");
    const fill = seg(m, 0.9, 2.6, E.sine) * 0.556;
    const goal = seg(m, 3.5, 4.0, E.back);
    const miss = seg(m, 4.6, 5.2, E.swing);
    if (miss > 0) {
      x.save(); x.beginPath(); x.rect(X + L * 0.556 + 3, Y - 15, (L * 0.344 - 5) * miss, 30); x.clip();
      x.fillStyle = fade(BAD, 0.25); x.fillRect(X, Y - 15, L, 30);
      x.strokeStyle = BAD; x.lineWidth = 3;
      for (let i = 0; i < 60; i++) { x.beginPath(); x.moveTo(X + L * 0.54 + i * 15, Y + 18); x.lineTo(X + L * 0.54 + i * 15 + 34, Y - 18); x.stroke(); }
      x.restore();
    }
    box(x, X, Y - 15, L * fill, 30, 6, AQUA);
    text(x, `${Math.round(fill * 100)}%`, X + L * fill, Y + 104, { font: "Display", size: 100, color: AQUA, align: "center", alpha: seg(m, 0.9, 1.3) });
    if (goal > 0) move(x, X + L * 0.9, Y, goal, 0, () => { x.fillStyle = INK; x.fillRect(-3, -44, 6, 88); text(x, "Our goal: 90%", 0, 84, { font: "UiM", size: 32, color: INK, align: "center" }); });
    rise(x, "Missed.", X + L * 0.728, Y - 44, { t: m - 4.6, size: 56, align: "center", color: BAD });
    rise(x, "And published.", X, 912, { t: m - 5.4, size: 82, step: 0.14, color: INK });
    text(x, "104 of 187 questions in a sealed test. Wrong notes: 4 of 117.", 320 + 620, 906, { size: 27, color: SOFT, alpha: seg(m, 5.6, 6.2) });
  }
  rise(x, "Synthetic readers. AI judges. Real readers come next.", X0, 1016, { t: r, size: 50, step: 0.1, color: INK, colors: [, , , , AQUA, AQUA, AQUA, AQUA] });
};
const X0 = 320;

/* ---- 7. Back up: the difference ---- */
const TABLE = [
  ["Spoilers", "The model is asked nicely", "The search stops at your page"],
  ["Quotes", "You trust the model", "Checked, word by word"],
  ["Memory", "A summary by the model", "Your exact words, or nothing"],
  ["Mistakes", "You find them yourself", "Measured and published"],
];
const difference = (x, t) => {
  const s = t - V.h1;
  const bye = seg(t, V.h2 - 0.75, V.h2 - 0.2, E.in);
  at(x, 1 - bye, () => {
    x.translate(0, -80 * bye);
    const a = 150, b = 440, c = 1090;
    text(x, "A plain chatbot", b, 218, { font: "Display", size: 58, color: SOFT, alpha: seg(s, -0.1, 0.4) });
    const win = seg(s, 0.4, 1.1, E.out);
    if (win > 0) { lift(x, c - 50, 130, 730, 790 * win, 20, 0.6, 34, "#020808"); box(x, c - 50, 130, 730, 790 * win, 20, AQUA); }
    at(x, seg(s, 0.7, 1.1), () => { logo(x, c + 18, 200, 40, C.teal, "#f7f8f5"); text(x, "Mitro", c + 54, 220, { font: "DisplayM", size: 62, color: C.ink }); });
    TABLE.forEach(([name, them, us], i) => {
      const y = 360 + i * 148, from = 0.9 + i * 0.55;
      const p = seg(s, from, from + 0.5);
      at(x, p, () => {
        thread(x, straight(a, y - 88, c - 60, y - 88), { color: RULE, w: 2.5, head: p });
        text(x, name, a, y, { font: "UiM", size: 36, color: INK });
        text(x, them, b, y, { font: "Display", size: 47, color: SOFT });
      });
      rise(x, us, c, y, { t: s - from - 0.18, font: "Display", size: 45, step: 0.05, color: C.ink });
    });
  });
  const u = t - V.h2;
  const out = { size: 170, step: 0.2, align: "center", leave: 4.65 };
  rise(x, "The model proposes.", W / 2, 420, { ...out, t: u, color: INK, colors: [, MODEL] });
  rise(x, "Code decides.", W / 2, 610, { ...out, t: u - 1.15, color: INK, leave: 3.5 });
  const v = t - V.h3;
  const w = width("Your words stay yours.", "Display", 100);
  at(x, 1 - seg(v, 1.9, 2.3), () => box(x, W / 2 - w / 2 - 14, 726, (w + 28) * seg(v, 0.35, 1.2, E.swing), 116, 10, "#24524f"));
  rise(x, "Your words stay yours.", W / 2, 812, { t: v, size: 100, step: 0.15, align: "center", color: AQUA, leave: 1.95 });
};
const LOGO = { x: W / 2, y: 340, h: 200 };
const leafLine = (side) => trace("M10.5 -10 1 -3.5V10l9.5-6.5z").map(([a, b]) => [LOGO.x + (side * a * LOGO.h) / 20, LOGO.y + (b * LOGO.h) / 20]);
const end = (x, t) => {
  const s = t - 127.9;
  const dawn = seg(s, 0.2, 1.7, E.swing);
  if (dawn > 0) {
    // Out of the water, into the light.
    x.save(); x.beginPath(); x.moveTo(0, 0);
    const level = lerp(-60, H + 60, dawn);
    for (let i = 0; i <= 48; i++) x.lineTo((i / 48) * W, level + 9 * Math.sin(i * 0.42 + t * 2.1) + 5 * Math.sin(i * 0.9 - t * 3));
    x.lineTo(W, 0); x.closePath(); x.clip();
    water(x, t, { drops: [[W / 2, 340, 129.9], [700, 860, 132]] });
    x.restore();
  }
  const w = width("Your words stay yours.", "Display", 100);
  const p = seg(s, 0.1, 1.7, E.line), full = seg(s, 1.6, 2.1, E.soft);
  for (const side of [-1, 1]) thread(x, morph(straight(W / 2 - w / 2, 842, W / 2 + w / 2, 842), leafLine(side), p, { lag: 0.6, swell: 60 }), { color: mix(AQUA, C.teal, dawn), w: 7, alpha: 1 - full });
  if (full > 0) at(x, full, () => logo(x, LOGO.x, LOGO.y, LOGO.h, C.teal, "#f7f8f5", 0.72 + 0.28 * seg(s, 1.6, 2.7, E.spring)));
  rise(x, "Mitro", W / 2, 600, { t: s - 1.9, font: "DisplayM", size: 150, align: "center" });
  rise(x, "Read in English. Ask in English or ten Indian languages.", W / 2, 706, { t: s - 2.3, size: 58, step: 0.06, align: "center" });
  const pill = seg(s, 3.0, 3.6, E.back);
  if (pill > 0) move(x, W / 2, 824, pill, 0, () => {
    const pw = width("mitro-reads.vercel.app", "UiM", 38) + 96;
    lift(x, -pw / 2, -44, pw, 88, 18, 0.35, 20);
    box(x, -pw / 2, -44, pw, 88, 18, C.teal);
    text(x, "mitro-reads.vercel.app", 0, 13, { font: "UiM", size: 38, color: "#fff", align: "center" });
  });
  text(x, "Every test in this film is in the repository, with its failures. Narration: a synthetic voice. Language and speech: Sarvam AI.", W / 2, 1010, { size: 26, align: "center", alpha: 0.85 * seg(s, 3.4, 4.1) });
};

const SCENES = [rule, search, wall, check, memory, proof];
export const draw = (x, t, frame) => {
  const d = depth(t);
  if (t < 129.8) sea(x, t, d);
  const local = (index, scene) => {
    const dy = (index - d) * H;
    if (Math.abs(dy) >= H) return;
    x.save(); x.translate(0, dy); scene(x, t); x.restore();
  };
  if (t < 12.6) {
    const go = seg(t, 12.0, 12.6, E.in);
    at(x, 1 - go, () => { x.translate(0, -go * 300); hook(x, t); });
  }
  if (t > 12.4 && t < 17) local(0, title);
  if (t > 14.9 && t < 119) SCENES.forEach((scene, i) => local(i + 1, scene));
  if (t > 117.4 && t < 129.4) local(0, difference);
  rail(x, t, d);
  if (t >= 127.9) end(x, t);
  finish(x, frame, 0.2 * (1 - seg(t, 128.2, 129.4)));
  const black = seg(t, V.length - 0.5, V.length, E.sine);
  if (black > 0) (x.fillStyle = `rgba(10,24,24,${black})`), x.fillRect(0, 0, W, H);
};
// The moments that move fast get a real motion blur.
export const FAST = [[0, 1.2], [4.6, 6], [8.2, 12.8], [14.9, 16.3, 8], [28.3, 29.2, 8], [30.1, 31.5, 8], [48.1, 49.5, 8], [55.6, 56.6, 8], [66.8, 68.2, 8], [83.6, 85, 8], [99.1, 100.5, 8], [116.8, 118.8, 16], [127.8, 130.2]];

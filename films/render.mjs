// node render.mjs <one|two> <sound.wav> <out.mp4>
// Four processes draw one quarter each. Fast moments get real motion blur: the average of four or more pictures.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createCanvas, H, W } from "./lib/kit.mjs";

const [film, sound, out, part] = process.argv.slice(2);
const { draw, length, FAST } = await import(`./${film}.mjs`);
const FPS = 60, SUB = 4, SHUTTER = 0.5, PARTS = 4;
const total = Math.round(length * FPS);
const run = (cmd, args, stdin = "ignore") => {
  const p = spawn(cmd, args, { stdio: [stdin, "inherit", "inherit"] });
  p.done = new Promise((ok, no) => p.on("close", (c) => (c ? no(new Error(`${cmd} stopped with ${c}`)) : ok())));
  return p;
};

if (part) {
  const i = Number(part);
  const [from, to] = [i, i + 1].map((n) => Math.round((total * n) / PARTS));
  const [a, b] = [0, 1].map(() => createCanvas(W, H));
  const [xa, xb] = [a, b].map((c) => c.getContext("2d"));
  const enc = run("ffmpeg", ["-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", `${W}x${H}`, "-r", FPS, "-i", "-",
    "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-threads", "1", "-g", "120",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out].map(String), "pipe");
  for (let f = from; f < to; f++) {
    const t = f / FPS;
    const fast = FAST.find(([p, q]) => t >= p && t < q), sub = fast?.[2] ?? SUB;
    if (fast) {
      for (let k = 0; k < sub; k++) {
        draw(xb, t + (k / sub) * (SHUTTER / FPS), f);
        xa.globalAlpha = 1 / (k + 1);
        xa.drawImage(b, 0, 0);
      }
      xa.globalAlpha = 1;
    } else draw(xa, t, f);
    if (!enc.stdin.write(Buffer.from(a.data()))) await new Promise((ok) => enc.stdin.once("drain", ok));
  }
  enc.stdin.end();
  await enc.done;
} else {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mitro-film-"));
  const names = Array.from({ length: PARTS }, (_, i) => path.join(dir, `${i}.mp4`));
  await Promise.all(names.map((n, i) => run(process.execPath, [new URL(import.meta.url).pathname, film, sound, n, i]).done));
  fs.writeFileSync(path.join(dir, "list.txt"), names.map((n) => `file '${n}'`).join("\n"));
  const srt = out.replace(/\.mp4$/, ".srt"), subs = fs.existsSync(srt);
  await run("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(dir, "list.txt"), "-i", sound, ...(subs ? ["-i", srt] : []),
    "-map", "0:v", "-map", "1:a", ...(subs ? ["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"] : []),
    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-t", String(length), "-movflags", "+faststart", out]).done;
  fs.rmSync(dir, { recursive: true });
}

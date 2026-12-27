import { createRequire, stripTypeScriptTypes } from "node:module"; import { readFileSync } from "node:fs"; import http from "node:http";
const [web, mp3] = process.argv.slice(2);
const { chromium } = createRequire(web + "/package.json")("@playwright/test");
const code = stripTypeScriptTypes(readFileSync(web + "/lib/speech.ts", "utf8")).replace('"./api"', '"/api.js"');
const sound = readFileSync(mp3), N = 10, part = Math.ceil(sound.length / N); let asked = 0, gap = 200;
const srv = http.createServer(async (q, r) => {
  if (q.url === "/speech.js") return r.writeHead(200, { "content-type": "text/javascript" }).end(code);
  if (q.url === "/api.js") return r.writeHead(200, { "content-type": "text/javascript" }).end("export const openAudio=(p)=>fetch(p)");
  if (q.url.startsWith("/a")) { asked++; r.writeHead(200, { "content-type": "audio/mpeg" });
    for (let i = 0; i < N; i++) { if (q.url === "/a-cut" && i === 3) return r.destroy(); r.write(sound.subarray(i * part, (i + 1) * part)); await new Promise((d) => setTimeout(d, gap)); }
    return r.end(); }
  r.writeHead(200, { "content-type": "text/html" }).end("<title>t</title>");
}).listen(3188);
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] }); const p = await b.newPage();
await p.goto("http://localhost:3188/");
for (const wait of [200, 600]) { gap = wait;
console.log("gap", wait, JSON.stringify(await p.evaluate(async (w) => {
  const { speechOf } = await import("/speech.js"); const t = performance.now(), log = [], ms = () => Math.round(performance.now() - t);
  const f = await fetch("/a-raw" + w); const rd = f.body.getReader(); const parts = []; for (let x = await rd.read(); !x.done; x = await rd.read()) parts.push([ms(), x.value.length]);
  const t2 = performance.now(), m2 = () => Math.round(performance.now() - t2);
  const a = await speechOf("/a-t" + w, "w"); log.push(["element", m2()]);
  for (const e of ["loadedmetadata", "canplay", "playing", "waiting", "stalled"]) a.addEventListener(e, () => log.push([e, m2(), a.buffered.length ? +a.buffered.end(0).toFixed(2) : 0]));
  a.play().then(() => log.push(["play()", m2()])); while (!(a.currentTime > 0)) await new Promise((d) => setTimeout(d, 10)); log.push(["sound", m2(), a.readyState]);
  a.pause(); return { parts: parts.slice(0, 4), log };
}, wait))); }
await b.close(); srv.close(); process.exit(0);

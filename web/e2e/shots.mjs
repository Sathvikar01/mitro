// Takes a picture of every page in every important width, against the mocked provider.
//
//   node e2e/shots.mjs <folder> [site] [only: comma list of page names] [widths]
//
// It also reports pages that are wider than the screen.
import { mkdir } from "node:fs/promises";
import path from "node:path";

import { chromium } from "@playwright/test";

const [folder, site = "http://127.0.0.1:3010", only = "", chosen = ""] = process.argv.slice(2);
const shots = path.resolve(folder);
await mkdir(shots, { recursive: true });

const WIDTHS = chosen ? chosen.split(",").map(Number) : [390, 820, 1440];
const theme = process.env.SHOT_THEME ?? "light";
const PAGES = {
  landing: { path: "/", who: null },
  "sign-in": { path: "/sign-in", who: null },
  welcome: { path: process.env.SHOT_HOME ?? "/today", who: "new" },
  today: { path: process.env.SHOT_HOME ?? "/today", who: "reader" },
  "today-kannada": { path: process.env.SHOT_HOME ?? "/today", who: "kannada" },
  library: { path: "/library", who: "reader" },
  reader: { path: "/read/a11ce000-0000-4000-8000-000000000000", who: "reader", full: false },
  memory: { path: "/memory", who: "reader" },
  history: { path: "/history", who: "reader" },
  settings: { path: "/settings", who: "reader" },
  connections: { path: "/connections", who: "reader" },
  missing: { path: "/no-such-page", who: null },
};
const wanted = Object.entries(PAGES).filter(([name]) => !only || only.split(",").includes(name));

// The water needs a graphics card. Without one the page shows a flat colour, and that is right too.
const browser = await chromium.launch({
  args: process.env.SHOT_GPU ? [`--use-angle=${process.env.SHOT_GPU}`, "--enable-gpu"] : [],
});
let wide = 0;
async function takeAll(width) {
  const signedIn = new Map();
  for (const [name, { path: where, who, full = !process.env.SHOT_MOTION }] of wanted) {
    if (!signedIn.has(who)) {
      const context = await browser.newContext({
        baseURL: site,
        viewport: { width, height: width < 700 ? 844 : width < 1100 ? 1180 : 900 },
        hasTouch: width < 1100,
        reducedMotion: process.env.SHOT_MOTION ? "no-preference" : "reduce",
      });
      await context.addInitScript((value) => localStorage.setItem("theme", value), theme);
      const page = await context.newPage();
      if (who) {
        await page.goto("/sign-in");
        await page.getByLabel("Email").fill(`${who}@example.test`);
        await page.getByLabel("Password").fill("long-enough");
        await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
        await page.waitForURL(/library|today/);
      }
      signedIn.set(who, page);
    }
    const page = signedIn.get(who);
    await page.goto(where);
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.fonts.ready);
    if (process.env.SHOT_MOTION) await page.waitForTimeout(2500);
    const over = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    if (over > 0) {
      wide += 1;
      console.log(`WIDE ${name} at ${width}: ${over} px`);
    }
    await page.screenshot({ path: path.join(shots, `${name}-${width}.png`), fullPage: full });
  }
}
await Promise.all(WIDTHS.map(takeAll));
await browser.close();
console.log(`${wanted.length * WIDTHS.length} pictures in ${shots}, ${wide} too wide`);
process.exit(wide ? 1 : 0);

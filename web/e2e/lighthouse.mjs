// Lighthouse on the mocked site, signed in. Lighthouse is not a dependency of the app:
//   npm i --prefix <folder> lighthouse
//   node e2e/lighthouse.mjs <site> <folder> [mobile|desktop] [path …]
// Each line is the run with the middle performance score of three. The first visit is not counted:
// it includes the start of the graphics process of a new browser.
import path from "node:path";
import { pathToFileURL } from "node:url";

import { chromium } from "@playwright/test";

const [site, folder, form = "mobile", ...asked] = process.argv.slice(2);
const at = path.resolve(folder, "node_modules/lighthouse/core/index.js");
const { default: lighthouse, desktopConfig } = await import(pathToFileURL(at));
const ALICE = "/read/a11ce000-0000-4000-8000-000000000000";
const pages = asked.length ? asked : ["/", "/sign-in", "/today", "/library", ALICE];

const port = 9300 + Math.floor(Math.random() * 500);
const profile = path.resolve(folder, `profile-${port}`);
const context = await chromium.launchPersistentContext(profile, {
  channel: "chromium",
  args: [`--remote-debugging-port=${port}`],
});
const warm = await context.newPage();
await warm.goto(site);
await warm.waitForTimeout(3000);
await warm.close();
let inside = false;
for (const page of pages) {
  if (!inside && !["/", "/sign-in"].includes(page)) {
    const tab = await context.newPage();
    await tab.goto(`${site}/sign-in`);
    await tab.getByLabel("Email").fill("reader@example.test");
    await tab.getByLabel("Password").fill("long-enough");
    await tab.getByRole("main").getByRole("button", { name: "Sign in" }).click();
    await tab.waitForURL((url) => url.pathname !== "/sign-in");
    await tab.close();
    inside = true;
  }
  const runs = [];
  for (let i = 0; i < 3; i++) {
    const { lhr } = await lighthouse(
      site + page,
      {
        port,
        output: "json",
        logLevel: "error",
        disableStorageReset: true,
        maxWaitForLoad: 15_000,
      },
      form === "desktop" ? desktopConfig : undefined,
    );
    runs.push(lhr);
  }
  runs.sort((a, b) => a.categories.performance.score - b.categories.performance.score);
  const lhr = runs[1];
  const score = (name) => Math.round((lhr.categories[name]?.score ?? 0) * 100);
  const time = (name) => lhr.audits[name].displayValue;
  console.log(
    form,
    page.slice(0, 12).padEnd(12),
    `perf ${score("performance")} (${runs.map((run) => Math.round(run.categories.performance.score * 100)).join(" ")}) a11y ${score("accessibility")} best ${score("best-practices")} seo ${score("seo")}`,
    `LCP ${time("largest-contentful-paint")} TBT ${time("total-blocking-time")} CLS ${time("cumulative-layout-shift")}`,
    Object.values(lhr.audits)
      .filter((a) => a.score === 0 && ["binary", "metricSavings"].includes(a.scoreDisplayMode))
      .map((a) => a.id)
      .join(" "),
  );
}
await context.close();

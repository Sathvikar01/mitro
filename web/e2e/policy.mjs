// Does the content policy stop what it must stop, in a real browser? Free. The journeys prove the
// other half: they fail on each console error, so also when the policy stops a part of Mitro.
//
//   node e2e/policy.mjs [site]
import { createServer } from "node:http";

import { chromium } from "@playwright/test";

const site = process.argv[2] ?? "http://127.0.0.1:3010";
// Another site that would let Mitro use its script and its data, and that shows Mitro in a frame.
const other = createServer((request, response) => {
  response.setHeader("access-control-allow-origin", "*");
  const script = request.url === "/x.js";
  response.setHeader("content-type", script ? "text/javascript" : "text/html");
  response.end(script ? "window.foreign = true" : `<iframe src="${site}/"></iframe>`);
});
await new Promise((ready) => other.listen(0, "127.0.0.1", ready));
const elsewhere = `http://127.0.0.1:${other.address().port}`;

const browser = await chromium.launch();
const results = {};
try {
  const page = await browser.newPage();
  await page.goto(site);
  const inside = await page.evaluate(async (from) => {
    const script = document.createElement("script");
    script.src = `${from}/x.js`;
    const ran = new Promise((done) => {
      script.onload = () => done(true);
      script.onerror = () => done(false);
    });
    document.head.append(script);
    const fetched = await fetch(from).then(
      () => true,
      () => false,
    );
    return { script: (await ran) || "foreign" in window, fetched };
  }, elsewhere);
  results["a script of another site does not run"] = !inside.script;
  results["a page cannot send data to another site"] = !inside.fetched;

  const outside = await browser.newPage();
  await outside.goto(elsewhere);
  const frame = outside.frames()[1];
  results["another site cannot show Mitro in a frame"] =
    frame !== undefined && !(await frame.content()).includes("Mitro");
} finally {
  await browser.close();
  other.close();
}
for (const [what, held] of Object.entries(results))
  console.log(`${held ? "ok  " : "FAIL"} ${what}`);
if (Object.values(results).includes(false)) process.exitCode = 1;

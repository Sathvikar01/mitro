// Records the movement of the site: the landing page, a book that opens, and the change of light.
//   node e2e/motion.mjs <folder> [site]
import { mkdir, rename } from "node:fs/promises";
import path from "node:path";

import { chromium } from "@playwright/test";

const [folder, site = "http://127.0.0.1:3010"] = process.argv.slice(2);
const out = path.resolve(folder);
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  args: process.env.SHOT_GPU ? [`--use-angle=${process.env.SHOT_GPU}`, "--enable-gpu"] : [],
});
const size = { width: 1280, height: 800 };
const film = async (name, act) => {
  const context = await browser.newContext({
    baseURL: site,
    viewport: size,
    recordVideo: { dir: out, size },
  });
  const page = await context.newPage();
  await act(page, (label) => page.screenshot({ path: path.join(out, `${name}-${label}.png`) }));
  await context.close();
  await rename(await page.video().path(), path.join(out, `${name}.webm`));
};
const scroll = async (page, to, steps = 60) => {
  for (let i = 1; i <= steps; i++) {
    await page.evaluate((y) => window.scrollTo(0, y), (to * i) / steps);
    await page.waitForTimeout(30);
  }
};
await film("landing", async (page, shot) => {
  await page.goto("/");
  for (const at of [1, 2, 3, 4]) {
    await page.waitForTimeout(600);
    await shot(`first${at}`); // The line is drawn, and then the question and its answer come.
  }
  const all = await page.evaluate(() => document.body.scrollHeight - innerHeight);
  await scroll(page, all, 40);
  await shot("end");
});
await film("app", async (page, shot) => {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("reader@example.test");
  await page.getByLabel("Password").fill("long-enough");
  await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/today/);
  await page.waitForTimeout(2500);
  await page.getByRole("link", { name: "Continue reading" }).click();
  for (const at of [1, 2, 3, 4, 5, 6]) {
    await page.waitForTimeout(150);
    await shot(`open${at}`);
  }
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: "Focus on the book" }).click();
  await page.waitForTimeout(900);
  await shot("focus");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(700);
});
await browser.close();

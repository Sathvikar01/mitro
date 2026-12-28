// NOT UPDATED for the redesign (feature/premium-ui): names and paths here are from the earlier
// pages, so most steps fail. e2e/journeys.mjs covers the same journeys with a mocked backend.
//
// Walks through the real app in a real browser, on desktop and on a phone size, and takes the
// screenshots in docs/screenshots. It uses synthetic accounts and paid Sarvam calls.
// E2E_DEMO is the account of scripts/demo_history.py. With it, the companion pages run too.
//
//   E2E_ACCOUNT='{"email":"…","password":"…"}' node e2e/walk.mjs [url] [wav for the microphone]
import { mkdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { chromium, devices } from "@playwright/test";

if (!process.env.E2E_ACCOUNT && !process.env.E2E_DEMO) {
  console.log(
    "Set E2E_ACCOUNT or E2E_DEMO, or there is nothing to test. See the top of this file.",
  );
  process.exit(1);
}
const url = process.argv[2] ?? "http://localhost:3000";
const voice = process.argv[3];
const account = JSON.parse(process.env.E2E_ACCOUNT ?? "null");
const demo = JSON.parse(process.env.E2E_DEMO ?? "null");
const shots = path.resolve(import.meta.dirname, "../../docs/screenshots");
await mkdir(shots, { recursive: true });

const THOUGHT = "When Alice runs after the Rabbit, I think of running after the last bus home.";

const results = [];
const stopped = new Set();
const pages = new Map(); // The open page of each group: groups run side by side.
async function step(name, run) {
  const group = name.split(":")[0];
  if (stopped.has(group)) {
    results.push(false);
    console.log("SKIP", name);
    return;
  }
  const began = Date.now();
  try {
    await run();
    results.push(true);
    console.log("PASS", name, `${Date.now() - began} ms`);
  } catch (error) {
    results.push(false);
    console.log("FAIL", name, String(error).slice(0, 500), "…", String(error).slice(-500));
    const page = pages.get(group);
    const picture = path.join(tmpdir(), `walk-failed-${results.length}.png`);
    await page?.screenshot({ path: picture }).then(
      () => console.log("  picture:", picture),
      () => undefined,
    );
    if (/sign in|open Alice/.test(name)) stopped.add(group); // The next steps need this one.
  }
}
const expect = (condition, message) => {
  if (!condition) throw new Error(message);
};

const browser = await chromium.launch({
  args: [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    "--autoplay-policy=no-user-gesture-required",
    ...(voice ? [`--use-file-for-fake-audio-capture=${voice}%noloop`] : []),
  ],
});

async function open(group, options) {
  const context = await browser.newContext({ baseURL: url, ...options });
  const page = await context.newPage();
  pages.set(group, page);
  page.setDefaultTimeout(12_000);
  const problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(`${message.text()} ${message.location().url}`);
  });
  return { context, page, problems };
}

async function signIn(page, reader = account) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(reader.email);
  await page.getByLabel("Password").fill(reader.password);
  await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/library");
}

/** Select words inside one passage, the way a mouse does. */
async function select(page, words) {
  await page.evaluate((text) => {
    for (const element of document.querySelectorAll("[data-passage]")) {
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const start = node.data.indexOf(text);
        if (start < 0) continue;
        element.scrollIntoView({ block: "center" });
        const range = document.createRange();
        range.setStart(node, start);
        range.setEnd(node, start + text.length);
        const selection = getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        return;
      }
    }
    throw new Error(`Not on the page: ${text}`);
  }, words);
  await page.getByRole("toolbar", { name: "Selected text" }).waitFor();
}
const pick = (page, name) =>
  page.getByRole("toolbar", { name: "Selected text" }).getByRole("button", { name }).click();
const shot = (page, name) =>
  page.screenshot({ path: path.join(shots, `${name}.png`), animations: "disabled" });
const saved = (page) =>
  page.waitForResponse((r) => r.url().includes("/progress") && r.request().method() === "PUT");
const overflow = (page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

async function desktop() {
  const { context, page, problems } = await open("desktop", {
    viewport: { width: 1360, height: 860 },
  });
  await step("desktop: landing page", async () => {
    await page.goto("/");
    await page.getByRole("heading", { name: /Read in English/ }).waitFor();
    await page.evaluate(() => document.fonts.ready);
    await shot(page, "landing-desktop");
  });
  await step("desktop: signed-out reader is sent to sign in", async () => {
    await page.goto("/library");
    await page.waitForURL("**/sign-in?next=%2Flibrary");
  });
  await step(
    "desktop: a click before the scripts are ready keeps the password private",
    async () => {
      const early = await context.newPage();
      await early.route(/\.js(\?|$)/, (route) => route.abort());
      await early.goto("/sign-in", { waitUntil: "domcontentloaded" });
      await early.getByLabel("Email").fill("early@example.com");
      await early.getByLabel("Password").fill("not-a-real-one");
      const sent = early.waitForRequest((request) => request.isNavigationRequest());
      await early.getByRole("main").getByRole("button", { name: "Sign in" }).click();
      const request = await sent;
      expect(request.method() === "POST", "the form was not sent with POST");
      expect(!request.url().includes("password"), "the password is in the address");
      await early.close();
    },
  );
  await step("desktop: sign in and library", async () => {
    await signIn(page);
    await page.getByRole("link", { name: /Alice/ }).first().waitFor();
    await shot(page, "library-new-reader");
  });
  await step("desktop: open Alice, scroll, place is saved", async () => {
    await page.getByRole("link", { name: /^Start: Alice/ }).click();
    await page.getByText("Alice was beginning to get very tired").waitFor();
    const save = saved(page);
    await page.mouse.move(500, 500);
    await page.mouse.wheel(0, 500);
    expect((await save).ok(), "progress was refused");
  });
  await step("desktop: highlight and note", async () => {
    await select(page, "when suddenly a White Rabbit with pink eyes ran close by her");
    await shot(page, "reader-selection");
    await pick(page, "Note");
    await page
      .getByRole("textbox", { name: "Your note" })
      .fill("The story starts here, with one odd detail.");
    await page.getByRole("button", { name: "Save note" }).click();
    await page.getByRole("complementary").getByText("one odd detail").waitFor();
  });
  await step("desktop: Kannada voice question about an English passage", async () => {
    await select(
      page,
      "Alice was beginning to get very tired of sitting by her sister on the bank, and of having nothing to do",
    );
    await pick(page, "Ask");
    const panel = page.getByRole("region", { name: "Ask Mitro" });
    await panel.getByLabel("Answer in").selectOption("kn");
    await panel.getByRole("button", { name: "Speak" }).click();
    await page.waitForTimeout(3600); // The recorded question is about three seconds long.
    await panel.getByRole("button", { name: /^Stop/ }).click();
    await panel.getByText("This is what Mitro heard").waitFor();
    const heard = await panel.getByRole("textbox", { name: "Your question" }).inputValue();
    console.log("  heard:", heard);
    expect(/[\u0c80-\u0cff]/.test(heard), "the transcript is not Kannada");
    const audio = page.waitForResponse((r) => r.url().endsWith("/audio"));
    await panel.getByRole("button", { name: "Ask", exact: true }).click();
    await panel.getByRole("heading", { name: "From the book" }).waitFor();
    const spoken = await audio;
    expect(spoken.ok() && spoken.headers()["content-type"] === "audio/mpeg", "no audio");
    await panel.getByRole("button", { name: "Pause" }).waitFor();
    console.log("  answer:", await panel.locator("p[lang=kn]").innerText());
    await shot(page, "reader-kannada-answer");
  });
  await step("desktop: citation goes to the passage", async () => {
    await page
      .getByRole("region", { name: "Ask Mitro" })
      .getByRole("listitem")
      .getByRole("button")
      .first()
      .click();
    await page.locator("[data-passage].found").waitFor();
    await page.getByRole("button", { name: "Close", exact: true }).click();
  });
  await step("desktop: translate to Hindi keeps the original visible", async () => {
    await select(page, "it had no pictures or conversations in it");
    await pick(page, "Translate");
    const panel = page.getByRole("region", { name: "Ask Mitro" });
    await panel.getByRole("heading", { name: "The original words" }).waitFor();
    await panel.getByRole("button", { name: "Close", exact: true }).click();
  });
  await step("desktop: jump ahead keeps the boundary", async () => {
    await page.getByRole("button", { name: /^Chapters and search/ }).click();
    await page
      .getByRole("navigation", { name: "Chapters" })
      .getByRole("button", { name: /Pig and Pepper/ })
      .waitFor();
    await shot(page, "reader-chapters");
    const save = saved(page);
    await page
      .getByRole("navigation", { name: "Chapters" })
      .getByRole("button", { name: /Pig and Pepper/ })
      .click();
    const place = await (await save).json();
    expect(place.current_seq > place.furthest_seq, "a jump moved the boundary");
    await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
    await page.getByText("You jumped ahead").waitFor();
    await page.getByRole("button", { name: "Close", exact: true }).click();
  });
  await step("desktop: search looks only at the read part", async () => {
    await page.getByRole("button", { name: /^Chapters and search/ }).click();
    const box = page.getByRole("searchbox");
    await box.fill("Cheshire");
    await page.getByText("Not found in the part you read").waitFor();
    await box.fill("rabbit");
    await page.getByRole("dialog").getByRole("listitem").getByRole("button").first().click();
    await page.locator("[data-passage].found").waitFor();
  });
  await step("desktop: reflection", async () => {
    await page.getByLabel(/What stays with you/).fill(THOUGHT);
    await page.getByRole("button", { name: "Save reflection" }).click();
    await page.getByText("Your reflection is saved").waitFor();
  });
  await step("desktop: dark theme and larger text", async () => {
    await page.evaluate(() => scrollTo(0, 0));
    await page.getByRole("button", { name: "Text size and colours" }).click();
    await page.getByRole("button", { name: "Larger text" }).click();
    await page.getByLabel("Dark").check();
    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);
    await shot(page, "reader-dark");
    await page.emulateMedia({ colorScheme: "light" });
    await page.evaluate(() => localStorage.setItem("theme", "light"));
  });
  await step("desktop: resume after reload", async () => {
    await page.goto("/library");
    await page.getByRole("link", { name: "Continue reading" }).waitFor();
    await page.locator(".book-text", { hasText: /\w/ }).waitFor();
    await shot(page, "library-continue");
    await page.getByRole("link", { name: "Continue reading" }).click();
    await page.locator("[data-passage]").first().waitFor();
    await page.getByRole("complementary").getByText("one odd detail").waitFor();
  });
  await step("desktop: a slow save does not lose the place", async () => {
    const slow = "**/progress";
    const leave = [
      () => page.getByRole("link", { name: "Library" }).first().click(),
      () => page.goto("/library"),
    ];
    for (const [i, go] of leave.entries()) {
      const chapter = ["The Pool of Tears", "Advice from a Caterpillar"][i];
      await page.route(slow, async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        await route.continue().catch(() => undefined);
      });
      await page.getByRole("button", { name: /^Chapters and search/ }).click();
      await page
        .getByRole("navigation", { name: "Chapters" })
        .getByRole("button", { name: new RegExp(chapter) })
        .click();
      await page
        .locator("[data-passage]", { hasText: new RegExp(chapter, "i") })
        .first()
        .waitFor();
      await go();
      await page.getByText(new RegExp(`You stopped in .*${chapter}`)).waitFor();
      await page.unroute(slow);
      await page.getByRole("link", { name: "Continue reading" }).click();
      await page
        .locator("[data-passage]", { hasText: new RegExp(chapter, "i") })
        .first()
        .waitFor();
    }
  });
  await step("desktop: import a text file, then delete it", async () => {
    await page.goto("/library");
    await page.getByLabel("Book file").setInputFiles({
      name: "synthetic.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        `Title: A Synthetic Walk\nAuthor: Test Script\n\nCHAPTER ONE\n\nThe lamp was lit at ${Date.now()}.\n\nCHAPTER TWO\n\nThe lamp went out.\n`,
      ),
    });
    await page.waitForURL("**/read/**");
    await page.getByText("The lamp was lit at").waitFor();
    await page.goto("/library");
    await page.getByRole("button", { name: "Delete A Synthetic Walk" }).click();
    await page.getByRole("button", { name: "Delete book" }).click();
    await page
      .getByRole("button", { name: "Delete A Synthetic Walk" })
      .waitFor({ state: "detached" });
  });
  const memory = (words) => page.getByRole("listitem").filter({ hasText: words }).first();
  await step("desktop: Memory shows the reader's words and the proof", async () => {
    await page.goto("/memory");
    const kept = memory(/last bus/);
    await kept.waitFor();
    await kept.getByRole("button", { name: "Why do you remember this?" }).click();
    await kept.getByText("You wrote a reflection").waitFor();
    await kept.getByText(THOUGHT).last().waitFor(); // The words stand above, and in the proof.
  });
  await step("desktop: tell Mitro a wish", async () => {
    await page.getByLabel(/how you like your answers/).fill("Please keep the answers short.");
    await page.getByRole("button", { name: "Remember this", exact: true }).click();
    await page.getByRole("heading", { name: "How you like it" }).waitFor();
    await memory("Please keep the answers short.").waitFor();
  });
  await step("desktop: a question about the reader shows their own words", async () => {
    await page.goto("/library");
    await page.getByRole("link", { name: "Continue reading" }).click();
    await page.locator("[data-passage]").first().waitFor();
    await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
    const panel = page.getByRole("region", { name: "Ask Mitro" });
    await panel.getByLabel("English").check();
    await panel
      .getByRole("textbox", { name: "Your question" })
      .fill("What did I compare the run after the Rabbit with?");
    await panel.getByRole("button", { name: "Ask", exact: true }).click();
    await panel.getByRole("heading", { name: "From your earlier reading" }).waitFor();
    const note = panel.getByRole("link", { name: /bus/ });
    console.log("  note:", await note.innerText());
    await shot(page, "reader-memory-answer");
    await note.click();
    await page.waitForURL("**/history");
    await page.getByText(THOUGHT).first().waitFor();
  });
  await step("desktop: correct a memory", async () => {
    await page.goto("/memory");
    await memory(/last bus/)
      .getByRole("button", { name: /^Change this memory/ })
      .click();
    await page.getByRole("menuitem", { name: "Correct" }).click();
    await page
      .getByRole("textbox", { name: "Your version" })
      .fill("It makes me think of running after a kite, not after a bus.");
    await shot(page, "memory-correct");
    await page.getByRole("button", { name: "Save my version" }).click();
    await memory("running after a kite").waitFor();
    const old = page.locator("details");
    if ((await old.getAttribute("open")) === null) await old.locator("summary").click();
    await page.getByText("You corrected this").waitFor();
    await page.getByText("Mitro now uses your version").waitFor({ state: "detached" });
    await page.screenshot({ path: path.join(shots, "memory.png"), fullPage: true });
  });
  await step("desktop: delete a memory and its earlier version", async () => {
    await memory("running after a kite")
      .getByRole("button", { name: /^Change this memory/ })
      .click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    await page.getByRole("button", { name: "Delete memory" }).click();
    await memory("running after a kite").waitFor({ state: "detached" });
    await page.getByText("You corrected this").waitFor({ state: "detached" });
  });
  await step("desktop: history shows what happened, delete works", async () => {
    await page.goto("/history");
    await page.getByText("asked by voice").waitFor();
    await page.getByText(THOUGHT).waitFor();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(shots, "history.png"), fullPage: true });
    await page.getByRole("button", { name: "Delete this reflection" }).click();
    await page.getByText(THOUGHT).waitFor({ state: "detached" });
  });
  await step("desktop: no errors in the browser console", async () => {
    expect(problems.length === 0, problems.join("\n"));
  });
  await context.close();
}

async function phone() {
  const { context, page, problems } = await open("phone", { ...devices["Pixel 7"] });
  await step("phone: landing page fits", async () => {
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await shot(page, "landing-phone");
    expect((await overflow(page)) <= 0, "the page is wider than the screen");
  });
  await step("phone: sign in, open the second book", async () => {
    await signIn(page);
    await page.getByRole("link", { name: /(Start|Continue): The Home/ }).click();
    await page.locator("[data-passage]").nth(3).waitFor();
    expect((await overflow(page)) <= 0, "the page is wider than the screen");
  });
  await step("phone: select, ask by typing, answer in the sheet", async () => {
    const words = await page.evaluate(() => {
      const long = [...document.querySelectorAll("p[data-passage]")].find(
        (p) => p.textContent.length > 120,
      );
      return long.firstChild.data.slice(0, 90);
    });
    await select(page, words);
    await page.waitForTimeout(400);
    await shot(page, "reader-phone-selection");
    await pick(page, "Ask");
    const panel = page.getByRole("region", { name: "Ask Mitro" });
    await panel
      .getByRole("textbox", { name: "Your question" })
      .fill("What does this sentence mean?");
    await panel.getByLabel("English").check();
    await panel.getByRole("button", { name: "Ask", exact: true }).click();
    await panel.getByRole("button", { name: "Listen" }).waitFor();
    await page.waitForTimeout(400);
    await shot(page, "reader-phone-answer");
  });
  await step("phone: no errors in the browser console", async () => {
    expect(problems.length === 0, problems.join("\n"));
  });
  await context.close();
}

async function phoneMemory() {
  const { context, page, problems } = await open("small phone", { ...devices["Pixel 7"] });
  await step("small phone: sign in, the Memory page fits", async () => {
    await signIn(page);
    await page.goto("/memory");
    await page.getByRole("button", { name: "Why do you remember this?" }).first().click();
    await page.getByText("Looking at your latest reading").waitFor({ state: "detached" });
    await page.evaluate(() => scrollTo(0, 0));
    await shot(page, "memory-phone");
    for (const width of [412, 360, 320]) {
      await page.setViewportSize({ width, height: 800 });
      expect((await overflow(page)) <= 0, `the page is wider than a ${width} px screen`);
    }
  });
  await step("small phone: no errors in the browser console", async () => {
    expect(problems.length === 0, problems.join("\n"));
  });
  await context.close();
}

const SIZES = { desktop: [1280, 860], tablet: [820, 1180], phone: [390, 844], small: [360, 740] };

/** The companion for a reader with a scripted history: the briefing, a plan, links, settings. */
async function companion() {
  const { context, page, problems } = await open("companion", {
    viewport: { width: 1280, height: 860 },
  });
  const full = (name) =>
    page.screenshot({
      path: path.join(shots, `${name}.png`),
      fullPage: true,
      animations: "disabled",
    });
  async function fits(name) {
    for (const [size, [width, height]] of Object.entries(SIZES)) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(250);
      await full(`${name}-${size}`);
      expect((await overflow(page)) <= 0, `${name} is wider than a ${width} px screen`);
    }
    await page.setViewportSize({ width: 1280, height: 860 });
  }
  await step("companion: sign in, the briefing is written", async () => {
    await signIn(page, demo);
    await page
      .getByRole("heading", { name: "Your briefing for today" })
      .waitFor({ timeout: 30_000 });
    await page.getByText("From your own words").first().waitFor();
    await page.evaluate(() => document.fonts.ready);
  });
  // Often no idea passes the checks, and then nothing is shown. Both states are correct.
  const linked = await page
    .getByText("Neither book says it")
    .waitFor({ timeout: 20_000 })
    .then(
      () => true,
      () => false,
    );
  console.log("INFO companion: a link between two books:", linked ? "shown" : "none today");
  await step("companion: the briefing is spoken", async () => {
    await page.getByRole("button", { name: "Listen" }).first().click();
    await page.getByRole("button", { name: "Pause" }).waitFor({ timeout: 20_000 });
    await page.getByRole("button", { name: "Pause" }).click();
  });
  await step("companion: ten minutes become a plan", async () => {
    await page
      .getByRole("textbox", { name: "Tell Mitro about today" })
      .fill("I only have ten minutes today");
    await page.getByRole("button", { name: "Send" }).click();
    await page.getByRole("link", { name: "Start reading" }).waitFor();
  });
  await step("companion: the library fits four screens", () => fits("today"));
  await step("companion: the connections page fits four screens", async () => {
    await page.goto("/connections");
    await page.getByRole("heading", { name: "Connections", level: 1 }).waitFor();
    await page.waitForTimeout(800);
    await fits("connections");
  });
  await step("companion: the settings page fits four screens", async () => {
    await page.goto("/settings");
    await page.getByRole("heading", { name: "Settings", level: 1 }).waitFor();
    await page.waitForTimeout(500);
    await fits("settings");
  });
  const dismiss = async () => {
    await page.goto("/connections");
    await page
      .getByRole("button", { name: /^This does not fit/ })
      .first()
      .click();
    await page.getByText("Neither book says it").waitFor({ state: "detached" });
  };
  if (linked) await step("companion: a connection can be dismissed", dismiss);
  await step("companion: no errors in the browser console", async () => {
    expect(problems.length === 0, problems.join("\n"));
  });
  await context.close();
}

if (account) {
  await Promise.all([desktop(), phone()]);
  await phoneMemory(); // The desktop reader made the memories.
}
if (demo) await companion();
await browser.close();
console.log(`${results.filter(Boolean).length}/${results.length} passed`);
process.exit(results.every(Boolean) ? 0 : 1);

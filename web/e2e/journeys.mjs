// Every journey of the reader in a real browser, against the mocked provider of e2e/mock. It makes
// no paid call. Each group signs in as its own reader, so four groups run side by side.
//
//   node e2e/journeys.mjs [site] [only: a part of a group name] [folder for pictures of failures]
import { mkdir, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { chromium, devices } from "@playwright/test";

import { ALICE as alice } from "./mock/books.mjs";

const [site = "http://127.0.0.1:3010", only = "", folder] = process.argv.slice(2);
const pictures = path.resolve(folder ?? path.join(tmpdir(), "mitro-journeys"));
await mkdir(pictures, { recursive: true });

const ALICE = "/read/a11ce000-0000-4000-8000-000000000000";
const FIRST_PAGE = { book_id: alice.id, passage_id: alice.chapters[0].passages[0].id };
const RABBIT = "when suddenly a White Rabbit with pink eyes ran close by her";
const WIDE = { viewport: { width: 1360, height: 860 } };
const PHONE = devices["Pixel 7"];
const results = [];

const browser = await chromium.launch({
  args: [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    "--autoplay-policy=no-user-gesture-required",
    "--mute-audio",
  ],
});
const expect = (condition, message) => {
  if (!condition) throw new Error(message);
};

/** The browser itself reports a request that a step makes fail. Every other problem stays. */
const forget = (problems, status, where) => {
  const expected = (line) => line.includes(`status of ${status} `) && line.includes(where);
  const others = problems.filter((line) => !expected(line));
  // A busy browser reports the answer some time after the page has shown it.
  if (others.length === problems.length) problems.late.push(expected);
  problems.splice(0, problems.length, ...others);
};

const forgetOffline = (problems) =>
  problems.splice(0, problems.length, ...problems.filter((line) => !line.includes("ERR_FAILED")));

const group = (name, options, run) => name.includes(only) && (() => walk(name, options, run));
async function walk(name, options, run) {
  const context = await browser.newContext({ baseURL: site, ...options });
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  const problems = [];
  problems.late = []; // Expected ones that did not come yet. Each takes away one message.
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(`${message.text()} ${message.location().url}`);
  });
  let broken = false;
  const step = async (what, act) => {
    const label = `${name}: ${what}`;
    if (broken) return void results.push([false, label, "not run"]);
    try {
      await act();
      results.push([true, label]);
    } catch (error) {
      broken = true;
      const picture = path.join(pictures, `${label.replace(/\W+/g, "-")}.png`);
      await page.screenshot({ path: picture }).catch(() => undefined);
      results.push([false, label, `${String(error).slice(0, 700)}\n  ${picture}`]);
    }
  };
  await run({ page, context, step, problems });
  await step("no errors in the browser console", () => {
    for (const expected of problems.late) {
      const at = problems.findIndex(expected);
      if (at >= 0) problems.splice(at, 1);
    }
    expect(problems.length === 0, problems.slice(0, 4).join("\n"));
  });
  await context.close();
}

async function signIn(page, who, next = "") {
  await page.goto(`/sign-in${next && `?next=${encodeURIComponent(next)}`}`);
  await page.getByLabel("Email").fill(`${who}@example.test`);
  await page.getByLabel("Password").fill("long-enough");
  await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(`**${next || "/today"}`);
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
        getSelection().removeAllRanges();
        getSelection().addRange(range);
        return;
      }
    }
    throw new Error(`Not on the page: ${text}`);
  }, words);
  await page.getByRole("toolbar", { name: "Selected text" }).waitFor();
}
const pick = (page, name) =>
  page.getByRole("toolbar", { name: "Selected text" }).getByRole("button", { name }).click();
const focused = (page) => page.evaluate(() => document.activeElement?.textContent.trim());
const panelOf = (page) => page.getByRole("region", { name: "Ask Mitro" });
const button = (page, name) => page.getByRole("button", { name, exact: true });
const saved = (page) =>
  page.waitForResponse((r) => r.url().includes("/progress") && r.request().method() === "PUT");
const fits = async (page, what = "the page") =>
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    `${what} is wider than ${page.viewportSize().width} px`,
  );
const opened = async (page) => {
  await page.locator("[data-passage]").first().waitFor();
  await page.locator('.opening[data-open="true"]').waitFor({ state: "attached" });
};
const chapters = async (page, name) => {
  await page.getByRole("button", { name: /^Chapters and search/ }).click();
  await page.getByRole("searchbox").fill(""); // The panel keeps the last search.
  await page.getByRole("navigation", { name: "Chapters" }).getByRole("button", { name }).click();
};

/** Saves statements of the reader one after the other, as other pages of the app do. */
const state = (page, statements, place = {}) =>
  page.evaluate(
    async ([list, more]) => {
      const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
      for (const statement of list) {
        await fetch("/api/v1/statements", {
          method: "POST",
          headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
          body: JSON.stringify({ statement, ...more, idempotency_key: crypto.randomUUID() }),
        });
        await new Promise((done) => setTimeout(done, 2)); // The mock counts in milliseconds.
      }
    },
    [statements, place],
  );
const thought = (text) => ({ event_type: "REFLECTION_RECORDED", text });
const wish = (value) => ({
  event_type: "PREFERENCE_STATED",
  preference: "in_own_words",
  value,
});

const groups = [
  group("visitor", WIDE, async ({ page, context, step }) => {
    await step("the first view shows a real answer, and it can be heard", async () => {
      await page.goto("/");
      await page.getByRole("heading", { name: /Read in English/ }).waitFor();
      const asked = page.getByText("ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?").first();
      const { y } = await asked.boundingBox();
      expect(y < WIDE.viewport.height, `the question stands at ${y} px`);
      await page.getByRole("button", { name: "Listen in Kannada" }).click();
      await button(page, "Pause").waitFor();
      await button(page, "Pause").click();
    });
    await step("each of the ten languages has its own question, answer and voice", async () => {
      await page.reload(); // The step before has loaded one voice, and a loaded voice stays.
      const tabs = page.getByRole("tab");
      expect((await tabs.count()) === 10, `there are ${await tabs.count()} languages`);
      const seen = new Set();
      for (const tab of await tabs.all()) {
        await tab.click();
        const lang = await tab.getAttribute("lang");
        const words = page.getByRole("tabpanel").locator(`p[lang=${lang}]`);
        await words.nth(1).waitFor();
        seen.add((await words.allInnerTexts()).join());
        const sound = page.waitForResponse((got) => got.url().endsWith(`/voices/${lang}.mp3`));
        await page.getByRole("button", { name: /^Listen in / }).click();
        expect((await sound).ok(), `${lang} has no voice`);
        await button(page, "Pause").waitFor(); // The next tab stops this voice.
      }
      expect(seen.size === 10, `only ${seen.size} answers are different`);
      await tabs.last().focus();
      await page.keyboard.press("ArrowRight"); // From the last tab to the first.
      await page.keyboard.press("Enter");
      await page.getByRole("button", { name: "Listen in Kannada" }).waitFor();
    });
    await step("the visitor stops the water, and the page colour is not here", async () => {
      expect((await page.getByRole("radio").count()) === 0, "the page has a colour choice");
      await page.getByRole("checkbox", { name: "Moving water" }).uncheck();
      await page.reload();
      await page.locator("html[data-still]").waitFor();
    });
    await step("less motion, or a low window, shows the whole promise", async () => {
      const whole = async () => {
        await page.goto("about:blank"); // A new visit starts at the top.
        await page.goto("/");
        const box = await page.getByRole("heading", { name: /Read in English/ }).boundingBox();
        expect(box.y > 50, `the title starts at ${box.y}`);
        await fits(page, "the landing page");
      };
      await page.emulateMedia({ reducedMotion: "reduce" });
      await whole();
      await page.emulateMedia({ reducedMotion: "no-preference" });
      await page.setViewportSize({ width: 844, height: 390 });
      await whole();
      await page.setViewportSize(WIDE.viewport);
    });
    await step("a new visitor starts with an account", async () => {
      await page.getByRole("link", { name: "Start reading" }).first().click();
      await page.getByRole("heading", { name: "Create account" }).waitFor();
    });
    await step("a signed-out reader is sent to sign in, and back", async () => {
      await page.goto("/library");
      await page.waitForURL("**/sign-in?next=%2Flibrary");
      await signIn(page, "reader", "/library");
    });
    await step("a click before the scripts keeps the password private", async () => {
      const early = await context.newPage();
      await early.route(/\.js(\?|$)/, (route) => route.abort());
      await early.goto("/sign-in", { waitUntil: "domcontentloaded" });
      await early.getByLabel("Email").fill("early@example.test");
      await early.getByLabel("Password").fill("not-a-real-one");
      await early.getByRole("main").getByRole("button", { name: "Sign in" }).click();
      await early.waitForTimeout(500);
      expect(!early.url().includes("not-a-real"), "the password is in the address");
      await early.close();
    });
  }),
  group("early click", PHONE, async ({ page, step }) => {
    for (const [name, press] of [
      ["Try demo", () => button(page, "Try demo").click()],
      [
        "Sign in",
        async () => {
          await page.getByLabel("Email").fill("reader@example.test");
          await page.getByLabel("Password").fill("long-enough");
          await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
        },
      ],
    ]) {
      await step(`${name} works when the scripts come later`, async () => {
        await page.goto("/");
        await page.evaluate(() => localStorage.clear());
        const late = async (route) => {
          await new Promise((done) => setTimeout(done, 1500));
          await route.continue();
        };
        await page.route(/\.js(\?|$)/, late);
        await page.goto("/sign-in", { waitUntil: "commit" });
        await press();
        await page.waitForURL("**/today");
        await page.unrouteAll({ behavior: "ignoreErrors" });
      });
    }
  }),
  group("demo access", PHONE, async ({ page, step }) => {
    await step("the demo is also on the page for a new account", async () => {
      await page.goto("/");
      expect((await page.getByText("Try an example").count()) === 0, "the example link is back");
      await page.getByRole("link", { name: "Start reading" }).click();
      await button(page, "Try demo").waitFor();
    });
    await step("judges can enter the sample library without typing credentials", async () => {
      await page.goto("/sign-in");
      const demo = page.getByRole("region", { name: "Demo account" });
      await demo.getByText("reader@example.test").waitFor();
      await demo.getByText("long-enough").waitFor();
      await demo.getByRole("button", { name: "Try demo" }).click();
      await page.waitForURL("**/today");
      await page.getByRole("link", { name: "Continue reading" }).waitFor();
      await page.goto("/library");
      await button(page, "Not started").click();
      await page.getByRole("link", { name: /Start: The Last Ferry/ }).waitFor();
    });
  }),
  group("sign-in", WIDE, async ({ page, step, problems }) => {
    await step("a wrong password is explained", async () => {
      await page.goto("/sign-in");
      await page.getByLabel("Email").fill("reader@example.test");
      await page.getByLabel("Password").fill("wrong-password");
      await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
      await page.getByText("The email or the password is not correct.").waitFor();
      forget(problems, 400, "/auth/v1/token");
    });
    await step("another site is never the next page", async () => {
      await page.goto("/sign-in?next=//other.site");
      await page.getByLabel("Email").fill("reader@example.test");
      await page.getByLabel("Password").fill("long-enough");
      await page.getByRole("main").getByRole("button", { name: "Sign in" }).click();
      await page.waitForURL((url) => url.pathname === "/today" && url.origin === site);
    });
    await step("an unknown address has a page of its own", async () => {
      await page.goto("/no-such-page");
      await page.getByRole("heading", { name: "This page is not in the book" }).waitFor();
      forget(problems, 404, "/no-such-page");
    });
  }),
  group("new reader", WIDE, async ({ page, step }) => {
    await step("creates an account and picks a language", async () => {
      await page.goto("/sign-in?new=1");
      await page.getByLabel("Email").fill("new@example.test");
      await page.getByLabel("Password").fill("long-enough");
      await page.getByRole("button", { name: "Create account" }).click();
      await page.getByRole("heading", { name: /Pick a book/ }).waitFor();
      await page.getByLabel("Mitro answers in").selectOption("kn");
      expect((await page.getByLabel("Mitro answers in").inputValue()) === "kn", "not chosen");
    });
    await step("opens a book, and the place is saved", async () => {
      await page.getByRole("link", { name: /Alice/ }).first().click();
      await opened(page);
      const save = saved(page);
      await page.mouse.move(500, 500);
      await page.mouse.wheel(0, 500);
      expect((await save).ok(), "the place was refused");
    });
    await step("comes home to that book", async () => {
      await page.getByRole("link", { name: "Library" }).first().click();
      await page.goto("/today");
      await page.getByRole("link", { name: "Continue reading" }).waitFor();
    });
  }),
  group("lost chapter", WIDE, async ({ page, step, problems }) => {
    await step("a chapter that does not load says so, and a second try opens it", async () => {
      await page.route("**/chapters/**", (route) => route.fulfill({ status: 404, json: {} }));
      await signIn(page, "new", ALICE);
      await page.getByRole("button", { name: "Try again" }).click({ timeout: 10_000 });
      await page.unroute("**/chapters/**");
      await page.getByRole("button", { name: "Try again" }).click();
      await opened(page);
      forget(problems, 404, "/chapters/");
    });
  }),
  group("marks", WIDE, async ({ page, step }) => {
    await step("highlight with a note stands in the margin", async () => {
      await signIn(page, "new", ALICE);
      await opened(page);
      await select(page, RABBIT);
      await pick(page, "Note");
      await page.getByRole("textbox", { name: "Your note" }).fill("One odd detail.");
      await button(page, "Save note").click();
      // The note in the margin, not the field that still holds the same words.
      await page.getByRole("button", { name: /One odd detail/ }).waitFor();
    });
    await step("a mark can be opened and deleted", async () => {
      await page.locator(".mark[role=button]").first().click();
      await button(page, "Delete highlight").click();
      await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
      await page.locator(".mark[role=button]").waitFor({ state: "detached" });
    });
    await step("the keyboard reaches the tools, and comes back to the words", async () => {
      await select(page, RABBIT);
      await page.keyboard.press("Tab");
      await page.waitForTimeout(400);
      expect((await focused(page)) === "Highlight", `Tab goes to ${await focused(page)}`);
      await page.keyboard.press("Enter");
      const mark = page.locator(".mark[role=button]");
      await mark.waitFor();
      await mark.focus();
      await page.keyboard.press("Space");
      await page.getByRole("textbox", { name: "Your note" }).waitFor();
      await button(page, "Close").click();
      await page.waitForFunction(() => document.activeElement?.matches("[data-passage]"));
    });
    await step("a translation keeps the original words", async () => {
      await select(page, "it had no pictures or conversations in it");
      await pick(page, "Translate");
      const panel = panelOf(page);
      const language = panel.getByRole("button", { name: "हिन्दी" });
      await panel
        .getByRole("heading", { name: "The original words" })
        .or(language)
        .first()
        .waitFor();
      if (await language.isVisible()) await language.click();
      await panel.getByRole("heading", { name: "The original words" }).waitFor();
      await panel.getByRole("button", { name: "Close", exact: true }).click();
    });
  }),
  group("voice", { ...WIDE, permissions: ["microphone"] }, async ({ page, step }) => {
    await step("a spoken question is heard, checked and answered aloud", async () => {
      await signIn(page, "new", ALICE);
      await opened(page);
      await select(page, "Alice was beginning to get very tired of sitting by her sister");
      await pick(page, "Ask");
      const panel = panelOf(page);
      await panel.getByLabel("Answer in").selectOption("kn");
      await panel.getByRole("button", { name: "Speak" }).click();
      await page.waitForTimeout(1500);
      await panel.getByRole("button", { name: /^(Stop|Done)/ }).click();
      await panel.getByText("This is what Mitro heard").waitFor();
      const heard = panel.getByRole("textbox", { name: "Your question" });
      expect(/[\u0c80-\u0cff]/.test(await heard.inputValue()), "the words are not Kannada");
      await heard.fill("ಆಲಿಸ್ ಯಾಕೆ ಬೇಸರಗೊಂಡಳು?"); // The reader corrects them.
      await panel.getByRole("button", { name: "Ask", exact: true }).click();
      await panel.getByRole("heading", { name: "From the book" }).waitFor();
      await panel.getByRole("button", { name: "Pause" }).waitFor();
    });
    await step("the source opens its passage", async () => {
      const panel = panelOf(page);
      await panel.getByRole("listitem").getByRole("button").first().click();
      await page.locator("[data-passage].found").waitFor();
      await panel.getByRole("button", { name: "Close", exact: true }).click();
    });
  }),
  group("no microphone", { ...WIDE, permissions: [] }, async ({ page, step }) => {
    await step("a refused microphone leaves the keyboard", async () => {
      await page.addInitScript(() => {
        navigator.mediaDevices.getUserMedia = () =>
          Promise.reject(new DOMException("refused", "NotAllowedError"));
      });
      await signIn(page, "new", ALICE);
      await opened(page);
      await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
      const panel = panelOf(page);
      await panel.getByRole("button", { name: "Speak" }).click();
      await panel.getByRole("alert").waitFor();
      await panel.getByRole("textbox", { name: "Your question" }).fill("Who is Alice?");
      await panel.getByRole("button", { name: "Ask", exact: true }).click();
      await panel.getByRole("heading", { name: "From the book" }).waitFor();
    });
  }),
  group("place", WIDE, async ({ page, step, problems }) => {
    // The words at the reading line of the app, and how far they are from it later, in pixels.
    const look = () =>
      page.evaluate(() => {
        const at = innerHeight * 0.5;
        const all = [...document.querySelectorAll("[data-passage]")];
        const box = (e) => e.getBoundingClientRect();
        const found = all.filter((e) => box(e).top <= at).at(-1);
        window.kept = { found, share: (at - box(found).top) / box(found).height };
      });
    const stays = async (what) => {
      const by = await page.evaluate(() => {
        const box = window.kept.found.getBoundingClientRect();
        return box.top + box.height * window.kept.share - innerHeight * 0.5;
      });
      expect(Math.abs(by) < 4, `${what} moved the line by ${by} px`);
    };
    await step("a jump ahead does not move the furthest place", async () => {
      await signIn(page, "new", ALICE);
      await opened(page);
      const save = saved(page);
      await chapters(page, /Pig and Pepper/);
      const place = await (await save).json();
      expect(place.current_seq > place.furthest_seq, "the jump moved the furthest place");
      await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
      await page.getByText("You jumped ahead").waitFor();
      await page.getByRole("button", { name: "Close", exact: true }).click();
    });
    await step("search looks only at the part that was read", async () => {
      await page.getByRole("button", { name: /^Chapters and search/ }).click();
      await page.getByRole("searchbox").fill("Cheshire");
      await page.getByText("Not found in the part you read").waitFor();
      await page.getByRole("searchbox").fill("rabbit");
      await page
        .getByRole("dialog")
        .getByRole("listitem")
        .getByRole("button")
        .filter({ hasText: /rabbit/i })
        .first()
        .click();
      await page.locator("[data-passage].found").waitFor();
    });
    await step("a search that fails says so, and the keyboard tries again", async () => {
      await page.getByRole("button", { name: /^Chapters and search/ }).click();
      const drawer = page.getByRole("dialog");
      const words = page.getByRole("searchbox");
      const says = (text) => drawer.getByRole("status").filter({ hasText: text }).waitFor();
      const hits = drawer.getByRole("listitem");
      await words.fill("rabbit");
      await says(/places? in the part you read/);
      expect((await hits.count()) > 0, "no place was found");
      await page.route("**/search?q=hole", (route) => route.abort());
      await words.fill("hole");
      await says("The search did not work.");
      expect((await hits.count()) === 0, "the places of other words are still there");
      await page.unroute("**/search?q=hole");
      let answer;
      await page.route("**/search?q=hole", async (route) => {
        await new Promise((done) => (answer = done));
        await route.continue();
      });
      await words.press("Tab");
      await page.keyboard.press("Enter");
      await says("Searching…");
      answer();
      await says(/places? in the part you read/);
      expect((await words.inputValue()) === "hole", "the words are lost");
      expect(
        await words.evaluate((field) => field === document.activeElement),
        "the keyboard lost its place",
      );
      await page.unroute("**/search?q=hole");
      await page.keyboard.press("Escape");
      await drawer.waitFor({ state: "detached" });
      forgetOffline(problems);
    });
    await step("text size, page colour and the book alone keep the line", async () => {
      await page.mouse.move(500, 500);
      await page.mouse.wheel(0, 900);
      await page.waitForFunction(
        () => {
          const same = window.lastTop === scrollY;
          window.lastTop = scrollY;
          return same;
        },
        null,
        { polling: 400 },
      );
      await page.getByRole("button", { name: "Text and page colour" }).click();
      // Playwright can scroll the page to reach a button in a menu that still opens. A reader
      // cannot do that, so look when the pointer is on the button.
      await button(page, "Larger text").hover();
      await page.waitForTimeout(300);
      await look();
      for (let i = 0; i < 3; i++) await button(page, "Larger text").click();
      await page.waitForTimeout(300);
      await stays("larger text");
      await page.getByRole("radio", { name: "Sepia" }).click();
      await page.locator("html.sepia-paper").waitFor();
      // Nothing can be pressed while the new page colour spreads.
      await page.locator("html[data-light]").waitFor({ state: "detached" });
      await page.keyboard.press("Escape");
      await button(page, "Only the book").click();
      await page.waitForTimeout(700);
      await stays("the book alone");
      expect(await page.locator("header[inert]").count(), "the tools are not hidden");
      await page.keyboard.press("Escape");
      await page.locator("header[inert]").waitFor({ state: "detached" });
    });
    await step("another window size keeps the line", async () => {
      // A tablet has no margin beside the text, but the text itself keeps its width.
      await look();
      await page.setViewportSize({ width: 820, height: WIDE.viewport.height });
      await page.waitForTimeout(400);
      await stays("a tablet window");
      // This one is so narrow that the text gets other lines.
      await page.setViewportSize({ width: 480, height: 1000 });
      await page.waitForTimeout(400);
      await stays("another window size");
      await page.setViewportSize(WIDE.viewport);
      await page.waitForTimeout(400);
      await stays("another window size");
    });
    await step("a reflection is saved", async () => {
      await page.getByLabel(/What stays with you/).fill("I run after buses too.");
      await button(page, "Save reflection").click();
      await page.getByText("Your reflection is saved").waitFor();
    });
    await step("a slow save does not lose the place", async () => {
      await page.route("**/progress", async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 1200));
        await route.continue().catch(() => undefined);
      });
      await chapters(page, /Advice from a Caterpillar/);
      await page.locator("[data-passage]", { hasText: /Advice from a Caterpillar/i }).waitFor();
      await page.getByRole("link", { name: "Library" }).first().click();
      await page.waitForURL((url) => !url.pathname.startsWith("/read"));
      await page.goto("/today");
      await page
        .getByText(/Advice from a Caterpillar/)
        .first()
        .waitFor();
      await page.unroute("**/progress");
      await page.getByRole("link", { name: "Continue reading" }).click();
      await page.locator("[data-passage]", { hasText: /Advice from a Caterpillar/i }).waitFor();
    });
  }),
  group("finding books and notes", WIDE, async ({ page, step }) => {
    await step("the library combines title or author search with reading status", async () => {
      await signIn(page, "reader", "/library");
      const search = page.getByRole("searchbox");
      const alice = page.getByRole("link", { name: /^Continue: Alice/ });
      await search.fill("alice's");
      await alice.waitFor();
      await button(page, "Finished").click();
      await page.getByText("No matching books").waitFor();
      await button(page, "Show all books").click();
      await search.fill("Tagore");
      await page.getByRole("link", { name: /^Continue: The Home/ }).waitFor();
      await alice.waitFor({ state: "detached" });
    });
    await step("journal search can be cleared after an empty result", async () => {
      await page.goto("/memory");
      const search = page.getByRole("searchbox");
      await search.fill("unmatched words");
      await button(page, "Clear the search").click();
      await search.fill("ARGUE");
      await page
        .getByText(/argue with myself/)
        .first()
        .waitFor();
      expect((await search.inputValue()) === "ARGUE", "search text changed");
    });
    await step("history finds a word in an answer and respects filters", async () => {
      await page.goto("/history");
      const search = page.getByRole("searchbox");
      await search.fill("waistcoat");
      await page
        .getByText(/The Rabbit took a watch/)
        .first()
        .waitFor();
      await page.getByText("Sessions", { exact: true }).click();
      await button(page, "Show all history").click();
      expect((await search.inputValue()) === "", "the history query was not cleared");
    });
  }),
  group("mobile book switch", PHONE, async ({ page, step }) => {
    await step("switching updates the open book and briefing", async () => {
      await signIn(page, "reader");
      await page.getByRole("combobox", { name: "Switch book" }).selectOption({ index: 1 });
      await page.getByRole("heading", { name: "Chapter One", exact: true }).waitFor();
      await page.getByText(/You stopped in The Home/).waitFor();
      await fits(page);
    });
  }),
  group("own book", WIDE, async ({ page, step }) => {
    await step("a text file is imported, read and deleted", async () => {
      await signIn(page, "reader", "/library");
      await page.getByLabel("Book file").setInputFiles({
        name: "synthetic.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          "Title: A Synthetic Walk\nAuthor: Test\n\nCHAPTER ONE\n\nThe lamp was lit.\n",
        ),
      });
      await page.waitForURL("**/read/**");
      await opened(page);
      await page.goto("/library");
      const remove = page.getByRole("button", { name: /^Delete / });
      const count = await remove.count().then(async () => {
        await remove.first().waitFor();
        return remove.count();
      });
      await remove.first().click();
      await button(page, "Delete book").click();
      await page.waitForFunction(
        (n) => document.querySelectorAll('button[aria-label^="Delete "]').length < n,
        count,
      );
    });
    await step("a long book is finished after a jump to its last chapter", async () => {
      const lines = Array.from({ length: 150 }, (_, i) => `Line ${i + 1} of the long walk.`);
      await page.getByLabel("Book file").setInputFiles({
        name: "long.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          `Title: A Long Walk\nAuthor: Test\n\nCHAPTER ONE\n\n${lines.join("\n\n")}\n\nCHAPTER TWO\n\nHome.\n`,
        ),
      });
      await page.waitForURL("**/read/**");
      await opened(page);
      const jumped = saved(page);
      await chapters(page, /CHAPTER TWO/);
      expect((await (await jumped).json()).furthest_seq === 1, "the jump moved the furthest place");
      const finished = page.waitForResponse(
        async (r) => r.url().includes("/progress") && Boolean((await r.json()).completed_at),
      );
      await button(page, "I have finished this book").click();
      await finished;
      await page.getByText("You have read the whole book.").waitFor();
      await page.reload();
      await opened(page);
      await page.getByText("You have read the whole book.").waitFor();
    });
    await step("a finished book starts again, or goes on where the reader was", async () => {
      const again = page.getByRole("link", { name: "Read again from the start: A Long Walk" });
      const back = page.getByRole("link", { name: "Go back to CHAPTER TWO: A Long Walk" });
      await page.goto("/library");
      await back.waitFor();
      const restarted = saved(page);
      await again.click();
      await opened(page);
      await page.getByRole("heading", { name: "CHAPTER ONE" }).waitFor();
      const place = await (await restarted).json();
      expect(place.current_seq === 1, "the place is not the first page");
      expect(place.completed_at && place.furthest_seq > 150, "the end of the book is lost");
      await page.waitForURL((url) => !url.search);
      const jumped = saved(page);
      await chapters(page, /CHAPTER TWO/);
      await jumped;
      await page.reload(); // This does not start the book a third time.
      await page.getByText("Home.", { exact: true }).waitFor();
      await page.goto("/library");
      await back.click();
      await opened(page);
      await page.getByText("Home.", { exact: true }).waitFor();
    });
  }),
  group("briefing", WIDE, async ({ page, step, problems }) => {
    const briefing = page.getByRole("region", { name: /^Your briefing/ });
    const listen = button(page, "Listen");
    await step("is complete, and its sound plays and pauses", async () => {
      await signIn(page, "reader");
      await briefing.getByText("You stopped in").waitFor();
      await listen.click();
      await button(page, "Pause").click();
      await listen.waitFor();
    });
    await step("a wrong memory is corrected there", async () => {
      await briefing.getByRole("button", { name: "Correct this" }).click();
      const version = page.getByLabel("What Mitro remembers");
      expect(/argues with themselves/.test(await version.inputValue()), "the memory is not there");
      await version.fill("I argue only when I am tired.");
      await button(page, "Save my version").click();
      await briefing.getByText("only when I am tired").waitFor();
    });
    await step("another open book has its own briefing", async () => {
      await page.getByRole("button", { name: /^Briefing for The Home/ }).click();
      await briefing.getByText(/You stopped in The Home/).waitFor();
      await page.getByRole("button", { name: /^Briefing for Alice/ }).click();
      await briefing.getByText(/You stopped in Alice/).waitFor();
    });
    await step("hides with the focus kept, and comes back", async () => {
      await button(page, "Hide for today").click();
      await page.locator("#show-briefing:focus").waitFor();
      await page.reload();
      await page.locator("#show-briefing").click();
      await briefing.waitFor();
    });
    await step("ten minutes become a plan", async () => {
      await page
        .getByRole("textbox", { name: "Tell Mitro about today" })
        .fill("I only have ten minutes today");
      await button(page, "Send").click();
      await page
        .getByText(/10 minutes/)
        .first()
        .waitFor();
    });
    await step("a lost sound leaves the text", async () => {
      await page.route("**/briefings/*/audio", (route) => route.fulfill({ status: 503 }));
      await page.reload();
      await listen.click();
      await page.getByText(/still read the text/).waitFor();
      await page.unroute("**/briefings/*/audio");
      forget(problems, 503, "/audio");
    });
  }),
  ...Object.entries({
    en: {
      listen: "Listen",
      position: "Place in the briefing",
      correct: "Correct this",
      remembers: "What Mitro remembers",
      save: "Save my version",
      scene: "Add the last scene",
      failed: "Mitro took too long.",
      hide: "Hide for today",
      show: "Show it again",
    },
    kn: {
      listen: "ಕೇಳಿ",
      position: "ಸಾರಾಂಶದಲ್ಲಿ ಜಾಗ",
      correct: "ಇದನ್ನು ಸರಿಪಡಿಸಿ",
      remembers: "Mitro ನೆನಪಿಟ್ಟುಕೊಂಡದ್ದು",
      save: "ನನ್ನ ಮಾತನ್ನು ಉಳಿಸಿ",
      scene: "ಕೊನೆಯ ದೃಶ್ಯ ಸೇರಿಸಿ",
      failed: "ಏನೋ ಸರಿಯಾಗಲಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
      hide: "ಇವತ್ತಿಗೆ ಮರೆಮಾಡಿ",
      show: "ಮತ್ತೆ ತೋರಿಸಿ",
    },
    hi: {
      listen: "सुनें",
      position: "ब्रीफ़िंग में जगह",
      correct: "इसे सुधारें",
      remembers: "Mitro को क्या याद है",
      save: "मेरी बात सेव करें",
      scene: "पिछला दृश्य जोड़ें",
      failed: "कुछ काम नहीं किया। फिर कोशिश करें।",
      hide: "आज के लिए छिपाएँ",
      show: "फिर से दिखाएँ",
    },
  }).map(([language, words]) =>
    group(`briefing labels ${language}`, PHONE, async ({ page, step, problems }) => {
      const briefing = page.locator(`section[aria-labelledby="briefing"][lang="${language}"]`);
      await step("the briefing and its controls have one language", async () => {
        await signIn(page, "reader", "/settings");
        const answers = page.getByLabel("Mitro answers and briefs you in");
        await answers.and(page.locator(":enabled")).waitFor();
        if (language !== "en") {
          await answers.selectOption(language);
          await page.getByText("Saved", { exact: true }).waitFor();
        }
        await page.goto("/today");
        await page
          .getByRole("button", { name: words.listen, exact: true })
          .locator(`xpath=ancestor::div[@lang="${language}"]`)
          .waitFor();
        await page
          .locator(`div[lang="${language}"]`)
          .getByRole("slider", { name: words.position })
          .waitFor();
        await fits(page, "the briefing");
        const english = await briefing.evaluate((section) => {
          const copy = section.cloneNode(true);
          for (const part of copy.querySelectorAll('[lang="en"]')) part.remove();
          return copy.innerText;
        });
        const other = english.replace(/Mitro|AI|Alice.s Adventures in Wonderland/g, "");
        if (language !== "en")
          expect(!/[a-z]{3}/i.test(other.replace(/“.*?”/g, "")), `English is left: ${english}`);
      });
      await step("a memory is corrected in it, and the reader's words stay", async () => {
        await briefing.getByRole("button", { name: words.correct }).click();
        const dialog = page.getByRole("dialog");
        const version = dialog.getByLabel(words.remembers);
        expect((await dialog.getAttribute("lang")) === language, "the dialog has another language");
        await version.fill("I argue only when I am tired.");
        await fits(page, "the correction");
        await dialog.getByRole("button", { name: words.save }).click();
        await briefing
          .locator('[lang="en"]')
          .filter({ hasText: /^I argue only when I am tired\.$/ })
          .waitFor();
      });
      await step("a story part that fails says so in it", async () => {
        await page.getByRole("button", { name: /^Briefing for The Home/ }).click();
        const add = briefing.getByRole("button", { name: words.scene });
        await add.waitFor();
        const code = { code: "model_unavailable", message: "Mitro took too long." };
        await page.route("**/companion/briefing", (route) =>
          route.fulfill({ status: 503, json: { error: code } }),
        );
        await add.click();
        await briefing.getByRole("alert").filter({ hasText: words.failed }).waitFor();
        await page.unroute("**/companion/briefing");
        forget(problems, 503, "/companion/briefing");
        await fits(page, "the problem");
      });
      await step("hides and comes back with the same labels", async () => {
        await briefing.getByRole("button", { name: words.hide }).click();
        await page.getByRole("button", { name: words.show }).click();
        await briefing.waitFor();
      });
    }),
  ),
  group("story so far", WIDE, async ({ page, step }) => {
    const story = page.getByRole("region", { name: "The story so far" });
    await step("tells the newest chapter first, then the missing ones", async () => {
      await signIn(page, "reader");
      await story.getByRole("button", { name: "Tell me the story" }).click();
      await story
        .getByText(/Alice grows/)
        .first()
        .waitFor();
      await story.getByRole("button", { name: "Write the missing chapters" }).click();
      await story
        .getByText(/Alice follows/)
        .first()
        .waitFor();
      await story.getByRole("button").waitFor({ state: "detached" }); // No chapter is missing.
    });
    await step("a quotation opens its page", async () => {
      await story.getByRole("link").first().click();
      await page.waitForURL(/\/read\/.*\?at=\d+/);
      await page.getByText("Your place in the book is kept.").waitFor();
    });
  }),
  group("journal", WIDE, async ({ page, step, problems }) => {
    const entry = (words) => page.getByRole("listitem").filter({ hasText: words }).first();
    // The source and the changes stand behind one button.
    const openPage = async (kept) => {
      const more = kept.getByRole("button", { name: "Source and changes" });
      await more.waitFor();
      if ((await more.getAttribute("aria-expanded")) === "false") await more.click();
      return kept;
    };
    await step("shows the words and where they come from", async () => {
      await signIn(page, "reader", "/memory");
      const kept = await openPage(entry(/argue with myself/));
      await kept.getByRole("listitem").first().waitFor();
    });
    await step("two books with one title have a choice each", async () => {
      const place = await page.evaluate(async () => {
        const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
        const headers = { authorization: `Bearer ${token}` };
        const form = new FormData();
        const file =
          "Title: Alice's Adventures in Wonderland\nAuthor: Retold\n\nCHAPTER ONE\n\nShort.\n";
        form.append("file", new Blob([file], { type: "text/plain" }), "retold.txt");
        const saved = await fetch("/api/v1/books", { method: "POST", headers, body: form });
        const { book } = await saved.json();
        const chapter = await fetch(`/api/v1/books/${book.id}/chapters/1`, { headers });
        return { book_id: book.id, passage_id: (await chapter.json()).passages[0].id };
      });
      await state(page, [thought("This one is too short.")], place);
      await page.reload();
      await entry("This one is too short.").waitFor();
      const choice = page.getByLabel("Pages about");
      await choice.selectOption({ label: "Alice's Adventures in Wonderland, Retold" });
      await entry(/argue with myself/).waitFor({ state: "detached" });
      await entry("This one is too short.").waitFor();
      await choice.selectOption({ label: "Alice's Adventures in Wonderland, Lewis Carroll" });
      await entry(/argue with myself/).waitFor();
      await entry("This one is too short.").waitFor({ state: "detached" });
      await choice.selectOption({ label: "Every book" });
    });
    await step("finds words of the reader and of Mitro in each language", async () => {
      const search = page.getByRole("searchbox", { name: "Find words in your journal" });
      const results = page.getByRole("region", { name: "Pages that were found" });
      const marked = (words) => results.locator("mark", { hasText: words }).first().waitFor();
      await search.fill("PROMISE");
      await results.getByText("No page has these words").waitFor();
      await search.fill("big meeting"); // In the words of the reader.
      await results.getByText("1 page has these words").waitFor();
      await marked("meeting");
      await results
        .getByText(/Alice's Adventures in Wonderland.*The Pool of Tears.*December/)
        .waitFor();
      await search.fill("grandmother"); // Only in the sentence of Mitro.
      await marked("grandmother");
      await search.fill("ಕನ್ನಡಿ");
      await marked("ಕನ್ನಡಿ");
      await search.fill("simple english"); // A version before the one in use.
      await results.getByText("You said something newer").waitFor();
      await page.getByLabel("In use or set aside").selectOption({ label: "In use" });
      await results.getByText("No page has these words").waitFor();
      await button(page, "Clear the search").click();
      await entry(/argue with myself/).waitFor();
      expect((await search.inputValue()) === "", "the search still has its words");
    });
    await step("keeps a wish", async () => {
      await page.getByLabel("Tell Mitro in your own words").fill("Please keep answers short.");
      await page.getByRole("radio", { name: /^Every book/ }).check();
      await button(page, "Remember this").click();
      await entry("Please keep answers short.").waitFor();
    });
    await step("a page is corrected, set aside and deleted", async () => {
      await entry(/argue with myself/)
        .getByRole("button", { name: /^Correct/ })
        .click();
      // The saved sentence is there to change, apart from the words that it comes from.
      const version = page.getByRole("textbox", { name: "What Mitro remembers" });
      const saved = "The reader argues with themselves, like Alice, before a big meeting.";
      expect((await version.inputValue()) === saved, "the saved memory is not in the field");
      await page.getByRole("dialog").getByText("I argue with myself like Alice does").waitFor();
      const save = button(page, "Save my version");
      expect(await save.isDisabled(), "an unchanged version can be saved");

      const mine = saved.replace("themselves", "their cat");
      await version.fill(mine);
      await button(page, "Cancel").click();
      await button(page, "Keep editing").click();
      await page.locator("#your-version:focus").waitFor();
      await page.route("**/correction", (route) => route.fulfill({ status: 503, json: {} }), {
        times: 1,
      });
      await save.click();
      await page.locator("[data-sonner-toast]").first().waitFor();
      expect((await version.inputValue()) === mine, "a failed save lost the changes");
      forget(problems, 503, "/correction");
      await save.click();
      await page.locator("li:focus").filter({ hasText: "their cat" }).waitFor();

      // How it changed: the first words stay, and the sentence that was wrong does not.
      const line = entry(mine).getByRole("region", { name: "How this changed" });
      await line.getByText("You corrected Mitro").waitFor();
      await line.getByText("I argue with myself like Alice does").waitFor();
      await line.getByText("Mitro understood these words wrongly.").waitFor();
      expect(!(await line.getByText(saved).count()), "a wrong sentence is shown as a thought");
      await entry(mine)
        .getByRole("button", { name: /^Stop using/ })
        .click();
      await page.getByText("You took this back").first().waitFor();
      await button(page, "Undo").click();
      await page.getByText("You took this back").first().waitFor({ state: "detached" });
      await entry(mine)
        .getByRole("button", { name: /^Stop using/ })
        .click();
      const again = page.getByRole("button", { name: `Use again: ${mine}` });
      await page.route("**/restoration", (route) => route.fulfill({ status: 503, json: {} }), {
        times: 1,
      });
      await again.click();
      await page.locator("[data-sonner-toast][data-type=error]").first().waitFor();
      forget(problems, 503, "/restoration");
      await page.getByText("You took this back").first().waitFor(); // Nothing changed.
      await again.click();
      await again.waitFor({ state: "detached" });
      await page.locator("li:focus").filter({ hasText: "their cat" }).waitFor();
      await entry(mine)
        .getByRole("button", { name: /^Stop using/ })
        .click();
      await again.waitFor();
      await page
        .locator("details li")
        .filter({ hasText: "their cat" })
        .getByRole("button", { name: /^Delete/ })
        .click();
      await button(page, "Delete page").click();
      await page.getByText("Deleted the page").waitFor();
      expect((await page.getByText(mine).count()) === 0, "the page is still there");
    });
    await step("a correction keeps Hindi and Kannada words", async () => {
      let before = /odd detail/;
      for (const words of ["सफ़ेद खरगोश कहानी की पहली अजीब बात थी।", "ಬಿಳಿ ಮೊಲ ಕಥೆಯ ಮೊದಲ ವಿಚಿತ್ರ ಸಂಗತಿ."]) {
        await entry(before)
          .getByRole("button", { name: /^Correct/ })
          .click();
        await page.getByLabel("What Mitro remembers").fill(words);
        await button(page, "Save my version").click();
        await entry(words).waitFor();
        before = words;
      }
      await entry(before)
        .getByRole("button", { name: /^Correct/ })
        .click();
      const version = page.getByLabel("What Mitro remembers");
      expect((await version.inputValue()) === before, "the Kannada words are not in the field");
      await page.keyboard.press("Escape");
      await version.waitFor({ state: "detached" });
    });
    await step("says why the latest words still wait, and looks again", async () => {
      const answers = ["limited"];
      let asked = 0;
      await page.route("**/memories/consolidation", (route) => {
        asked += 1;
        const outcome = answers.length > 1 ? answers.shift() : answers[0];
        return route.fulfill({ json: { outcome, events: 0, accepted: 0 } });
      });
      const status = (words) => page.getByRole("status").filter({ hasText: words }).waitFor();
      const kept = page.getByRole("listitem").filter({ hasText: "Source and changes" }).first();
      await page.reload();
      await status("reached its limit for now");
      await kept.waitFor(); // The saved pages stay.
      await page.getByLabel("Tell Mitro in your own words").fill("Use easy words.");
      await page.getByRole("radio", { name: /^Every book/ }).check();
      await button(page, "Remember this").click();
      await page.getByText("Mitro has your words").waitFor();
      expect(asked === 1, "a limited journal asked again");
      answers.splice(0, 1, "waiting");
      await page.reload();
      await status("rests for some hours");
      answers.splice(0, 1, "busy", "idle");
      await page.reload();
      await status("still reading your latest words");
      await state(page, [thought("Written by the other run.")], FIRST_PAGE);
      await entry("Written by the other run.").waitFor();
      answers.splice(0, 1, "failed", "done");
      await page.reload();
      await status("could not look at your latest reading");
      await button(page, "Try again").click();
      await button(page, "Try again").waitFor({ state: "detached" });
      await page.unroute("**/memories/consolidation");
    });
    await step("an old page behind 100 newer ones opens from its link", async () => {
      const words = "The first thought of this test.";
      await state(page, [thought(words)], FIRST_PAGE);
      await page.reload();
      await entry(words).waitFor();
      const id = await entry(words).getAttribute("id");
      const many = Array.from({ length: 100 }, (_, n) => thought(`New thought ${n}.`));
      await state(page, many, FIRST_PAGE);
      const open = async (address) => {
        await page.goto("/today");
        await page.goto(`/memory#${address}`);
      };
      await open(id);
      await page.getByRole("heading", { name: "The page you opened" }).waitFor();
      await entry(words).waitFor();
      await button(page, "Show older pages").click();
      await page.getByRole("heading", { name: "The page you opened" }).waitFor({
        state: "detached",
      });
      expect((await page.locator(`[id="${id}"]`).count()) === 1, "the page is there twice");
      await open(crypto.randomUUID());
      await page.getByText("This page was deleted").waitFor();
      forget(problems, 404, "/memories/");
    });
  }),
  group("book journal", WIDE, async ({ page, step }) => {
    const open = page.getByRole("button", { name: "Journal of this book" });
    const sheet = page.getByRole("dialog", { name: "Journal" });
    await step(
      "opens beside the page, and keeps the line, the words and the question",
      async () => {
        await signIn(page, "reader", ALICE);
        await opened(page);
        await button(page, "Ask Mitro").click();
        const question = panelOf(page).getByRole("textbox", { name: "Your question" });
        await question.fill("Is this the same rabbit?");
        const words = await page.evaluate(() => {
          const line = window.innerHeight * 0.4;
          const box = [...document.querySelectorAll("p[data-passage]")];
          const seen = box.find((p) => p.getBoundingClientRect().bottom > line);
          return [...seen.childNodes].find((node) => node.data?.length > 30).data.slice(0, 30);
        });
        await select(page, words);
        const now = () =>
          page.evaluate(() => [Math.round(window.scrollY), document.getSelection().toString()]);
        const before = await now();
        expect(before[1].length > 20, "no words are selected");
        await open.click();
        await sheet.getByText("I argue with myself like Alice does").waitFor();
        await sheet.getByText("Mitro understood: The reader argues with themselves").waitFor();
        await sheet.getByRole("heading", { name: "Your notes" }).waitFor();
        await sheet.getByText("The story starts here, with one odd detail.").last().waitFor();
        expect((await sheet.getByText("ಕನ್ನಡಿ").count()) === 0, "a page about another book is here");
        await button(sheet, "Every book").click();
        await sheet.getByText("ಕನ್ನಡಿ").waitFor();
        await page.keyboard.press("Escape");
        await sheet.waitFor({ state: "detached" });
        await open.and(page.locator(":focus")).waitFor();
        expect(String(await now()) === String(before), `${await now()} was ${before}`);
        expect(
          (await question.inputValue()) === "Is this the same rabbit?",
          "the question is gone",
        );
      },
    );
    await step("leads to the words in the book and back to the line", async () => {
      const line = await page.evaluate(() => window.scrollY);
      await open.click();
      await sheet
        .getByRole("listitem")
        .filter({ hasText: "I argue with myself" })
        .getByRole("button", { name: "The Pool of Tears" })
        .click();
      await sheet.waitFor({ state: "detached" });
      await page.getByText("You ought to be ashamed of yourself").first().waitFor();
      await button(page, "Go to your place").click();
      // The app keeps the passage, not the pixel: one read at half of the window comes back at 22%.
      await page.waitForFunction(
        (y) => Math.abs(window.scrollY - y) < window.innerHeight * 0.3,
        line,
      );
    });
    await step("is away when only the book is there, and opens the whole journal", async () => {
      await button(page, "Only the book").click();
      const away = page.locator('header[inert] [aria-label="Journal of this book"]');
      await away.waitFor({ state: "attached" });
      await button(page, "Show the tools again").click();
      await open.click();
      await sheet.getByRole("link", { name: "Correct or delete in the journal" }).click();
      const about = page.getByRole("combobox", { name: "Pages about" });
      await about.waitFor();
      expect((await about.inputValue()) === ALICE.split("/").at(-1), "another book is chosen");
      await page.getByText("I argue with myself like Alice does").first().waitFor();
      expect((await page.getByText("ಕನ್ನಡಿ").count()) === 0, "a page about another book is here");
    });
  }),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`without memory ${screen}`, use, async ({ page, step }) => {
      const journal = page.getByRole("button", { name: "Journal of this book" });
      const sheet = page.getByRole("dialog", { name: "Journal" });
      const state = page.getByRole("button", { name: /^Without memory/ });
      const panel = panelOf(page);
      const starts = () =>
        page.waitForRequest((r) => r.method() === "POST" && /\/sessions$/.test(r.url()));
      const ask = async (words) => {
        if (use === PHONE) {
          await page.evaluate(() => window.scrollBy(0, -60)); // The button comes with the way back.
          await button(page, "Ask Mitro").click();
        } else await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
        await panel.getByRole("textbox", { name: "Your question" }).fill(words);
        const sent = page.waitForRequest(
          (r) => r.method() === "POST" && /questions$/.test(r.url()),
        );
        await panel.getByRole("button", { name: "Ask", exact: true }).click();
        const headers = (await sent).headers();
        await panel.getByText("Written by AI.").waitFor();
        return headers["x-mitro-memory"];
      };
      await step("the choice starts a new session, and the page shows it", async () => {
        const first = starts();
        await signIn(page, "reader", ALICE);
        expect(!(await first).postDataJSON().without_memory, "the first session has no memory");
        await opened(page);
        await journal.click();
        await sheet.getByText("Mitro remembers this session").waitFor();
        await sheet.getByText("What stays").click();
        await fits(page, "the choice");
        const second = starts();
        await button(sheet, "Read without memory").click();
        expect((await second).postDataJSON().without_memory, "the new session has memory");
        await sheet.getByText("You read without memory").waitFor();
        await page.keyboard.press("Escape");
        await state.waitFor();
        await fits(page);
      });
      await step("an answer uses the book only", async () => {
        expect((await ask("Does Alice argue before a meeting?")) === "off", "no mark was sent");
        await panel.getByText("From the book").waitFor();
        expect(!(await panel.getByText(/^You noted/).count()), "a memory was used");
        await button(panel, "Close").click();
      });
      await step("a reload keeps it, and the reader ends it", async () => {
        const again = starts();
        await page.reload();
        expect((await again).postDataJSON().without_memory, "the reload brought memory back");
        await opened(page);
        await state.click();
        await button(sheet, "Read with memory again").click();
        await sheet.getByText("Mitro remembers this session").waitFor();
        await page.keyboard.press("Escape");
        await state.waitFor({ state: "detached" });
        expect((await ask("Does Alice argue before a meeting?")) === undefined, "a mark was sent");
        await panel.getByRole("button", { name: /^You noted:/ }).waitFor();
      });
      await step("History says which session it was", async () => {
        await page.goto("/history");
        await page.getByText("Without memory. Mitro learns nothing from this").first().waitFor();
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`copy of the journal ${screen}`, use, async ({ page, step }) => {
      const dialog = page.getByRole("dialog", { name: "Save a copy of your journal" });
      await step("the reader sees what is in the copy, and chooses", async () => {
        await signIn(page, "reader", "/memory");
        await button(page, "Save a copy").click();
        await dialog.getByText("3 pages in your copy").waitFor();
        const home = dialog.getByRole("checkbox", { name: /^The Home and the World/ });
        const first = dialog.getByRole("checkbox", { name: /^Alice/ });
        await first.uncheck();
        await dialog.getByText("1 page in your copy").waitFor();
        await first.check();
        // The reader went back in the other book, before the place of the page.
        await dialog.getByRole("radio", { name: /^Only up to where you are now/ }).check();
        await home.waitFor({ state: "detached" });
        await dialog.getByText("2 pages in your copy").waitFor();
        await fits(page, "the choice of the copy");
      });
      await step("the browser saves the chosen pages as a file", async () => {
        const [file] = await Promise.all([
          page.waitForEvent("download"),
          button(dialog, "Save the files").click(),
        ]);
        expect(/^mitro-journal-\d{4}-\d\d-\d\d\.zip$/.test(file.suggestedFilename()), "the name");
        const asked = JSON.parse(await readFile(await file.path(), "utf8"));
        expect(String(asked.book_ids) === alice.id && asked.up_to === "here", "another choice");
        await dialog.waitFor({ state: "hidden" });
      });
    }),
  ),
  group("copy of an empty journal", PHONE, async ({ page, step }) => {
    const dialog = page.getByRole("dialog", { name: "Save a copy of your journal" });
    await step("an empty journal has nothing to save", async () => {
      await signIn(page, "new", "/memory");
      await button(page, "Save a copy").click();
      await dialog.getByText("Your journal has no pages to save yet.").waitFor();
      expect((await button(dialog, "Save the files").count()) === 0, "an empty copy");
    });
  }),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`linked pages ${screen}`, use, async ({ page, step }) => {
      const dialog = page.getByRole("dialog", { name: "Link two pages" });
      const hints = dialog.getByRole("region", { name: "Close in meaning" });
      const linked = page.getByRole("list", { name: "Linked pages" });
      const ARGUES = "The reader argues with themselves, like Alice, before a big meeting.";
      const MIRROR = "The mirror reminds the reader of their grandmother's house.";
      const start = button(page, `Link: ${ARGUES}`);
      await step("Mitro shows a page of another book, but it links nothing itself", async () => {
        await signIn(page, "reader", "/memory");
        await start.click();
        await hints.getByText("They are not linked until you do it").waitFor();
        await fits(page, "the pages to choose");
        await button(dialog, "Cancel").click();
        await dialog.waitFor({ state: "hidden" });
        expect((await linked.count()) === 0, "there is a link that nobody made");
        const back = await start.evaluate((e) => e === document.activeElement);
        expect(back, "the focus did not come back to the button");
      });
      await step("the reader finds the other page and names the link", async () => {
        await start.click();
        await dialog.getByLabel("Find the other page").fill("nothing like this");
        await dialog.getByText("No other page has these words.").waitFor();
        await dialog.getByLabel("Find the other page").fill("grandmother");
        await dialog.getByRole("button", { name: /ಅಜ್ಜಿಯ/ }).click();
        const save = button(dialog, "Link the pages");
        expect(await save.isDisabled(), "a link without a name can be saved");
        await dialog.getByRole("radio", { name: /^In my own words/ }).check();
        expect(await save.isDisabled(), "a link with an empty name can be saved");
        await dialog.getByLabel("Your words for it").fill("Someone who talks to a mirror");
        await fits(page, "the name of the link");
        await save.click();
        await dialog.waitFor({ state: "hidden" });
        await linked.nth(1).waitFor(); // Both pages show it.
        await fits(page, "the linked pages");
      });
      await step("a link leads to the other page and to its place in the book", async () => {
        const id = await start.evaluate((e) => e.closest("li").id);
        const at = page.locator(`[id="${id}"]`);
        await page
          .getByLabel("Pages about")
          .selectOption({ label: "Alice's Adventures in Wonderland" });
        await button(page, `Link: ${MIRROR}`).waitFor({ state: "hidden" });
        await at.getByRole("list", { name: "Linked pages" }).getByRole("link").click();
        const other = page.locator("li.found");
        await other.getByText("Someone who talks to a mirror").waitFor();
        await other.locator('a[href*="?at="]').click();
        await opened(page);
        await page.goto("/memory");
        await linked.nth(1).waitFor();
      });
      await step("a correction keeps the link, and removing it keeps both pages", async () => {
        await button(page, `Correct: ${ARGUES}`).click();
        await page.getByLabel(/^What Mitro/).fill("I talk to myself before a meeting.");
        await button(page, "Save my version").click();
        await page.getByText("Mitro now uses your version").waitFor();
        await linked.nth(1).waitFor();
        await button(page, `Remove link: ${MIRROR}`).click();
        await page.getByText("Removed the link. Both pages stay").waitFor();
        await linked.first().waitFor({ state: "detached" });
        await button(page, `Link: ${MIRROR}`).waitFor();
        await button(page, "Link: I talk to myself before a meeting.").click();
        await dialog.getByRole("region", { name: "Your pages" }).getByText("ಅಜ್ಜಿಯ").waitFor();
        expect((await hints.count()) === 0, "a pair that the reader unlinked is a hint again");
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`pinned wishes ${screen}`, use, async ({ page, problems, step }) => {
      const box = page.getByRole("region", { name: "Pinned" });
      const DAILY = "The reader wants short answers with examples from daily life.";
      const first = () => box.getByRole("listitem").first().innerText();
      await step("the reader pins two wishes and sees the space for them", async () => {
        await signIn(page, "reader", "/memory");
        await box.getByText("0 of 3 wishes, 0 of 600 characters").waitFor();
        await button(page, `Pin: ${DAILY}`).click();
        await box.getByText("1 of 3 wishes, 61 of 600 characters").waitFor();
        await page.getByLabel("Tell Mitro in your own words").fill("Explain with one example.");
        await page.getByRole("radio", { name: /^Every book/ }).check();
        await button(page, "Remember this").click();
        await page.getByRole("button", { name: /^Pin: .*one example/ }).click();
        await box.getByText("2 of 3 wishes").waitFor();
        await fits(page, "the pinned wishes");
      });
      await step("the order changes, and a correction keeps the place", async () => {
        await page.getByRole("button", { name: /^Move up: .*one example/ }).click();
        await page.getByRole("button", { name: /^Move down: .*one example/ }).waitFor();
        await page.reload();
        await box.getByText("2 of 3 wishes").waitFor();
        expect((await first()).startsWith("Explain with one example."), "the order was lost");
        await page.getByRole("button", { name: /^Correct: .*one example/ }).click();
        await page.getByText(/This is pinned, so it can have up to \d+ characters/).waitFor();
        await button(page, "Cancel").click();
      });
      await step("a wish that does not fit is refused before it is saved", async () => {
        const more = ["Use easy words.", "Give me the meaning of old words."];
        await state(page, more.map(wish), {});
        await page.reload();
        await page.getByRole("button", { name: /^Pin: .*easy words/ }).click();
        await box.getByText("3 of 3 wishes").waitFor();
        await page.getByRole("button", { name: /^Pin: .*old words/ }).click();
        await page.getByText("3 wishes are pinned already. Unpin one first.").waitFor();
        await page.getByRole("button", { name: /^Unpin: .*easy words/ }).click();
        await box.getByText("2 of 3 wishes").waitFor();
      });
      await step("a wish that another device deleted does not come back", async () => {
        await page.evaluate(async (text) => {
          const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
          const headers = { authorization: `Bearer ${token}` };
          const list = await (await fetch("/api/v1/memories?part=wishes", { headers })).json();
          const { id } = list.find((memory) => memory.text === text);
          await fetch(`/api/v1/memories/${id}`, { method: "DELETE", headers });
        }, DAILY);
        await page.getByRole("button", { name: /^Move down: .*one example/ }).click();
        await page.getByText("Your pinned wishes changed a moment ago").waitFor();
        await box.getByText("1 of 3 wishes").waitFor();
        forget(problems, 409, "/memories/pins");
        await page.getByRole("button", { name: /^Unpin: / }).click();
        await box.getByText("0 of 3 wishes").waitFor();
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`where a wish counts ${screen}`, use, async ({ page, step }) => {
      const words = page.getByLabel("Tell Mitro in your own words");
      const remember = button(page, "Remember this");
      const where = (name) => page.getByRole("radio", { name });
      await step("the reader chooses the place before a wish is saved", async () => {
        await signIn(page, "reader", "/memory");
        await words.fill("Use long explanations.");
        await page.getByText("Choose first where this counts.").waitFor();
        expect(await remember.isDisabled(), "a wish without a place can be saved");
        await where(/^One book/).check();
        await page.getByText("Choose the book first.").waitFor();
        await page.getByLabel("The book").selectOption(ALICE.split("/").at(-1));
        await fits(page, "the choice");
        await remember.click();
        await page.getByText("Only in Alice's Adventures in Wonderland").first().waitFor();
      });
      await step("a wish for a session goes first in the open book, and it can end", async () => {
        await page.goto(ALICE);
        await opened(page);
        const sheet = page.getByRole("dialog", { name: "Journal" });
        const list = sheet.getByRole("listitem");
        const openWishes = async () => {
          if (use === PHONE) await page.evaluate(() => window.scrollBy(0, -60));
          await page.getByRole("button", { name: "Journal of this book" }).click();
          await sheet.getByText("How you like your answers").click();
          await sheet.getByText("Only in this book").waitFor();
        };
        await openWishes();
        await words.fill("Only one sentence for now.");
        await where(/^Only now/).check();
        await remember.click();
        await sheet.getByText("Only now, until you close this book").waitFor();
        const first = await list.first().innerText();
        expect(first.startsWith("Only one sentence"), `the first wish was ${first}`);
        await fits(page, "the wishes");
        await button(sheet, "End this: Only one sentence for now.").click();
        await sheet.getByText("Only one sentence for now.").waitFor({ state: "detached" });
        await words.fill("Only two sentences for now.");
        await where(/^Only now/).check();
        await remember.click();
        await sheet.getByText("Only two sentences for now.").waitFor();
        await page.reload(); // The session ends, and the wish for the book is there again.
        await opened(page);
        await openWishes();
        expect(!(await sheet.getByText("Only two").count()), "the wish came into a new session");
      });
      await step("only the reader lets a wish count in every book", async () => {
        await page.goto("/memory");
        await page.getByRole("button", { name: /^Use in every book/ }).click();
        await button(page, /^Use in every book/).waitFor({ state: "detached" });
        await page.getByText("In every book").nth(1).waitFor();
        await page
          .getByText("This counts in every book now, Only in")
          .waitFor({ state: "attached" });
        await page.goto("/history");
        await page.getByText("You wanted this for one reading session").waitFor();
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`how a thought changed ${screen}`, use, async ({ page, step }) => {
      const MINE = "I argue with my cat before a big meeting.";
      const sheet = page.getByRole("dialog", { name: "Journal" });
      const line = sheet.getByRole("region", { name: "How this changed" });
      const openJournal = async () => {
        if (use === PHONE) await page.evaluate(() => window.scrollBy(0, -60));
        await page.getByRole("button", { name: "Journal of this book" }).click();
      };
      await step("the open book shows the older words beside the newer ones", async () => {
        await signIn(page, "reader", "/memory");
        await page
          .getByRole("button", { name: /^Correct: The reader argues/ })
          .first()
          .click();
        await page.getByRole("textbox", { name: "What Mitro remembers" }).fill(MINE);
        await button(page, "Save my version").click();
        await page.getByText(MINE).first().waitFor();
        await page.goto(ALICE);
        await opened(page);
        await openJournal();
        await sheet.getByText("How this changed").first().click();
        await line.getByText("You corrected Mitro").waitFor();
        await line.getByText("I argue with myself like Alice does").waitFor();
        await line.getByText(MINE).waitFor();
        await line.getByText("Mitro understood these words wrongly.").waitFor();
        await fits(page, "the versions");
        await page.keyboard.press("Escape");
        await sheet.waitFor({ state: "detached" });
      });
      await step("it stays hidden while the reader is before it", async () => {
        const back = saved(page);
        await chapters(page, /Down the Rabbit/);
        await back;
        const past = saved(page); // Past the note, but before the thought.
        await page.evaluate(() => {
          const all = [...document.querySelectorAll("[data-passage]")];
          const next = all.find((e) => e.textContent.includes("waistcoat-pocket"));
          window.scrollBy(0, next.getBoundingClientRect().top - window.innerHeight * 0.2);
        });
        await past;
        if (use === PHONE) {
          await page.evaluate(() => window.scrollBy(0, -60));
          await button(page, "Ask Mitro").click();
        } else await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
        const panel = panelOf(page);
        await panel.getByRole("radio", { name: /^Only up to/ }).check();
        await button(panel, "Close").click();
        await openJournal();
        await sheet.getByText("You read only up to here").waitFor();
        await sheet.getByText("Your notes").waitFor();
        expect(!(await sheet.getByText(MINE).count()), "a later thought was shown");
        await fits(page, "the limited journal");
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`kept words ${screen}`, use, async ({ page, step }) => {
      const NOTE = "The story starts here, with one odd detail.";
      const keep = button(page, "Keep for answers");
      const dialog = page.getByRole("dialog", { name: "Keep these words?" });
      const see = page.getByRole("link", { name: "See them in the Journal" });
      const openNote = async () => {
        await chapters(page, /Down the Rabbit/);
        await page.getByRole("button", { name: /^Your note on: suddenly a White/ }).click();
        await keep.click();
      };
      await step("a note is shown with its place before it is kept", async () => {
        await signIn(page, "reader", ALICE);
        await opened(page);
        await openNote();
        await dialog.getByText(NOTE).waitFor();
        await dialog.getByText("Alice's Adventures in Wonderland, Down the Rabbit").waitFor();
        await dialog.getByText("suddenly a White Rabbit").waitFor();
        await fits(page, "the question");
        await button(dialog, "Not now").click();
        await keep.and(page.locator(":focus")).waitFor();
        await keep.click();
        await button(dialog, "Keep them").click();
        await page.getByText("Mitro keeps your words").and(page.locator(":focus")).waitFor();
      });
      await step("it stands in the Journal at once, as the reader's own words", async () => {
        await see.click();
        await page.waitForURL("**/memory#*");
        await page.getByText(NOTE, { exact: true }).first().waitFor();
        await page.getByText("You saved these words yourself.").first().waitFor();
      });
      await step("the same note twice is one page", async () => {
        const pages = page.getByRole("button", { name: `Correct: ${NOTE}` });
        const before = await pages.count();
        await page.goto(ALICE);
        await opened(page);
        await openNote();
        await button(dialog, "Keep them").click();
        await see.click();
        await pages.first().waitFor();
        const after = await pages.count();
        expect(before === 1 && after === 1, `${before} pages became ${after}`);
      });
      await step("a reflection can be kept after it is saved", async () => {
        await page.goto(ALICE);
        await opened(page);
        const words = "I think the fan is a promise.";
        await page.getByLabel("What stays with you from this chapter?").fill(words);
        await button(page, "Save reflection").click();
        await keep.click();
        await dialog.getByText(words).waitFor();
        await button(dialog, "Keep them").click();
        await see.click();
        await page.getByText(words, { exact: true }).first().waitFor();
      });
    }),
  ),
  group("history", WIDE, async ({ page, step }) => {
    await step("filters and deletes one thing", async () => {
      await signIn(page, "reader", "/history");
      await page.getByText("asked by voice").first().waitFor();
      await page.getByText("Reflections", { exact: true }).click();
      const all = page.getByRole("button", { name: /^Delete the reflection/ });
      await all.first().waitFor();
      const count = await all.count();
      await all.first().click();
      await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
      await page.getByText("Deleted the reflection").waitFor();
      expect((await all.count()) === count - 1, "the reflection is still there");
    });
    await step("reaches a reflection behind 100 newer requests", async () => {
      const words = "The oldest thought of this test.";
      await state(page, [thought(words)], FIRST_PAGE);
      await state(
        page,
        Array.from({ length: 100 }, (_, n) => wish(`Request ${n}`)),
      );
      await page.reload();
      await page.getByText("Request 99", { exact: true }).waitFor();
      expect((await page.getByText(words).count()) === 0, "the first page has more than 100");
      await button(page, "Show older entries").click();
      await page.getByText(words).waitFor();
      await page.getByText("Reflections", { exact: true }).click();
      await page.getByText("Request 99", { exact: true }).waitFor({ state: "detached" });
      await page.getByRole("button", { name: `Delete the reflection: ${words}` }).click();
      await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
      await page.getByText(words, { exact: true }).waitFor({ state: "detached" });
    });
  }),
  group("visit", WIDE, async ({ page, step }) => {
    const furthest = () =>
      page.evaluate(async (id) => {
        const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
        const headers = { authorization: `Bearer ${token}` };
        return (await (await fetch(`/api/v1/books/${id}`, { headers })).json()).current_seq;
      }, ALICE.slice(6));
    await step("an old quotation opens its page and the place stays", async () => {
      await signIn(page, "reader", "/history");
      const old = page.getByRole("link", { name: /Down the Rabbit-Hole/ }).first();
      await old.waitFor();
      const before = await furthest();
      await old.click();
      await page.getByText("Your place in the book is kept.").waitFor();
      await page.mouse.move(400, 400);
      await page.mouse.wheel(0, 400);
      await page.waitForTimeout(1500);
      expect((await furthest()) === before, "the place moved");
      await button(page, "Go to your place").click();
      await page.getByText("Your place in the book is kept.").waitFor({ state: "detached" });
      await page.getByText("Alice took up the fan").waitFor();
    });
  }),
  group("settings", WIDE, async ({ page, step, problems }) => {
    await step("a language that is not saved goes back, and can be tried again", async () => {
      await signIn(page, "reader", "/settings");
      const answers = page.getByLabel("Mitro answers and briefs you in");
      await answers.and(page.locator(":enabled")).waitFor();
      const before = await answers.inputValue();
      const says = (words) => page.getByRole("status").filter({ hasText: words }).waitFor();
      let broken = true;
      await page.route("**/api/v1/statements", (route) =>
        broken ? route.abort() : route.continue(),
      );
      await answers.selectOption("ta");
      await answers.selectOption("te"); // Two quick changes, and both fail.
      await says("Telugu is not saved.");
      expect(
        (await answers.inputValue()) === before,
        "the page shows a language that is not saved",
      );
      broken = false;
      await button(page, "Try Telugu again").focus();
      await page.keyboard.press("Enter");
      await says("Saved");
      await page.unroute("**/api/v1/statements");
      await page.reload();
      await answers.and(page.locator(":enabled")).waitFor();
      expect((await answers.inputValue()) === "te", "the second try was not kept");
      forgetOffline(problems);
    });
    await step("language, light, time and research use are kept", async () => {
      await page.getByLabel("Mitro answers and briefs you in").selectOption("hi");
      await page.getByRole("radio", { name: "Dark" }).click();
      await page.locator("html.dark").waitFor();
      const timed = page.waitForResponse(
        (r) => r.url().endsWith("/companion/settings") && r.request().method() === "PATCH",
      );
      await page.getByLabel("Time to read each day").selectOption("5");
      await timed;
      const paced = page.waitForResponse(
        (r) => r.url().endsWith("/companion/settings") && r.request().method() === "PATCH",
      );
      await page.getByLabel("Your reading pace").selectOption({ label: "Slow, 90 words a minute" });
      await paced;
      const research = page.getByRole("checkbox", { name: /reading history/ });
      const agreed = await research.isChecked();
      await research.click();
      await page.getByText(/Your history can be used|Research use stopped/).waitFor();
      await page.reload();
      expect(
        (await page.getByLabel("Time to read each day").inputValue()) === "5",
        "the time was not kept",
      );
      expect((await page.getByLabel("Your reading pace").inputValue()) === "90", "no slow pace");
      await research.and(page.locator(agreed ? ":not(:checked)" : ":checked")).waitFor();
      await page.locator("html.dark").waitFor();
      const answers = page.getByLabel("Mitro answers and briefs you in");
      expect((await answers.inputValue()) === "hi", "Hindi was not kept");
    });
    await step("messages pause for a week and start again", async () => {
      // The mock links the chat at once, as if the reader had pressed Start in Telegram.
      await button(page, "Connect Telegram").click();
      await page.getByRole("link", { name: "Open Telegram" }).waitFor();
      await page.reload();
      await page.getByRole("button", { name: "Pause them for a week" }).click();
      await page.getByText(/^No messages until \w+day, \d+ \w+\./).waitFor();
      await page.getByRole("button", { name: "Start them again now" }).click();
      await page.getByRole("button", { name: "Pause them for a week" }).waitFor();
    });
    await step("all history can be deleted", async () => {
      await button(page, "Delete all history").click();
      await page.getByRole("dialog").getByRole("button", { name: "Delete all history" }).click();
      await page.getByText("Deleted all history").waitFor();
      await page.goto("/history");
      await page.getByText("No reading history yet").waitFor();
    });
    await step("signs out", async () => {
      await page.goto("/settings");
      await button(page, "Sign out").click();
      await page.waitForURL("**/sign-in**");
    });
  }),
  group("connections", WIDE, async ({ page, step }) => {
    await step("a guess can be removed", async () => {
      await signIn(page, "reader", "/connections");
      const all = page.getByRole("button", { name: /^This does not fit/ });
      await all.first().waitFor();
      const count = await all.count();
      await all.first().click();
      await page.getByText(/will not connect/).waitFor();
      await all.nth(count - 1).waitFor({ state: "detached" });
      expect((await all.count()) === count - 1, "more than one connection is gone");
    });
  }),
  group("reading page", { viewport: { width: 1440, height: 900 } }, async ({ page, step }) => {
    await step("a line has 60 to 72 letters, and everything has one left edge", async () => {
      await signIn(page, "reader", ALICE);
      await opened(page);
      const { median, lefts } = await page.evaluate(() => {
        const counts = [];
        for (const p of document.querySelectorAll("p[data-passage]")) {
          if (p.textContent.length < 300 || counts.length > 60) continue;
          const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
          const range = document.createRange();
          let line = null;
          let letters = 0;
          for (let node = walker.nextNode(); node; node = walker.nextNode())
            for (let i = 0; i < node.length; i++) {
              range.setStart(node, i);
              range.setEnd(node, i + 1);
              const { top } = range.getBoundingClientRect();
              if (line !== null && top - line > 8) {
                counts.push(letters);
                letters = 0;
              }
              line = top;
              letters++;
            }
        }
        counts.sort((a, b) => a - b);
        const left = (find) =>
          Math.round(document.querySelector(find).getBoundingClientRect().left);
        return {
          median: counts[counts.length >> 1],
          lefts: [left(".book-text"), left("main footer"), left("#reflection")],
        };
      });
      expect(median >= 60 && median <= 72, `a line has ${median} letters`);
      expect(new Set(lefts).size === 1, `the left edges are ${lefts}`);
    });
    await step("an answer low on the page shows its quotation", async () => {
      const low = await page.evaluate(() => {
        const all = [...document.querySelectorAll("p[data-passage]")];
        const found = all.findLast((p) => p.getBoundingClientRect().top < innerHeight - 60);
        return found.firstChild.data.slice(0, 60);
      });
      await select(page, low);
      await page.evaluate(() => {
        const box = getSelection().getRangeAt(0).getBoundingClientRect();
        window.scrollBy({ top: box.top - innerHeight + 60, behavior: "instant" });
      });
      await pick(page, "Explain");
      const quote = panelOf(page).getByRole("listitem").first();
      await quote.waitFor();
      await page.waitForTimeout(900); // The panel moves up when the answer makes it longer.
      const box = await quote.boundingBox();
      expect(box.y > 60 && box.y + box.height <= 900, `the quotation stands at ${box.y} px`);
    });
  }),
  group("phone", PHONE, async ({ page, step }) => {
    await step("select, ask by typing, answer in the sheet", async () => {
      await signIn(page, "kannada", ALICE);
      await opened(page);
      const words = await page.evaluate(() => {
        const box = [...document.querySelectorAll("p[data-passage]")];
        return box.find((p) => p.firstChild?.data?.length > 120).firstChild.data.slice(0, 80);
      });
      await select(page, words);
      await pick(page, "Ask");
      const panel = panelOf(page);
      await panel.getByRole("textbox", { name: "Your question" }).fill("What does this mean?");
      await panel.getByRole("button", { name: "Ask", exact: true }).click();
      await panel
        .getByRole("button", { name: /Listen|Pause/ })
        .first()
        .waitFor();
      await fits(page);
    });
  }),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`memory in an answer ${screen}`, use, async ({ page, step }) => {
      const panel = panelOf(page);
      const ask = async (words) => {
        if (use === PHONE) {
          await page.evaluate(() => window.scrollBy(0, -60)); // The button comes with the way back.
          await button(page, "Ask Mitro").click();
        } else await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
        await panel.getByRole("textbox", { name: "Your question" }).fill(words);
        await panel.getByRole("button", { name: "Ask", exact: true }).click();
      };
      const again = () => button(panel, "Close").click();
      const details = page.getByRole("dialog", { name: "What Mitro used" });
      const noted = panel.getByRole("button", { name: /^You noted:/ });
      const top = () => page.evaluate(() => window.scrollY);
      await step("opens with its proof, and gives the focus and the place back", async () => {
        await signIn(page, "reader", ALICE);
        await opened(page);
        await ask("Does Alice argue before a meeting?");
        await noted.click(); // The click itself can bring the link into view.
        await details.getByText("What Mitro understood. It can be wrong.").waitFor();
        const before = await top();
        await details.getByText("I argue with myself like Alice does").waitFor();
        await details.getByRole("link", { name: /The Pool of Tears|Down the Rabbit/ }).waitFor();
        await fits(page, "the memory");
        await page.keyboard.press("Escape");
        await details.waitFor({ state: "detached" });
        await noted.and(page.locator(":focus")).waitFor();
        const after = await top();
        expect(after === before, `the page moved from ${before} to ${after}`);
      });
      await step("stops being used, and comes back", async () => {
        await noted.click();
        await button(details, "Stop using").click();
        const line = panel.getByText("Mitro does not use this now.");
        await line.and(page.locator(":focus")).waitFor();
        await button(panel, "Undo").click();
        await noted.and(page.locator(":focus")).waitFor();
      });
      await step("is corrected, and the next answer has the new words", async () => {
        await noted.click();
        await button(details, "Correct this").click();
        await page.getByLabel("What Mitro remembers").fill("I argue only when I am tired.");
        await button(page, "Save my version").click();
        await panel.getByText("You corrected this.").and(page.locator(":focus")).waitFor();
        await again();
        await ask("Did Alice argue at the meeting?");
        await panel.getByRole("button", { name: /only when I am tired/ }).waitFor();
      });
      await step("is deleted after a second question", async () => {
        await panel.getByRole("button", { name: /only when I am tired/ }).click();
        await button(details, "Delete").click();
        await button(page, "Keep page").click();
        await button(details, "Delete").click();
        await button(page, "Delete page").click();
        await panel.getByText("You deleted this.").and(page.locator(":focus")).waitFor();
      });
      await step("the reader's own words open too, with what fits them", async () => {
        await state(page, [thought("The pool is made of worries.")], FIRST_PAGE);
        await again();
        await ask("What did I say before?");
        await panel.getByRole("button", { name: /^You wrote:/ }).click();
        const own = page.getByRole("dialog", { name: "Your own words" });
        await own.getByText("The pool is made of worries.").waitFor();
        expect(!(await button(own, "Stop using").count()), "words cannot be stopped");
        await button(own, "Delete from History").click();
        await button(page, "Delete them").click();
        await panel.getByText("You deleted this.").and(page.locator(":focus")).waitFor();
        await fits(page);
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`comparison ${screen}`, use, async ({ page, step }) => {
      const dialog = page.getByRole("dialog", { name: "Compare with another book" });
      const alice = dialog.getByRole("region", { name: "Alice's Adventures in Wonderland" });
      const home = dialog.getByRole("region", { name: "The Home and the World" });
      await step("the reader compares two books from the open one", async () => {
        await signIn(page, "reader", ALICE);
        await opened(page);
        if (use === PHONE) {
          await page.evaluate(() => window.scrollBy(0, -60)); // The button comes with the way back.
          await button(page, "Ask Mitro").click();
        } else await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
        await panelOf(page).getByRole("textbox", { name: "Your question" }).fill("a mirror");
        await button(panelOf(page), "Compare with another book").click();
        const words = dialog.getByLabel("What do you want to compare?");
        expect((await words.inputValue()) === "a mirror", "the typed words are lost");
        await dialog.getByLabel("The other book").selectOption({ label: "The Home and the World" });
        await button(dialog, "Compare").click();
        await home.getByText("It made me angry with my mirror.").first().waitFor();
        await home.getByText("ನನ್ನ ಅಜ್ಜಿಯ").waitFor();
        await alice.getByText("No place that you have read here shares a word").waitFor();
        await alice.getByRole("button", { name: /I argue with myself/ }).waitFor();
        expect((await alice.getByText("mirror").count()) === 0, "the books are mixed");
        await fits(page, "the comparison");
      });
      await step("a note can be corrected from the comparison", async () => {
        await alice.getByRole("button", { name: /I argue with myself/ }).click();
        await button(page, "Correct this").click();
        await page.getByLabel("What Mitro remembers").fill("I talk to myself before a meeting.");
        await button(page, "Save my version").click();
        await alice.getByText("You corrected this.").waitFor();
        await button(dialog, "Compare").click();
        await alice.getByRole("button", { name: /I talk to myself before a meeting/ }).waitFor();
        await dialog.getByLabel("What do you want to compare?").fill("the rabbit");
        await button(dialog, "Compare").click();
        await home.getByText("No place that you have read here shares a word").waitFor();
      });
      await step("a place leads into its book", async () => {
        await alice
          .getByRole("button", { name: /Down the Rabbit/ })
          .first()
          .click();
        await dialog.waitFor({ state: "hidden" });
        await page.locator("[data-passage]", { hasText: "White Rabbit" }).first().waitFor();
      });
    }),
  ),
  ...[
    ["wide", WIDE],
    ["phone", PHONE],
  ].map(([screen, use]) =>
    group(`only up to here ${screen}`, use, async ({ page, step }) => {
      const panel = panelOf(page);
      const here = panel.getByRole("radio", { name: /^Only up to/ });
      const all = panel.getByRole("radio", { name: /^All I have read/ });
      const open = async () => {
        if (use === PHONE) {
          await page.evaluate(() => window.scrollBy(0, -60)); // The button comes with the way back.
          await button(page, "Ask Mitro").click();
        } else await page.getByRole("banner").getByRole("button", { name: "Ask" }).click();
      };
      const send = async (words) => {
        const sent = page.waitForRequest(
          (r) => r.method() === "POST" && /questions$/.test(r.url()),
        );
        await panel.getByRole("textbox", { name: "Your question" }).fill(words);
        await panel.getByRole("button", { name: "Ask", exact: true }).click();
        return (await sent).postDataJSON();
      };
      const surprise = page.getByText("Why is Alice so surprised by the watch?");
      const marked = page.locator("[data-passage]", { hasText: "waistcoat-pocket" });
      const readTo = (words) =>
        page.evaluate((text) => {
          const all = [...document.querySelectorAll("[data-passage]")];
          const top = all.find((e) => e.textContent.includes(text)).getBoundingClientRect().top;
          window.scrollBy(0, top - window.innerHeight * 0.4);
        }, words);
      let place;
      await step("a reader who went back sees the limit and can change it", async () => {
        await signIn(page, "reader", ALICE);
        await opened(page);
        const back = saved(page);
        await chapters(page, /Down the Rabbit/);
        place = await (await back).json();
        expect(place.current_seq < place.furthest_seq, "the reader did not go back");
        await open();
        await panel.getByText("Up to The Pool of Tears").waitFor();
        expect(await all.isChecked(), "the usual limit changed");
        await here.check();
        await fits(page, "the choice");
        const { up_to_seq } = await send("Why does the rabbit run?");
        expect(up_to_seq === place.current_seq, `the limit was ${up_to_seq}`);
        await panel.getByText("Mitro used the book only up to your place in").waitFor();
      });
      await step("the same question can use all pages, and the choice stays", async () => {
        const sent = page.waitForRequest(
          (r) => r.method() === "POST" && /questions$/.test(r.url()),
        );
        await button(panel, "Ask with all you have read").click();
        expect((await sent).postDataJSON().up_to_seq === null, "the limit was still there");
        await panel.getByText("Written by AI.").waitFor();
        expect(!(await panel.getByText("only up to your place").count()), "the limit was named");
        await button(panel, "Ask another question").click();
        expect(await here.isChecked(), "the choice was lost");
        await button(panel, "Close").click();
      });
      await step("a later answer stays closed until the reader wants it", async () => {
        await readTo("waistcoat-pocket");
        if (use === PHONE)
          await marked
            .locator("..")
            .getByRole("button", { name: /from Mitro here/ })
            .click();
        await page.getByText("ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ").first().waitFor();
        await page.getByText("You asked something here later in your reading.").waitFor();
        expect(!(await surprise.count()), "the later question was on the page");
        await fits(page, "the closed answer");
        await button(page, "Show it").click();
        await surprise.first().waitFor();
      });
      await step("the furthest place and the choice are there after a reload", async () => {
        await page.reload();
        await opened(page);
        await open();
        expect(await here.isChecked(), "the device forgot the choice");
        await all.check();
        await button(panel, "Close").click();
        const now = await page.evaluate(
          async (path) => {
            const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
            const reply = await fetch(path, { headers: { authorization: `Bearer ${token}` } });
            return reply.json();
          },
          ALICE.replace("/read", "/api/v1/books"),
        );
        expect(now.furthest_seq === place.furthest_seq, "the furthest place moved");
        if (use === WIDE) await surprise.first().waitFor(); // The margin shows it again.
      });
    }),
  ),
  group("phone journal", PHONE, async ({ page, step }) => {
    await step("a new reader sees why the journal of the book is empty", async () => {
      await signIn(page, "new", ALICE);
      await opened(page);
      await page.getByRole("button", { name: "Journal of this book" }).click();
      const sheet = page.getByRole("dialog", { name: "Journal" });
      await sheet.getByText("Nothing is here yet.").waitFor();
      await fits(page);
      await button(sheet, "Close").click();
      await sheet.waitFor({ state: "detached" });
      await fits(page);
    });
  }),
  group("phone notes", PHONE, async ({ page, step }) => {
    const [, , passage] = alice.chapters[0].passages;
    const note = page.getByRole("textbox", { name: "Your note" });
    const list = page.getByRole("navigation", { name: "Highlights that share these words" });
    const listed = (words) => list.getByRole("button").filter({ hasText: words });
    const mark = (count) =>
      page.getByRole("button", { name: new RegExp(`${count} highlights share these words$`) });
    await step("every note on the same words opens from one tap", async () => {
      await signIn(page, "new", ALICE);
      await opened(page);
      await page.evaluate(
        async ([book, passage_id]) => {
          const token = JSON.parse(localStorage.getItem("sb-127-auth-token")).access_token;
          const send = (method, path, body) =>
            fetch(`/api/v1${path}`, {
              method,
              headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
              body: JSON.stringify(body),
            });
          // Two on the same words, one around them, and one that shares only a part.
          for (const [text, start_offset, end_offset] of [
            ["The first note.", 4, 20],
            ["The second note.", 4, 20],
            ["The note around.", 0, 40],
            ["The note beside.", 12, 60],
          ]) {
            const id = crypto.randomUUID();
            const place = { id, passage_id, start_offset, end_offset };
            await send("POST", `/books/${book}/highlights`, place);
            await send("PATCH", `/highlights/${id}`, { note: text });
          }
        },
        [alice.id, passage.id],
      );
      await page.reload();
      await opened(page);
      await mark(4).first().tap();
      await list.getByText("4 highlights share these words").waitFor();
      for (const words of ["first note", "second note", "note around", "note beside"]) {
        await listed(words).tap();
        await page.waitForFunction(
          (text) =>
            document.querySelector('textarea[aria-label="Your note"]')?.value.includes(text),
          words,
        );
      }
      await fits(page);
    });
    await step("a change or a deletion of one leaves the others", async () => {
      await listed("first note").tap();
      await note.fill("The first note, changed.");
      await listed("second note").tap(); // The new words are saved on the way.
      await listed("The first note, changed.").waitFor();
      await button(page, "Delete highlight").tap();
      await page.getByRole("dialog").getByRole("button", { name: "Delete", exact: true }).tap();
      await mark(3).first().focus();
      await page.keyboard.press("Enter");
      await list.getByText("3 highlights share these words").waitFor();
      expect((await listed("second note").count()) === 0, "the deleted note is still there");
      await listed("The first note, changed.").focus();
      await page.keyboard.press("Enter");
      await page.waitForFunction(
        () => document.activeElement?.value === "The first note, changed.",
      );
    });
  }),
  // Each width is its own reader, so that they run together.
  ...[320, 390, 820, 1440, 2560].map((width) =>
    group(
      `width ${width}`,
      { viewport: { width, height: 900 }, hasTouch: width < 1000, reducedMotion: "reduce" },
      async ({ page, step, problems }) => {
        await step("every page fits, and every control is large enough", async () => {
          await page.goto("/");
          await fits(page, "/");
          // Long words of Tamil and Malayalam are the hardest to fit.
          const who = { 320: "tamil", 390: "kannada", 820: "hindi", 1440: "telugu" }[width];
          await signIn(page, who ?? "malayalam");
          const small = new Set();
          const paths = ["/today", "/library", "/memory", "/history", "/settings", "/connections"];
          for (const where of [...paths, ALICE]) {
            await page.goto(where);
            await page.waitForLoadState("networkidle");
            await fits(page, where);
            if (width > 1000) continue;
            // WCAG 2.2 asks for 24 px. Links in running text are the exception that it names.
            for (const found of await page.evaluate(() =>
              [...document.querySelectorAll("button, select, input:not(.sr-only), nav a")]
                .filter((e) => e.checkVisibility() && !e.closest("nextjs-portal"))
                .map((e) => [e, (e.closest("label") ?? e).getBoundingClientRect()])
                .filter(([e, box]) => {
                  const more = e.classList.contains("tap") ? 22 : 0;
                  return box.width > 1 && (box.height + more < 40 || box.width < 24);
                })
                .map(([e, box]) => `${e.ariaLabel ?? e.textContent} ${Math.round(box.height)} px`),
            ))
              small.add(`${where}: ${found.slice(0, 80)}`);
          }
          expect(small.size === 0, `too small: ${[...small].join("; ")}`);
        });
        await step("leaves no message", () => expect(!problems.length, problems.join("\n")));
      },
    ),
  ),
];

const waiting = groups.filter(Boolean);
if (!waiting.length) {
  console.log(`No group has "${only}" in its name, so nothing was tested.`);
  process.exit(1);
}
const lane = async () => {
  for (let next = waiting.shift(); next; next = waiting.shift()) await next();
};
await Promise.all([lane(), lane(), lane(), lane()]);
await browser.close();
const failed = results.filter(([ok]) => !ok);
for (const [, label, why] of failed) console.log("FAIL", label, "\n ", why);
console.log(`${results.length - failed.length} of ${results.length} steps passed`);
process.exit(failed.length ? 1 : 0);

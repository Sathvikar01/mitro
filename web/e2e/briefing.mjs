// NOT UPDATED for the redesign (feature/premium-ui): names and paths here are from the earlier
// pages, so most steps fail. e2e/journeys.mjs covers the same journeys with a mocked backend.
//
// Walks through the daily briefing in a real browser, on a desktop and on a phone size. It uses
// the real API with a fake Sarvam, so it costs nothing:
//
//   (backend) TEST_DATABASE_URL=… python tests/walk_server.py
//   (web)     API_ORIGIN=http://127.0.0.1:8763 NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:9 \
//             NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=local  next build, then next start -p 3763
//   (web)     node e2e/briefing.mjs [desktop|phone] [folder for the pictures]
import { mkdir } from "node:fs/promises";
import path from "node:path";

import { chromium, devices } from "@playwright/test";

const WEB = process.env.WALK_WEB ?? "http://127.0.0.1:3763";
const API = process.env.WALK_API ?? "http://127.0.0.1:8763";
const size = process.argv[2] ?? "desktop";
const shots = path.resolve(process.argv[3] ?? "walk");
await mkdir(shots, { recursive: true });

const browser = await chromium.launch({
  args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"],
});
let failed = 0;
let page;

async function step(name, run) {
  const began = Date.now();
  try {
    await run();
    console.log("ok  ", size, name, `${Date.now() - began} ms`);
  } catch (error) {
    failed += 1;
    console.log("FAIL", size, name, String(error).slice(0, 600));
    await page?.screenshot({ path: path.join(shots, `failed-${size}-${failed}.png`) });
  }
}
function expect(condition, message) {
  if (!condition) throw new Error(message);
}
const walk = async (method, where) => {
  const response = await fetch(`${API}/walk/${where}`, { method });
  expect(response.ok, `${where}: ${response.status}`);
  return response.json();
};
const calls = () => walk("GET", "calls");
const shot = (name, fullPage = true) =>
  page.screenshot({ path: path.join(shots, `${name}-${size}.png`), fullPage });

const problems = [];
async function signIn(kind) {
  const account = await walk("POST", `account/${kind}`);
  const context = await browser.newContext({
    ...(size === "phone" ? devices["Pixel 7"] : { viewport: { width: 1280, height: 900 } }),
    baseURL: WEB,
  });
  await context.addInitScript(
    ([token, id]) => {
      const user = { id, aud: "authenticated", email: "reader@example.test", app_metadata: {} };
      const session = {
        access_token: token,
        refresh_token: "none",
        token_type: "bearer",
        expires_in: 36000,
        expires_at: Math.floor(Date.now() / 1000) + 36000,
        user: { ...user, user_metadata: {}, created_at: "2026-12-27T00:00:00Z" },
      };
      localStorage.setItem("sb-127-auth-token", JSON.stringify(session));
    },
    [account.token, account.id],
  );
  page = await context.newPage();
  page.setDefaultTimeout(15_000);
  page.on("pageerror", (error) => problems.push(String(error)));
  const api = async (method, where, body) => {
    const response = await fetch(`${API}/api/v1${where}`, {
      method,
      headers: { authorization: `Bearer ${account.token}`, "content-type": "application/json" },
      body: body && JSON.stringify(body),
    });
    return response.status === 204 ? null : response.json();
  };
  const place = async (id = account.alice) => (await api("GET", `/books/${id}`)).current_seq;
  return { ...account, api, place, context };
}
const briefing = () => page.getByRole("region", { name: "Your briefing for today" });
const button = (name) => page.getByRole("button", { name, exact: true });
const fits = async () =>
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    "the page is wider than the screen",
  );

let me;
let saved;
await step(
  "a returning reader sees a complete briefing, for one paid text and no sound",
  async () => {
    me = await signIn("returning");
    saved = await me.place();
    const before = await calls();
    await page.goto("/library");
    await briefing().waitFor();
    const text = await briefing().innerText();
    for (const words of ["You stopped in", "Alice took up the fan", "You noted:", "?", "minutes"])
      expect(text.includes(words), `no "${words}" in: ${text}`);
    const after = await calls();
    expect(after.chat === before.chat + 1, `chat calls: ${after.chat - before.chat}`);
    expect(after.speech === before.speech, "sound was made and nobody asked");
    await fits();
    await shot("1-returning");
  },
);

await step("play, pause and play again make the sound once", async () => {
  const before = await calls();
  await button("Listen").click();
  await button("Pause").click();
  await button("Listen").click();
  await button("Pause").waitFor();
  await shot("2-playing");
  await button("Pause").click();
  expect((await calls()).speech === before.speech + 1, "the sound was made more than once");
});

await step("a quotation opens its page and the saved place stays", async () => {
  await briefing()
    .getByRole("link", { name: /she took up the fan/ })
    .click();
  await page.getByText("Your place in the book is kept.").waitFor();
  await page.waitForTimeout(300);
  await shot("3-quotation", false);
  await page.mouse.move(200, 400);
  await page.mouse.wheel(0, 500);
  await page.waitForTimeout(1500);
  expect((await me.place()) === saved, `the place moved to ${await me.place()}`);
  await button("Go to your place").click();
  await page.getByText("Your place in the book is kept.").waitFor({ state: "detached" });
  await page.getByText("gone down that rabbit-hole").waitFor();
});

await step("the briefing opens the book at the exact saved place", async () => {
  await page.goto("/library");
  await briefing().getByRole("link", { name: "Open the book at your place" }).click();
  const passage = page.locator(`[data-seq="${saved}"]`);
  await passage.waitFor();
  await page.waitForTimeout(500);
  const box = await passage.boundingBox();
  const height = page.viewportSize().height;
  expect(box.y >= 0 && box.y < height / 2, `the passage stands at ${box.y} of ${height}`);
  expect((await me.place()) === saved, "opening the book moved the place");
});

await step("a wrong memory is corrected inside the briefing, for free", async () => {
  await page.goto("/library");
  const before = await calls();
  await briefing().getByRole("button", { name: "Correct this" }).click();
  await page.getByLabel("Your version").fill("I argue with myself only when I am tired.");
  await shot("4-correct", false);
  await button("Save my version").click();
  await briefing().getByText("only when I am tired").waitFor();
  expect((await calls()).chat === before.chat, "the correction paid for a new text");
  expect(!(await briefing().innerText()).includes("big meeting"), "the old words are still there");
});

await step("the time of the reader changes the plan", async () => {
  await page.getByRole("link", { name: /Your time is 15 minutes/ }).click();
  await page.getByLabel("Time to read each day").selectOption("5");
  await page.waitForTimeout(600);
  await page.goto("/library");
  await briefing().getByText("Your time is 5 minutes a day").waitFor();
});

await step("another open book has its own briefing", async () => {
  await button("Briefing for The Lamp of Hampi").click();
  await briefing().getByText("You stopped in The Lamp of Hampi").waitFor();
  await shot("5-other-book");
  await button("Briefing for Alice's Adventures in Wonderland").click();
  await briefing().getByText("Alice took up the fan").first().waitFor();
});

await step("a hidden briefing stays hidden and can come back", async () => {
  await button("Hide for today").click();
  await page.locator("#show-briefing:focus").waitFor();
  await page.getByText("Your briefing is hidden for today.").waitFor();
  await page.reload();
  await page.getByText("Your briefing is hidden for today.").waitFor();
  await fits();
  await shot("6-hidden");
  await button("Show it again").click();
  await briefing().waitFor();
});

await step("a late reply for one book does not change the other book", async () => {
  await page.route("**/companion/briefing/hidden", async (route) => {
    await new Promise((done) => setTimeout(done, 1500));
    await route.continue();
  });
  const late = page.waitForResponse("**/companion/briefing/hidden");
  await button("Hide for today").click();
  await button("Briefing for The Lamp of Hampi").click();
  expect(
    await page.evaluate(() => document.activeElement?.id === "open-book"),
    "the focus is lost",
  );
  await briefing().getByText("You stopped in The Lamp of Hampi").waitFor();
  await late;
  await page.waitForTimeout(500);
  await briefing().getByText("You stopped in The Lamp of Hampi").waitFor();
  await page.unroute("**/companion/briefing/hidden");
  await button("Briefing for Alice's Adventures in Wonderland").click();
  await button("Show it again").click();
  await briefing().waitFor();
});

await step("a refused story part and lost sound leave a readable briefing", async () => {
  const chapter = await me.api("GET", `/books/${me.alice}/chapters/8`);
  const passage_id = chapter.passages[6].id;
  const body = { passage_id, movement: "marked_read", idempotency_key: crypto.randomUUID() };
  await me.api("PUT", `/books/${me.alice}/progress`, body);
  await walk("POST", "speech/false");
  await page.goto("/library");
  await briefing().getByText("At your place, the book says").waitFor();
  await button("Listen").click();
  await briefing().getByText("Audio is not available now. Read the text.").waitFor();
  await button("Add the story so far").click();
  await button("Add the story so far").waitFor();
  await briefing().getByText("could not write").waitFor();
  await shot("7-no-sound-no-story");
  await walk("POST", "speech/true");
  await button("Listen").click();
  await button("Pause").click();
});

await step("after nine days, the reader is welcome and hears no count", async () => {
  await walk("POST", `days/${me.id}/9`);
  await page.goto("/library");
  await briefing().getByText("Welcome back to").waitFor();
  await shot("8-long-absence");
});

await step("a new reader starts a book and gets a small true briefing", async () => {
  me = await signIn("new");
  const before = await calls();
  await page.goto("/library");
  await page.getByRole("link", { name: /Start: Alice/ }).click();
  await page.locator("[data-seq]").first().waitFor();
  await page.mouse.move(200, 400);
  await page.mouse.wheel(0, 120);
  await page.waitForTimeout(1500);
  await page.goto("/library");
  await briefing().waitFor();
  const text = await briefing().innerText();
  expect(!text.includes("You noted") && text.includes("minutes"), text);
  await fits();
  await shot("9-new-reader");
  console.log("     paid texts for the new reader:", (await calls()).chat - before.chat);
});

await step("a Kannada briefing is complete and fits", async () => {
  me = await signIn("kannada");
  await page.goto("/library");
  await briefing().getByText("ಬಹುಮಾನಗಳನ್ನು").first().waitFor();
  expect((await briefing().innerText()).includes("ನಿಮಿಷ"), "the plan is missing");
  await fits();
  await shot("10-kannada");
});

await step("two books: a link shows both sentences, the reason and its label", async () => {
  me = await signIn("two-books");
  const before = await calls();
  await page.goto("/connections");
  const card = page.getByRole("article").first();
  await card.getByText("Both passages are about").waitFor();
  await card.getByRole("heading", { name: "Alice's Adventures in Wonderland" }).waitFor();
  await card.getByRole("heading", { name: "The Home and the World" }).waitFor();
  await card.getByText("This is Mitro’s guess and can be wrong").waitFor();
  await page.getByText("An experiment.").waitFor();
  expect((await calls()).chat - before.chat === 1, "one look costs one call");
  await fits();
  await shot("11-connection");
});

await step("a link opens the sentence in its book and keeps the reader's place", async () => {
  for (const [title, id] of [
    ["Alice's Adventures in Wonderland", me.alice],
    ["The Home and the World", me.home],
  ]) {
    await page.goto("/connections");
    const link = page.getByRole("link", { name: `Open this passage in ${title}` }).first();
    const [other] = (await me.api("GET", "/connections")).flatMap(({ a, b }) =>
      [a, b].filter((side) => side.book_id === id),
    );
    const before = await me.place(id);
    await link.click();
    const passage = page.locator(`[data-seq="${other.seq}"]`);
    await passage.waitFor();
    const text = (await passage.innerText()).replace(/\s+/g, " ");
    expect(text.includes(other.quote.slice(0, 40).replace(/\s+/g, " ")), text);
    await page.waitForTimeout(1500);
    expect((await me.place(id)) === before, "the saved place moved");
  }
});

await step("a dismissed link stays away and costs nothing", async () => {
  const before = await calls();
  await page.goto("/connections");
  await page.getByRole("article").first().waitFor();
  const cards = await page.getByRole("article").count();
  await page
    .getByRole("button", { name: /^This does not fit/ })
    .first()
    .click();
  await page.getByText("Mitro will not connect these two passages again").waitFor();
  await page.reload();
  await page.getByRole("heading", { name: "Connections", level: 1 }).waitFor();
  await page.waitForTimeout(1000);
  expect((await page.getByRole("article").count()) === cards - 1, "the link came back");
  expect((await calls()).chat === before.chat, "a new visit was paid");
});

expect(problems.length === 0, problems.join("\n"));
await browser.close();
console.log(failed ? `${failed} steps failed` : "all steps passed");
process.exit(failed ? 1 : 0);

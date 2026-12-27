# Design audit before the redesign

Checked on 2026-12-26 and 27 at commit `2d13b6e`, with the mocked backend in `web/e2e/mock`.
Pictures at 1440, 820 and 390 pixels: [before](before) and [after](after).

## Pages and journeys

| Page | Journeys |
| --- | --- |
| `/` | Understand Mitro, hear an example, make an account |
| `/sign-in` | Sign in, make an account, be sent back to the page you wanted |
| `/library` | First steps, briefing, own reply, week, shelf, import, delete |
| `/read/[bookId]` | Read, continue, chapters, search, highlight, note, translate, ask, speak, reflect |
| `/memory` | Read, correct, confirm, stop, delete, see the source |
| `/history` | See and delete the reading record |
| `/connections` | See a link between books, answer it, hide it |
| `/settings` | Language, time, messages, consent, delete all history, sign out |
| `/privacy` | None. This page does not exist. The text is in `docs/privacy.md` only |

## Findings

| Area | Before | Now |
| --- | --- | --- |
| Identity | A grey-green tint on every page, no logo, stock icons | Water, paper and ink. An own mark, favicon and icon set |
| Colour | Aqua was nearly absent | Aqua leads each page. Each colour has one job |
| Type | One weak voice. Headings and labels had nearly the same size | Newsreader for books and headings, Geist for controls, one scale |
| Home | Briefing, reply, week, shelf and import on one long page | `/today` continues the book. `/library` has the shelf and the import |
| Actions | Two equal main buttons side by side | One main action on each page |
| First visit | No first step | A welcome with one choice: a first book |
| Reader | Size and light or dark only. A size change moved the place | Size, face, line height, width, light, sepia, dark. The line at your eye stays |
| Reader | Tools stay on the screen | "Only the book" hides them |
| Companion | It covered the text on a tablet | Beside the text on a wide screen, a sheet on a small one |
| Voice | Two recorders, three players, no sign of sound | One recorder, one player, and the waterline |
| Memory | Grouped by our own types, actions hidden behind "…" | A journal by month, with the book and the reader's words as proof |
| Phones | A squeezed header, labels and buttons below 44 px | A bar at the bottom, 44 px controls, safe areas |
| States | No design for errors, waiting or a missing page | Each has a page or a line that says what to do |

## What did not change

The API, the database, the memory rules and the agent did not change. All requests are the same.

Two things moved out of the first view, because they are experiments and not checked enough:

- The home page does not look for connections between books. The page is still there, with a link at
  the end of the journal. A visit to it looks for new ones, as before.
- What Mitro concluded from the reader's words stands under "Where this comes from". The journal
  shows the reader's own words first.

One path changed: the home page is now `/today`, and `/library` is the shelf.

## Speed

Lighthouse on a production build with the mock API, the middle of three runs, on a busy laptop.
The numbers move by some points between runs.

| Page | Before, phone | After, phone | After, desktop |
|---|---|---|---|
| Landing | 84 | 90 | 100 |
| Sign-in | 89 | 93 | 100 |
| Today | none | 82 | 100 |
| Library | 66 | 87 | 100 |
| Reader | 73 | 83 | 100 |

Accessibility, best practices and SEO are 100 on each page. The layout does not shift (CLS 0).

The phone goal of 95 is not reached. The main cause is the start of React and Next.js on a slow
phone (total blocking time 320 to 680 ms). A smaller Supabase client can give about one point per
page, but an error there signs readers out. That is a separate decision.

# Design of Mitro

One idea holds the design together: **a book on water**. Aqua Splash (PANTONE 14-4812, Colour of the
Year 2027) is the water at the top of every page. The books float on it. Below the water is paper.

The tokens and the shared classes are in `web/app/globals.css`. This page gives the reasons.

## Colour

Each colour has one job. Do not use a colour for a job that is not in this table.

| Token | Light | Job |
| --- | --- | --- |
| `paper`, `leaf` | `#F7F8F5`, `#FFFFFF` | The page, and a sheet that lies on it |
| `ink`, `soft` | `#192B2A`, `#536664` | Words, and quieter words |
| `teal`, `voice` | `#163D3C`, `#1D5653` | Mitro speaks, and the one main action of a page |
| `aqua`, `mark`, `water` | `#80D1CF`, `#C4E9E6`, `#80D1CF` | The reader: their place, their marks, and the water |
| `wash` | `#DCEFEB` | Sea mist, below a selected control |
| `sand`, `sand-text` | `#B7A58A`, `#705F45` | Time: dates, days |
| `brick` | `#9A3B2E` | Delete, and errors |

Aqua is never a text colour on paper, because its contrast is too low. Text on aqua is ink.

### Contrast

Calculated with the WCAG formula. Text needs 4.5. The edge of a field needs 3.

| Pair | Light | Sepia | Dark |
| --- | --- | --- | --- |
| ink on paper | 13.9 | 11.5 | 14.4 |
| soft on paper | 5.7 | 5.5 | 7.7 |
| soft on wash | 5.1 | 5.2 | 5.5 |
| voice on paper | 7.9 | 7.2 | 11.2 |
| voice on wash | 7.0 | 6.8 | 8.0 |
| on-teal on teal | 11.9 | 10.4 | 10.0 |
| sand-text on paper | 5.8 | 5.6 | 9.3 |
| brick on paper | 6.5 | 6.3 | 8.5 |
| ink on mark | 11.4 | 9.8 | 7.2 |
| on-water on the darkest water | 7.3 | 6.5 | 11.9 |
| on-water on the lightest water | 12.0 | 10.6 | 6.0 |
| field on paper | 3.2 | 3.1 | 3.8 |

## Type

| Face | Use |
| --- | --- |
| Newsreader | Books, headings, and the words of the reader |
| Geist | Controls and explanations |
| Anek, one for each Indian script | The same controls in the Indian languages |
| Tiro Kannada, Devanagari, Telugu, Tamil, Bangla, Gurmukhi | Book text and headings in these scripts |
| Noto Serif Malayalam, Gujarati, Odia | The same, because Tiro has no face for these scripts |

Sizes: `small` 15 px, body 16 px, then `lead`, `title`, `page` and `hero`, which grow with the
window. Headings in an Indian language have more line height and no tight letter spacing, so that no
vowel sign is cut. The reader chooses the size, the line height and the width of book text.

## Shape

- Pages have one column (`lib/column.ts`) and few boxes. A rule or space separates things.
- Corners are 10 px on controls and 14 px on sheets. A book has the corners of a book.
- A book without a cover gets a jacket (`components/jacket.tsx`): one of five cloths and one of four
  drawings of water. Both come from the title, so a book looks the same on every page and device.
- A shadow means that a thing lies above the page: a book, a sheet, a menu.
- Icons are drawn for Mitro in `components/icons.tsx`: 24 px, a 1.6 px line, open ends.
- The logo is two leaves of an open book. Together they are an M. It has no robot, star or brain.
- Every control is 44 px or more, or has a touch area of that size (`.tap`).

## Motion

Motion shows what happened. Each movement has one reason.

| Movement | Reason |
| --- | --- |
| The water moves, and answers the pointer | The place where every page starts |
| The book on the landing page opens while you scroll | It tells what Mitro does, at your speed |
| A book goes from the shelf to the reader and opens | You keep sight of the book you chose |
| The colour of a highlight runs along the words | The mark is made |
| New page colour spreads like light | The whole room changed, not one panel |
| The line below the menu slides | Where you were, where you are |
| The waterline in the voice panel | Listening: the real loudness of your voice. Thinking: a slow wave. Speaking: the real shape of the sound, filled as it plays |

The water is drawn in a worker (`lib/water.worker.ts`), at about 30 pictures a second, and it stops
out of view. Without WebGL or `OffscreenCanvas`, the flat colour stays. With "reduce motion", the
water is one still picture and the landing page is a normal page. A window lower than 34 rem gets
the same normal page. "Moving water" in Settings, and at the foot of the landing page, stops the
water and the floating book on that device.

## Words

Short sentences. Mitro says what it knows, and where that comes from. Words of our own machinery,
such as "episodic" or "confidence", are not shown. An empty page says what will come and gives one
action. An error says what failed and what to do.

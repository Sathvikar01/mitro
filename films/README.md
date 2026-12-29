# Two films about Mitro

| Film | Length | Question that it answers |
| --- | --- | --- |
| 1. One line | 1:16 | Why would I use Mitro? |
| 2. Below the surface | 2:14 | How does it work, and why that way? |

Every picture, sound effect and note of music is made by the code in this folder. The exceptions are the
narration (a synthetic voice) and the Kannada answer in film 1, which is a recording of Mitro itself
(`web/public/voices/kn.mp3` on `main`).

## One rule for the pictures

The meaning of a sign never changes, so nobody has to learn it twice.

| Sign | Meaning |
| --- | --- |
| Aqua line | The reader and the reader's words |
| Soft yellow shape that moves | An AI model |
| Straight box | Plain code |
| Red, always with a cross, a word or a line pattern | A refusal or a failure |

The three colours were tested for colour-blind viewers. Red is never the only signal.

## Film 1: why each moment is there

| Time | Moment | Reason | Evidence |
| --- | --- | --- | --- |
| 0:00 | Books go past, slow down and stop | A thing that moves gets attention first | Good [1], but the cause is debated |
| 0:02 | The last book has no title | The viewer fills it with their own book. We remember what is about us | Strong [2] |
| 0:03 | "You just thought of it." | An open question makes us want the answer | Good [3] |
| 0:05 | "Maybe it wasn't the book." | It takes the blame away from the reader | Our judgement |
| 0:08 | One line of text, one problem | One different item on the page is easy to find and to remember | Good [4] |
| 0:11 | English above the water, Kannada below | One picture explains the product without a feature list | Our judgement |
| 0:21 | Mitro answers in Kannada. The music almost stops | Proof, not a promise. This is the peak of the film. We judge an experience mostly by its peak and its end | Peak and end: strong [5]. That a first language feels closer: mixed [6] |
| 0:31 | A line joins the answer to the words on the page | Related things are shown together, and a mark shows where to look | Strong [7] |
| 0:37 | The light stops at the ribbon | The limit is visible, so it needs no explanation | Strong for marks [7] |
| 0:44 | Life falls on the book | The viewer sees their own week | Strong for self-reference [2] |
| 0:48 | Three short facts, one after the other | We can hold only about four things in mind | Good [8] |
| 0:58 | Ten minutes and one stop | A small step is easier to start | Our judgement |
| 1:04 | The first book comes back | It closes the open question from the start. People tend to continue a task that was interrupted | Good [9]. The same study found no better memory for unfinished tasks, so the film does not depend on that |

## Film 2: why each moment is there

| Time | Moment | Reason | Evidence |
| --- | --- | --- | --- |
| 0:00 | "Grandfather" becomes "grandmother" | The film starts with our own mistake. An open question and an honest one | Good [3], [10] |
| 0:15 | One dive with a depth line | The viewer always knows where they are and how much is left. Moves between views help people to follow a change | Good [11] |
| 0:20 | "You are the last person who can spot a wrong answer" | The reason comes before the solution | Our judgement |
| 0:36 | Rows of 14 dots: 3, 7, 9, 10 | "10 of 14" is easier to judge than a percentage, and grouped dots are easier to read than mixed ones | Good, not uniform [12] |
| 0:49 | A paper sign fails, a wall holds | The same action two times, with one difference | Our judgement |
| 1:18 | A quote is tested word by word and refused | A failure shows a rule better than a success | Our judgement |
| 1:31 | The words of the reader come back exactly | The peak: what is ours stays ours | Strong for self-reference [2] |
| 1:45 | 56%, with a goal of 90%: "Missed. And published." | A message that shows its weak side is more credible | Good [10] |
| 1:58 | Four rows: a plain chatbot and Mitro | Four rows are the limit of what we hold in mind | Good [8] |
| 2:03 | Three short sentences | The end is what stays | Strong [5] |

"Our judgement" means that we did not find or did not look for a study. No study tested these two films, and
nobody measured yet if they work. To find out, compare two openings with real viewers.

**What the films do not do.** No false urgency, no invented users, no "people like you read more". Film 1 says
"it tries hard not to spoil it", because a spoiler is rare and not impossible.

## Where the numbers come from

| In the film | Source |
| --- | --- |
| Grandfather and grandmother | [experiments](../docs/experiments.md), E6. The sentence on the card is ours, the mistake is real |
| 3, 7, 9 and 10 of 14 | [audit](../docs/audit.md). An early test with a Python search, not the SQL of the product |
| 13 and 18 of 18 | [audit](../docs/audit.md). The broken letters in the picture are an illustration |
| 0 of 15, up to 18% | [evaluation report](../docs/evaluation-report.md) |
| 56%, 104 of 187, 4 of 117 | [phase 6.1.1 report](../docs/phase-6-1-1-report.md) |

"A plain chatbot" is a chatbot with only a prompt and no extra code. It is not a named product, and we did not
test one against Mitro.

## Make them again

```bash
npm install
python audio/score.py one <narration folder> <answer.wav> one.wav
python audio/subtitles.py one out/mitro-1-one-line.srt
node render.mjs one one.wav out/mitro-1-one-line.mp4
```

Use `two` for film 2. `audio/narrate.py` makes the narration, `cues.json` holds the start of each sentence, and
`node still.mjs one sheet.png 3 5 10 15` draws single moments. `node cuts.mjs one 4.7 35` finds a picture that jumps. You need Node 22, ffmpeg and Python with numpy, scipy
and soundfile.

Voice: Kokoro 82M (Apache 2.0). Fonts: Newsreader, Geist and Tiro (SIL Open Font License, see `fonts/OFL.txt`).

## Sources

1. [Franconeri and Simons 2003](https://link.springer.com/article/10.3758/BF03206486), moving things get attention
2. [Symons and Johnson 1997](https://typeset.io/pdf/the-self-reference-effect-in-memory-a-meta-analysis-420gaemnqu.pdf), a meta-analysis of self-reference and memory
3. [Golman and Loewenstein](https://www.cmu.edu/dietrich/sds/docs/golman/golman_loewenstein_curiosity.pdf), curiosity and information gaps
4. [Hunt 1995](https://www.scilit.net/publications/f750a5d04318263413c4688904356240), what von Restorff really found
5. [Alaybek and others 2022](https://ideas.repec.org/a/eee/jobhdp/v170y2022ics0749597822000334.html), a meta-analysis of peak and end
6. [Caldwell-Harris 2014](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4172089/), emotion in a first and a second language
7. [Principles of multimedia learning](https://pmc.ncbi.nlm.nih.gov/articles/PMC7940870), signals and closeness
8. [Cowan 2001](https://pubmed.ncbi.nlm.nih.gov/11515286/), the limit of short-term memory
9. [A 2025 meta-analysis](https://ideas.repec.org/a/pal/palcom/v12y2025i1d10.1057_s41599-025-05000-w.html) of interrupted tasks
10. [Eisend, two-sided messages](https://link.springer.com/article/10.1007/s11747-008-0096-y)
11. [Heer and Robertson 2007](https://idl.uw.edu/papers/animated-transitions), animated transitions in charts
12. [Garcia-Retamero, Okan and Cokely 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3354448), visual aids for numbers

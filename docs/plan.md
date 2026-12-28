# Plan and acceptance criteria

Phase 2 is at the end of this page.

## Order of work

1. Audit of Serene, Sarvam, book rights and hackathon rules
2. Repository and database
3. Book import and reader
4. Structured events
5. Grounded answers
6. Saaras and Bulbul
7. Responsive screens
8. Tests and live checks
9. Genuine reading sessions
10. Report

Steps 1 to 8 and 10 are done. Step 9 needs a person, see below.

## Acceptance criteria

| Criterion | State | Evidence |
| --- | --- | --- |
| A reader can sign in and import a supported book | Met | Browser walk; `test_ingestion.py`; a 607 KB book imported on the deployment in 5 seconds |
| A reader can read and resume at the exact place | Met | Browser walk; `test_reading.py`; live check "resume" |
| Highlights and annotations persist | Met | Browser walk; `test_reading.py` |
| A Kannada voice question about an English passage gets a grounded answer | Met | Live check, 4 of 4; browser walk with a recording as the microphone |
| Bulbul plays the answer | Met | Live check, 12 of 12; browser walk |
| Citations point to valid passages | Met | Every quote is found in its passage before it is shown; `test_units.py`, `test_answers.py` |
| Actions make valid, lasting events | Met | `test_events.py`; browser walk, History |
| Another reader has no access | Met | `test_isolation.py`; `isolation_check` on the deployment, 18 of 18 |
| Cost and latency are recorded | Met | Table `model_calls`; `GET /usage`; [report](phase-1-report.md) |
| Works on desktop and phone sizes | Met | Browser walk at 1360 px and Pixel 7 size. No real phone was used |
| Critical automated tests pass | Met | 132 backend and 21 web tests, on Windows and Ubuntu |
| At least one genuine reading session is recorded | **Not met** | It needs a real reader. All sessions until now are synthetic and deleted |

### How to meet the last criterion

1. A team member opens https://mitro-reads.vercel.app and makes an account.
2. The reader reads for some minutes, asks at least one question by voice, and closes the book.
3. In Settings, under Privacy, the reader agrees to "The Mitro team can use my reading history".
4. Run `uv run python -m scripts.real_history` in `backend/`. The last line must be 1 or more.

## Phase 2: memory

1. Check phase 1, tag it as the baseline
2. Freeze 30 scenarios and the annotated facts
3. Table, gate, writer, consolidation, recall
4. Prompts, tuned only on own development scenarios
5. Memory page, notes in answers
6. Frozen evaluation, blind judge
7. Deployment and live checks, report

Telegram, daily messages and links between books came later, see below.

## Phases 2.1 to 5

| Phase | State | Proof |
| --- | --- | --- |
| 2.1 Reliability of memory | Done. Three goals are missed | [Report](phase-2-1-report.md) |
| 3 Daily briefing, voice replies, plans | Done in the app. Telegram waits for a bot token | [Evaluation](evaluation-report.md), browser walk |
| 4 Links between books, better pages | Done. Links are rare | [Evaluation](evaluation-report.md), browser walk |
| 5 Evaluation | Done with synthetic readers. Real readers and native speakers are missing | [Evaluation](evaluation-report.md) |

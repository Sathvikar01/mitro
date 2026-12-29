# Changes of mind

Fresh questions on known diaries. A separate Opus 5.6 evaluator read only the source diaries,
not the code or previous questions. It wrote 24 questions with 19 requiring multiple sources.
The implementation work used counts and index bounds. One prompt prefix (Mouse) was visible.
Keep the labels out of candidate generation. These are new questions, not new readers.

Compare against the unmodified 5b7075d ranker and intent path with the same E5 model and
same source words, with the index off and no summaries. Score every required source in eight,
and separately the exact set of up to three displayed references. Use a blinded, balanced
assignment to two independent readers. Each reader sees one arm per question, alternating
arms with opposite assignment for the other reader. They get only the question, instructions
and allowed notes. No right answer or variant label. Judge by source IDs, not eloquence.
Report the cases in which more than three sources would be needed separately. Report
both any lost successes and gains. A small synthetic sample is diagnostic only. Require
no loss on the existing first-only, last-only, withdrawal, correction, private and reading
limit tests. Keep the previous 10-point public benchmark threshold for the paid index.

Run an independent mechanism test on version chains. Give the selector genuinely approved
matching references in reverse order. Verify that a comparison keeps both ends even when
a first-only model decision would remove one. A correction must not expose earlier words.
Keep the source and answer limits at eight and three, respectively. Do not promote any
inference to a user preference. No extra inference call is allowed.

## Reproduction

Run from the backend. Follow the [original setup](../README.md) through the encoder
downloads and setting RECALL_LAB. The blind response replay needs only the checkout,
the baseline commit, backend dependencies and an empty RECALL_LAB folder.
No cloud model is called. The independent responses in a.json and b.json refer to the
exact candidate orders in candidates.json. Reusing labels for other notes is invalid.

```powershell
$env:RECALL_EXPORT = "0"
uv run pytest -q -s tests/evolution_lab.py
```

Use the helper from the original setup for new retrieval runs. The existing public
histories are regression data after the first experiment. Neither public run below
is another untouched holdout.

```powershell
uv run --no-project --python 3.11 --with numpy==2.4.6 --with onnxruntime==1.25.1 --with tokenizers==0.22.2 python -m scripts.recall_inputs $dir --evolution
Invoke-RecallExperiment evolution evo-blind 0 0 1
Invoke-RecallExperiment final evo-default 3 0 1
$env:RECALL_NO_INDEX = '0'
$env:RECALL_RUN = 'mitro-evo-index'
uv run pytest -q tests/recall_lab.py -n 3 -k False
uv run python -c "import os; from pathlib import Path; from scripts.recall_score import score; print([score(Path(os.environ['RECALL_LAB']) / ('mitro-evo-' + name), list('23456789'), 0) for name in ('default', 'index')])"
$env:RECALL_EXPORT = "1"
uv run pytest -q -s tests/evolution_lab.py -k test_blind
```

The export produces two packets named mitro-select-a.json and mitro-select-b.json.
Each packet contains one system prompt and 24 user messages. Alternate the current and
baseline lists in A, then use the other list for each question in B. Give each packet to
a separate reader with no access to the other packet, questions outside the packet,
source IDs or answer key. Collect a compact English question, topic, requested time scope
and list of YES references. Preserve both candidate orders before new scoring.

The separate routing test uses 36 personal and 36 book questions from another independent
author. It uses the English question itself as the reformulation. Count a route to memory
only when the original message passes the gate and the parsed request is personal or mixed.
The existing 64-question multilingual set checks the input gate only. A model can change the
question during translation. This experiment does not test that step.

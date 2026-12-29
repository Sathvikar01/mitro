# Evidence retrieval experiment

Protocol fixed before running comparisons. Scope is the look-back path for a reader's own
words, from the eligible ledger through the eight rows sent to the existing intent model.
No questions or labels enter the ledger. No production access. No answer-quality claim.

- Baseline is the actual saved + closest functions at 5b7075d. Use the same SQL database,
  reader, chronology, vectors and question for each pair. Compare an index of original evidence
  with that baseline. Keep eight places, first/last behavior, and existing visibility rules.
- Public [LoCoMo](https://github.com/snap-research/locomo) conversations 0 and 1 are for
  development. Lock 2 through 9 for one final run. Each conversation is one synthetic book
  of reflections, one per text turn with speaker. No generated memories in the primary run.
  This isolates the part of history without a useful summary. Repeat with every turn
  represented by a matching active memory vector as a strong control. Neither mixture
  estimates production traffic. Use categories 1–4 with nonempty, fully resolvable evidence
  of at most eight different IDs. Exclude adversarial category 5 because its evidence is
  not an answer. Report exclusions. Retain multi-turn questions and report separately.
- Two independent synthetic diaries, written without access to code, are transfer checks.
  Questions and labels were visible to the implementer. Do not tune on them. Count empty
  gold separately. A candidate list cannot establish abstention.
- Primary is the fraction with **all** labeled events in the final eight. Also measure
  any hit, mean fraction of required events, wins and losses, and paired percentile interval
  by resampling whole conversations 10,000 times with seed 71. Show counts per conversation.
  Do not pool transfer checks. No grading by another model.
- Keep for further trials if primary rises at least 10 absolute points, paired interval
  excludes zero, multi-event recall does not fall, fully represented control loses at most
  two points, source embedding inputs fall by at least 90% over the long histories including
  indexing, and local p95 retrieval stays below 100 ms. Require zero observed visibility
  failures. Preserve the old path for missing embeddings. Test the model-off case.
  A repeatable loss on a critical slice blocks rollout. Live multilingual answer evaluation,
  quota and latency checks remain necessary before deployment.

## Independent transfer test after the first experiment

Freeze the implementation. Test whether the same ranking helps recover multiple sources
and survives an embedding outage. Use LongMemEval oracle, shuffled with seed 71 in groups
of 20 cases for distractors. Each group is one simulated history. Keep every user text,
including distractors from abstention cases. Never include assistant turns. Score only
non-abstention questions with at least one positive user turn and no positive assistant
turn. Record all required user turn IDs and question type. Test identical pairs with E5
and without any query vectors. No active summaries. Resample the 25 groups. A useful
fallback needs a gain of at least ten points without vectors and no decline on multi-event
questions. This secondary test cannot reverse the first release gate. These are source
retrieval tasks, not the standard LongMemEval QA task or a claim about natural chronology.

An additional failure test repeats LoCoMo on the eight long histories without a source
index, summary or query vector. The lexical fallback is unchanged from the transfer test.
This is a secondary stress test on previously scored questions, not another holdout.

## Reproduce from the backend directory

Requires this repository's Git history including 5b7075d. Use an empty working directory for
the artifacts. The harness runs the original module only when its SHA-256 matches. The
baseline shares current dependencies. It executes the original SQL and Python ranker.
The test fixture creates synthetic readers on local PostgreSQL with the real migrations
and authenticated role. Leave TEST_DATABASE_URL unset. No service key is needed.

The tested setup used Python 3.11.9 for encoding, Python 3.12.13 for the app,
psycopg 3.3.11 and pgvector 0.6.2. Install the encoder in a separate environment.
Both sides use the same frozen E5 vectors. Zero padding from 384 to 768 preserves cosine.
Only document text and question text go to E5, in separate batches. Padding, quantization
and batch order matter. The replay dictionary uses the document string as its key.
Only source text enters the event payload. Rankers see the query, never the evidence IDs,
category or answer labels. The runner attaches gold after ranking and asserts eligible
book and event IDs and the eight-source cap.

```powershell
uv sync --frozen
$dir = Join-Path $env:TEMP "mitro-recall-run"
New-Item -ItemType Directory -Path $dir
$env:RECALL_LAB = $dir
$base = 'https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78'
curl.exe -fLsS "$base/onnx/model_quantized.onnx?download=true" -o "$dir/mitro-model_quantized.onnx"
curl.exe -fLsS "$base/tokenizer.json?download=true" -o "$dir/mitro-tokenizer.json"
curl.exe -fLsS https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json -o "$dir/mitro-locomo10.json"
curl.exe -fLsS https://huggingface.co/datasets/xiaowu0162/longmemeval/resolve/main/longmemeval_oracle -o "$dir/mitro-lme.json"
foreach ($mode in @('public','--diaries','--transfer')) {
    $extra = if ($mode -ne 'public') { $mode }
    uv run --no-project --python 3.11 --with numpy==2.4.6 --with onnxruntime==1.25.1 --with tokenizers==0.22.2 python -m scripts.recall_inputs $dir $extra
    if ($LASTEXITCODE) { throw 'Encoding failed' }
}
function Invoke-RecallExperiment($split,$name,$workers,$offline,$bare) {
    $env:RECALL_SPLIT = $split
    $env:RECALL_RUN = "mitro-$name"
    $env:RECALL_OFFLINE = "$offline"
    $env:RECALL_NO_INDEX = "$bare"
    $filter = if ($bare) { 'False' } else { 'test_recall' }
    uv run pytest -q tests/recall_lab.py -n $workers -k $filter
    if ($LASTEXITCODE) { throw 'Recall run failed' }
}
Invoke-RecallExperiment dev dev 2 0 0
Invoke-RecallExperiment final final 4 0 0
Invoke-RecallExperiment books books 0 0 0
Invoke-RecallExperiment transfer transfer 2 0 0
Invoke-RecallExperiment transfer offline 2 1 0
Invoke-RecallExperiment final bare 2 1 1
uv run python -m scripts.recall_score $dir
```

Encoder file hashes are F80102D3F2A1229F387D3C81909990D8945513E347B0EAB049F7DE3C6F98C193
and 0B44A9D7B51C3C62626640CDA0E2C2F70FDACDC25BBBD68038369D14EBDF4C39 respectively.
The encoder checks both dataset hashes. The runtime dependencies do not change.
The elapsed measurements include SQL and ranking using replayed vectors. They exclude
encoder execution, network, translation, model generation and database setup. Query vectors
and existing summary work are common to both sides. The new source index is charged one
input per event, even if a dream can reuse an existing vector. Outage runs charge no
source indexing to either side during retrieval. The transfer outage has preexisting but
unusable vectors. The bare run has no stored vectors. The ordinary old SQL can choose
different rows on ties, especially when all similarities are null. Timing also varies with
database statistics, concurrent work and Windows file scanning. Compare paired results
within a run. Keep raw files outside the repository.

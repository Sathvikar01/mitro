"""Prepare public benchmark inputs with a local encoder outside the application venv."""

import argparse
import hashlib
import json
import random
from pathlib import Path

DATA_SHA = "79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4"


def conversations(data: Path) -> list[dict]:
    raw = data.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DATA_SHA:
        raise ValueError("Unexpected LoCoMo release")
    results = []
    for i, sample in enumerate(json.loads(raw)):
        diary = {}
        for session, turns in sample["conversation"].items():
            if session.startswith("session_") and isinstance(turns, list):
                for turn in turns:
                    diary[turn["dia_id"]] = f"{turn['speaker']}: {turn['text']}"
        probes = []
        for qa in sample["qa"]:
            gold = list(dict.fromkeys(qa["evidence"]))
            if qa["category"] in (1, 2, 3, 4) and 0 < len(gold) <= 8 and set(gold) <= diary.keys():
                probes.append([qa["question"], gold])
        results.append(
            {"name": str(i), "diary": diary, "probes": probes, "total": len(sample["qa"])}
        )
    return results


def transfer(data: Path) -> list[dict]:
    raw = data.read_bytes()
    if hashlib.sha256(raw).hexdigest() != (
        "821a2034d219ab45846873dd14c14f12cfe7776e73527a483f9dac095d38620c"
    ):
        raise ValueError("Unexpected LongMemEval release")
    samples = json.loads(raw)
    random.Random(71).shuffle(samples)  # noqa: S311 -- reproducible groups
    cases = []
    for start in range(0, len(samples), 20):
        diary, probes, types = {}, [], []
        for sample in samples[start : start + 20]:
            gold = []
            eligible = not sample["question_id"].endswith("_abs")
            for session in sample["haystack_sessions"]:
                for turn in session:
                    if turn["role"] == "user":
                        key = str(len(diary))
                        diary[key] = turn["content"]
                        if turn.get("has_answer"):
                            gold.append(key)
                    elif turn.get("has_answer"):
                        eligible = False
            if eligible and gold:
                probes.append([sample["question"], gold])
                types.append(sample["question_type"])
        cases.append(
            {
                "name": f"lm{start // 20}",
                "diary": diary,
                "probes": probes,
                "total": 20,
                "types": types,
            }
        )
    return cases


def main() -> None:
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--diaries", action="store_true")
    parser.add_argument("--transfer", action="store_true")
    parser.add_argument("--evolution", action="store_true")
    args = parser.parse_args()
    root = args.directory
    tok = Tokenizer.from_file(str(root / "mitro-tokenizer.json"))
    tok.enable_truncation(max_length=256)
    tok.enable_padding(pad_id=1, pad_token="<pad>")  # noqa: S106
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    encoder = ort.InferenceSession(
        str(root / "mitro-model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
    )
    if args.transfer:
        cases = transfer(root / "mitro-lme.json")
    elif args.diaries or args.evolution:
        cases = []
        for path in sorted((Path(__file__).parents[1] / "evals/recall").glob("*.json")):
            case = json.loads(path.read_text(encoding="utf8"))
            case["diary"] = dict(enumerate(case["diary"], 1))
            case["name"] = path.stem
            if args.evolution:
                source = path.parent / "evolution/probes.json"
                case["probes"] = json.loads(source.read_text(encoding="utf8"))[path.stem]
                case["name"] = f"change-{path.stem}"
            case["total"] = len(case["probes"])
            cases.append(case)
    else:
        cases = conversations(root / "mitro-locomo10.json")
    for case in cases:
        docs = list(case["diary"].values())
        questions = [q for q, _ in case["probes"]]
        vectors = []
        for prefix, texts in [("passage: ", [d[:400] for d in docs]), ("query: ", questions)]:
            for i in range(0, len(texts), 24):
                tokens = tok.encode_batch([prefix + t for t in texts[i : i + 24]])
                ids = np.array([t.ids for t in tokens], dtype=np.int64)
                mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
                inputs = {
                    "input_ids": ids,
                    "attention_mask": mask,
                    "token_type_ids": np.zeros_like(ids),
                }
                hidden = encoder.run(None, inputs)[0]
                pooled = (hidden * mask[:, :, None]).sum(1) / mask.sum(1)[:, None]
                vectors.extend(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        dest = root / f"mitro-recall-{case['name']}"
        np.asarray(vectors, dtype="<f4").tofile(dest.with_suffix(".bin"))
        dest.with_suffix(".json").write_text(json.dumps(case), encoding="utf8")
        print(case["name"], len(docs), len(questions), flush=True)


if __name__ == "__main__":
    main()

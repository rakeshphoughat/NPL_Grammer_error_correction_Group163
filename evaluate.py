"""Evaluate frozen rules on official BEA development data and separate diagnostic probes."""
import argparse
import csv
import json
import random
import re
import tarfile
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from corpus_model import CATEGORIES, MODEL_PATH, TOKEN, m2_records, training_records
from engine import analyze_text

M2_PATH = "wi+locness/m2/ABCN.dev.gold.bea19.m2"
PROBES = [
    ("The results of the experiment is significant.", "The results of the experiment are significant."),
    ("Each student have submitted the report.", "Each student has submitted the report."),
    ("I have seen him yesterday.", "I saw him yesterday."),
    ("I have seen him before.", "I have seen him before."),
    ("She discussed about the research proposal.", "She discussed the research proposal."),
    ("He bought an university book.", "He bought a university book."),
    ("They bought three book for the seminar.", "They bought three books for the seminar."),
    ("The students completed their assignments.", "The students completed their assignments."),
    ("Neither of the explanations seem plausible.", "Neither of the explanations seems plausible."),
    ("Suppose she were the only witness. What would we do?", "Suppose she were the only witness. What would we do?"),
    ("An MBA can help with that transition.", "An MBA can help with that transition."),
    ("If she were here, she could explain it.", "If she were here, she could explain it."),
]


def detokenize(tokens):
    text = " ".join(tokens)
    text = re.sub(r"\s+([,.;:!?%\)\]])", r"\1", text)
    text = re.sub(r"([\(\[])\s+", r"\1", text)
    return re.sub(r"\s+(n't|'(?:s|d|m|re|ve|ll))\b", r"\1", text)


def load_dev(path):
    with tarfile.open(path) as archive:
        raw = archive.extractfile(M2_PATH).read().decode("utf-8")
        training_sources = {detokenize(tokens).casefold() for _, tokens, _ in training_records(archive)}
    buckets = {key: [] for key in (*CATEGORIES, "control")}
    for index, tokens, edits in m2_records(raw):
        if len(edits) != 1 or '"' in tokens or not 5 <= len(tokens) <= 35:
            continue
        start, end, label, correction = edits[0]
        category = "control" if label == "noop" else label.partition(":")[2]
        if category not in buckets:
            continue
        source = detokenize(tokens)
        if source.casefold() in training_sources:
            continue
        target = source if category == "control" else detokenize(
            tokens[:start] + correction.split() + tokens[end:])
        if category != "control" and source == target:
            continue
        buckets[category].append((f"BEA-{index}", category, source, target))
    rng = random.Random(42)
    return [record for category, rows in buckets.items()
            for record in rng.sample(rows, min(len(rows), 10 if category == "control" else 8))]


def token_edits(source, target):
    source_tokens = TOKEN.findall(source)
    target_tokens = TOKEN.findall(target)
    alignment = SequenceMatcher(a=source_tokens, b=target_tokens, autojunk=False)
    return {(start, end, tuple(target_tokens[new_start:new_end]))
            for tag, start, end, new_start, new_end in alignment.get_opcodes() if tag != "equal"}


def score(rows, mode):
    counts = Counter()
    for row in rows:
        source, target = row["source"], row["reference"]
        predicted = row[mode]
        gold, proposed = token_edits(source, target), token_edits(source, predicted)
        counts.update(tp=len(gold & proposed), fp=len(proposed - gold), fn=len(gold - proposed),
                      exact=int(predicted == target), controls=int(source == target),
                      overcorrections=int(source == target and predicted != source))
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return dict(counts) | {
        "sentences": len(rows), "precision": precision, "recall": recall,
        "f0.5": 1.25 * precision * recall / (.25 * precision + recall) if precision + recall else 0.0,
        "exact_match": counts["exact"] / len(rows),
        "overcorrection_rate": counts["overcorrections"] / counts["controls"] if counts["controls"] else None,
    }


def evaluate(records):
    for identifier, category, source, reference in records:
        row = dict(id=identifier, category=category, source=source, reference=reference)
        for mode in ("baseline", "guarded"):
            row[mode] = analyze_text(source, mode)["corrected_text"]
        yield row


def save_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="Official W&I+LOCNESS .tar.gz archive")
    parser.add_argument("--output", type=Path, default=Path("evaluation"))
    args = parser.parse_args()
    if not MODEL_PATH.is_file():
        parser.error("Run corpus_model.py with the official archive before evaluation.")
    args.output.mkdir(parents=True, exist_ok=True)
    benchmark = list(evaluate(load_dev(args.corpus)))
    probes = list(evaluate((f"P{i}", "diagnostic", *pair) for i, pair in enumerate(PROBES, 1)))
    # Publish sentence identifiers and scoring outcomes without republishing learner text.
    outcomes = []
    for row in benchmark:
        outcome = {"id": row["id"], "gold_category": row["category"]}
        for mode in ("baseline", "guarded"):
            item = score([row], mode)
            for metric in ("tp", "fp", "fn", "exact", "overcorrections"):
                outcome[f"{mode}_{metric}"] = item[metric]
        outcomes.append(outcome)
    save_csv(args.output / "bea_outcomes.csv", outcomes)
    save_csv(args.output / "diagnostic_predictions.csv", probes)
    summary = {name: {mode: score(rows, mode) for mode in ("baseline", "guarded")}
               for name, rows in (("bea_development", benchmark), ("diagnostic", probes))}
    (args.output / "metrics.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

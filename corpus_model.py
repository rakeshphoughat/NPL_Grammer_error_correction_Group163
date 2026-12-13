"""Learn short contextual substitutions from the official BEA training split."""
import argparse
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

TOKEN = re.compile(r"\w+(?:['’]\w+)*|[^\w\s]", re.UNICODE)
MODEL_PATH = Path(__file__).resolve().parent / "data" / "context_rules.json"
CATEGORIES = ("VERB:SVA", "VERB:TENSE", "DET", "PREP", "NOUN:NUM")


def m2_records(raw):
    for index, block in enumerate(re.split(r"\n\s*\n", raw.strip()), 1):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("S "):
            continue
        edits = []
        for line in lines[1:]:
            if not line.startswith("A "):
                continue
            span, label, correction, _, _, annotator = line[2:].split("|||")
            if annotator == "0":
                start, end = map(int, span.split())
                edits.append((start, end, label, correction))
        yield index, lines[0][2:].split(), edits


def windows(tokens, start, end):
    if start > 0:
        yield "left", tokens[start - 1], tuple(tokens[start:end])
    if end < len(tokens):
        yield "right", tokens[end], tuple(tokens[start:end])


def training_records(archive):
    for level in "ABC":
        name = f"wi+locness/m2/{level}.train.gold.bea19.m2"
        raw = archive.extractfile(name).read().decode("utf-8")
        yield from m2_records(raw)


def train(path):
    occurrences = Counter()
    alternatives = defaultdict(Counter)
    with tarfile.open(path) as archive:
        for _, tokens, edits in training_records(archive):
            lowered = [token.lower() for token in tokens]
            for start in range(len(tokens)):
                occurrences.update(windows(lowered, start, start + 1))
            for start, end, label, correction in edits:
                category = label.partition(":")[2]
                if (category not in CATEGORIES or end != start + 1
                        or not correction.isalpha() or not tokens[start].isalpha()
                        or correction.lower() == lowered[start]):
                    continue
                for key in windows(lowered, start, end):
                    alternatives[key][(correction.lower(), category)] += 1
    candidates = []
    for key, choices in sorted(alternatives.items()):
        (replacement, category), support = choices.most_common(1)[0]
        confidence = support / occurrences[key]
        direction, context, (source,) = key
        if support >= 2 and confidence >= .5 and context.isalpha():
            candidates.append([direction, context, source, replacement, category, support, confidence])
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=MODEL_PATH)
    args = parser.parse_args()
    rules = train(args.archive)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rules, indent=2) + "\n", encoding="utf-8")
    print(f"Learned {len(rules)} contextual candidates.")


if __name__ == "__main__":
    main()

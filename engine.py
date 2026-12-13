"""Sentence segmentation and explainable grammar rules for English."""
import json
import re
from dataclasses import asdict, dataclass
from functools import cache

from corpus_model import MODEL_PATH, TOKEN

import pysbd

AGREEMENT = "Subject–verb agreement"
TENSE = "Verb tense and aspect"
ARTICLE = "Article and determiner"
PREPOSITION = "Preposition"
NUMBER = "Singular and plural nouns"


@dataclass(frozen=True)
class Rule:
    pattern: str
    replacement: str
    category: str
    explanation: str
    guarded: bool = True
    group: int = 1


RULES = [
    Rule(r"\b(?:he|she|it)\s+(go|have|do|work|live|play|study|make|want|need|like|eat|say|run|try)\b",
         "", AGREEMENT, "Use the third-person singular verb with this subject."),
    Rule(r"\b(?:they|we|you)\s+(was|is|has|does)\b",
         "", AGREEMENT, "Use the verb form that agrees with this subject."),
    Rule(r"\b(?:he|she|it|each\s+\w+|every\s+\w+)\s+(are|were|have)\b",
         "", AGREEMENT, "Use a singular verb with this subject."),
    Rule(r"\b(?:results|students|children|people|books|reports)(?:\s+of\s+(?:the\s+)?[\w-]+)?\s+(is|was|has)\b",
         "", AGREEMENT, "Agree with the plural head noun, even when a phrase follows it."),
    Rule(r"\b(?:I|you|we|they)\s+(?:have\s+)(seen)(?=\s+[^.!?]*\b(?:yesterday|last\s+week)\b)",
         "", TENSE, "Use the simple past with a finished past time.", group=0),
    Rule(r"\b(?:did|didn't)\s+(went|saw|ate|took|made|had)\b",
         "", TENSE, "After did, use the base form of the main verb."),
    Rule(r"\b(an)\s+(?=university\b|uniform\b|useful\b|European\b)",
         "a", ARTICLE, "Use a before an initial consonant sound."),
    Rule(r"\b(a)\s+(?=hour\b|honest\b|heir\b)",
         "an", ARTICLE, "Use an before an initial vowel sound."),
    Rule(r"\b(a)\s+(?=apple\b|orange\b|egg\b|idea\b|umbrella\b|interesting\b|important\b|old\b)",
         "an", ARTICLE, "Use an before an initial vowel sound."),
    Rule(r"\b(?:interested\s+)(on|for)\b", "in", PREPOSITION, "Use interested in for a topic or activity."),
    Rule(r"\b(?:depends?|depending)\s+(of)\b", "on", PREPOSITION, "Use depend on to indicate reliance."),
    Rule(r"\bdiscuss(?:ed|es|ing)?\s+(about\s+)(?=(?:the|a|an|our|their|his|her)\b)",
         "", PREPOSITION, "Discuss takes its topic as a direct object."),
    Rule(r"\b(?:two|three|four|five|several|many)\s+(book|student|report|child|person|assignment|day|year)\b(?![\s-]+(?:review|team|limit|plan|project|course|period|trip|visit|old)\b)",
         "", NUMBER, "Use the plural count noun after this quantity."),
    Rule(r"\b(a|an)\s+(?=[a-z])", "", ARTICLE,
         "Check the article against the initial sound of the next word.", guarded=False),
    Rule(r"\b(?:different)\s+(to)\b", "from", PREPOSITION,
         "Use different from in formal American English.", guarded=False),
    Rule(r"\b(?:the\s+)?(?:team|staff|government)\s+(are|were|have)\b", "", AGREEMENT,
         "A collective noun can take a singular verb when treated as a unit.", guarded=False),
]
FIRST_SINGULAR = dict(go="goes", have="has", do="does", work="works", live="lives",
                      play="plays", study="studies", make="makes", want="wants",
                      need="needs", like="likes", eat="eats", say="says", run="runs")
FIRST_SINGULAR["try"] = "tries"
PLURAL_VERB = {"was": "were", "is": "are", "has": "have", "does": "do"}
SINGULAR_VERB = dict(are="is", were="was", have="has")
BASE_VERB = dict(went="go", saw="see", ate="eat", took="take", made="make", had="have")
PATTERNS = [(rule, re.compile(rule.pattern, re.IGNORECASE)) for rule in RULES]


@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    original: str
    replacement: str
    category: str
    explanation: str


def replacement_for(rule, match, sentence):
    original = match[rule.group]
    word = original.lower()
    if rule.replacement:
        result = rule.replacement
    elif rule.category == AGREEMENT:
        result = {**FIRST_SINGULAR, **PLURAL_VERB, **SINGULAR_VERB}[word]
    elif rule.category == TENSE:
        result = (re.sub(r"\s+have\s+seen$", " saw", original, flags=re.I)
                  if rule.group == 0 else BASE_VERB[word])
        if rule.group == 0:
            return result
    elif rule.category == NUMBER:
        result = {"child": "children", "person": "people"}.get(word, word + "s")
    elif rule.category == ARTICLE:
        next_word = sentence[match.end():].split()[0]
        result = "an" if next_word[0].lower() in "aeiou" else "a"
    else:
        result = ""
    if original.isupper() and len(original) > 1:
        return result.upper()
    return result.capitalize() if original[:1].isupper() else result


@cache
def learned_rules():
    if not MODEL_PATH.is_file():
        return {}
    rows = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    return {(direction, context, source): (replacement, category, support, confidence)
            for direction, context, source, replacement, category, support, confidence in rows}


def learned_edits(sentence, mode):
    candidates = learned_rules()
    if not candidates:
        return
    categories = dict(zip(("VERB:SVA", "VERB:TENSE", "DET", "PREP", "NOUN:NUM"),
                          (AGREEMENT, TENSE, ARTICLE, PREPOSITION, NUMBER)))
    tokens = list(TOKEN.finditer(sentence))
    for index, token in enumerate(tokens):
        original = token.group()
        source = original.lower()
        matches = []
        if index:
            matches.append(candidates.get(("left", tokens[index - 1].group().lower(), source)))
        if index + 1 < len(tokens):
            matches.append(candidates.get(("right", tokens[index + 1].group().lower(), source)))
        matches = [match for match in matches if match]
        if not matches:
            continue
        replacement, category, support, confidence = max(matches, key=lambda item: (item[3], item[2]))
        if mode == "guarded" and (support < 3 or confidence < .75
                                  or len({match[0] for match in matches}) > 1
                                  or (original.isupper() and original != "I")):
            continue
        if original[:1].isupper():
            replacement = replacement.capitalize()
        explanation = "This neighboring word and correction recur together in the annotated training data."
        yield Edit(*token.span(), original, replacement, categories[category], explanation)


def analyze_sentence(sentence, mode="guarded"):
    edits = []
    for rule, pattern in PATTERNS:
        if mode == "guarded" and not rule.guarded:
            continue
        for match in pattern.finditer(sentence):
            start, end = match.span(rule.group)
            if (mode == "guarded" and rule.category == AGREEMENT
                    and re.search(r"\b(?:if|wish(?:es|ed)?)\s*$", sentence[:match.start()], re.I)
                    and match[rule.group].lower() == "were"):
                continue
            # Prefer the earlier, more specific rule when spans overlap.
            if any(start < edit.end and edit.start < end for edit in edits):
                continue
            original = sentence[start:end]
            replacement = replacement_for(rule, match, sentence)
            if original != replacement:
                edits.append(Edit(start, end, original, replacement, rule.category, rule.explanation))

    for edit in learned_edits(sentence, mode):
        if not any(edit.start < accepted.end and accepted.start < edit.end for accepted in edits):
            edits.append(edit)

    output, previous, details = [], 0, []
    corrected_length = 0
    for edit in sorted(edits, key=lambda item: item.start):
        preceding = sentence[previous:edit.start]
        corrected_length += len(preceding)
        output.extend((preceding, edit.replacement))
        details.append({**asdict(edit), "corrected_start": corrected_length,
                        "corrected_end": corrected_length + len(edit.replacement)})
        corrected_length += len(edit.replacement)
        previous = edit.end
    output.append(sentence[previous:])
    categories = list(dict.fromkeys(edit["category"] for edit in details))
    return {"original": sentence, "corrected": "".join(output), "errors": details,
            "error_category": ", ".join(categories) if categories else None}


def analyze_text(text, mode="guarded"):
    segmenter = pysbd.Segmenter(language="en", clean=False, char_span=True)
    previous = 0
    pieces, results = [], []
    for segment in segmenter.segment(text):
        raw = text[segment.start:segment.end]
        sentence = raw.strip()
        if not sentence:
            continue
        start = segment.start + len(raw) - len(raw.lstrip())
        end = start + len(sentence)
        result = analyze_sentence(sentence, mode)
        pieces.extend((text[previous:start], result["corrected"]))
        results.append(result)
        previous = end
    pieces.append(text[previous:])
    return {"original_text": text, "corrected_text": "".join(pieces), "results": results}

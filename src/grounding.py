"""Number-grounding checks. Every number in an answer must appear in the selected facts (or in the question).
Limits: this does not prove an explanation is right in meaning; invented causes without numbers pass (flagged for review)."""
import re

_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
_BAD_UNITS = ["لتر", "متر مكعب", "م3", "جنيه", "طن", "فدان", "m3", "liter"]
_CROP_KW = {"wheat": ["قمح", "wheat"], "rice": ["أرز", "ارز", "رز", "rice"]}
_BETTER = ["أحسن من الثبات", "افضل من الثبات", "أفضل من الثبات", "يغلب الثبات", "beats persistence"]
_NEG = ["متقولش", "مش أحسن", "مش افضل", "مش أفضل", "ما نقدرش", "لا يثبت", "غلبت", "غلب SVR", "مش أحسن"]


def normalize(t):
    return t.translate(_AR)


def numbers_in(text):
    text = re.sub(r"(?m)^\s*[-*]?\s*\d+[.)]\s", " ", normalize(text))
    return _NUM.findall(text)


def _tokens(facts):
    return set(numbers_in(" ".join(f["text"] for f in facts)))


def check_answer(answer, facts, question=""):
    allowed = _tokens(facts) | set(numbers_in(question))
    bad = [t for t in numbers_in(answer) if t not in allowed]
    return (not bad), bad


def semantic_check(answer, facts, question=""):
    """Per line: if the line names exactly one crop, its numbers must come from that crop's facts or crop-neutral facts;
    units absent from the facts (liters, m3, money, tons, feddan) are rejected."""
    problems = []
    q_crops = [c for c, ws in _CROP_KW.items() if any(w in question.lower() for w in ws)]
    for line in [l for l in answer.split("\n") if l.strip()]:
        low = line.lower()
        crops = [c for c, ws in _CROP_KW.items() if any(w in low for w in ws)] or q_crops
        denies = any(n in low for n in ["مش ", "مفيش", "ما ", "غير متاح", "مش متاح", "لا "])
        for u in _BAD_UNITS:
            if u in low and u not in question.lower() and not denies:
                problems.append(f"unit not in facts: {u}")
        if len(crops) == 1:
            pool = _tokens([f for f in facts if f["crop"] in (None, crops[0])])
            for t in numbers_in(line):
                if t not in pool and t not in set(numbers_in(question)):
                    problems.append(f"number {t} is not a fact of crop {crops[0]}")
    return problems

"""Number-grounding check: every number in an answer must be traceable to the facts pack (or the user's own question)."""
import re

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


def normalize(text):
    return text.translate(_AR_DIGITS)


def numbers_in(text):
    text = re.sub(r"(?m)^\s*[-*]?\s*\d+[.)]\s", " ", normalize(text))  # list numerals are not values
    return [t for t in _NUM.findall(text)]


def _matches(tok, values):
    x = float(tok)
    dec = len(tok.split(".")[1]) if "." in tok else 0
    for v in values:
        if v is None:
            continue
        if round(v, dec) == round(x, dec) or abs(abs(v) - abs(x)) < 1e-9:
            return True
        # tolerate abs value (CI endpoints written without the sign)
        if round(abs(v), dec) == round(abs(x), dec):
            return True
    return False


def check_answer(answer, facts, question=""):
    """Return (ok, ungrounded_numbers). Numbers also present in the question or in fact texts (dates, counts) are accepted."""
    values = [f["value"] for f in facts]
    fact_text = normalize(" ".join(f["text"] for f in facts))
    fact_tokens = set(_NUM.findall(fact_text))
    q_tokens = set(numbers_in(question))
    bad = []
    for tok in numbers_in(answer):
        if tok in q_tokens or tok in fact_tokens or _matches(tok, values):
            continue
        # dates like 2025-04-28 are tokenized as 2025, -04, -28: accept if the fact text has them
        if tok.lstrip("-") in fact_tokens or tok.lstrip("-").lstrip("0") in {t.lstrip("0") for t in fact_tokens}:
            continue
        bad.append(tok)
    return (not bad), bad


# ---- semantic checks (still heuristic; see README for limits) ----
_CROP_KW = {"wheat": ["قمح", "القمح", "wheat"], "rice": ["أرز", "ارز", "الأرز", "الارز", "رز", "rice"]}
_METHOD_KW = {"persistence": ["الثبات", "persistence"], "trailing7": ["آخر 7", "اخر 7", "trailing"],
              "stage_mean": ["متوسط مرحلة", "stage"], "lgbm_direct": ["lightgbm مباشر", "lgbm مباشر"],
              "lgbm_residual": ["lightgbm على فرق", "lgbm على فرق"], "ridge_residual": ["ridge"]}
_CONSTANTS = ["آخر 7 أيام", "آخر 7", "فترة ثقة 95%", "ثقة 95%", "95%", "Kc × ET0", "Kc x ET0"]
_BAD_UNITS = ["%", "٪", "لتر", "متر مكعب", "م3", "جنيه", "طن", "فدان", "m3", "liter"]
_BETTER = ["أحسن من الثبات", "افضل من الثبات", "أفضل من الثبات", "يغلب الثبات", "better than persistence", "beats persistence"]


def _kw(text, table):
    t = text.lower()
    return [k for k, ws in table.items() if any(w in t for w in ws)]


def semantic_check(answer, facts, question=""):
    """Per-line checks: (1) a number must match a fact of the crop named in that line (or in the question when the line names none),
    and of the method named in that line; (2) units the facts never use (%, liters, m3, money) are rejected;
    (3) 'ML beats persistence' claims are rejected when the facts show persistence has the lower overall MAE for that crop.
    Returns list of problem strings (empty = pass)."""
    problems = []
    q_crops = _kw(question, _CROP_KW)
    for line in [l for l in answer.replace("؟", "؟\n").split("\n") if l.strip()]:
        line = re.sub(r"^\s*[-*]?\s*\d+[.)]\s", " ", line)  # list numerals are not values
        for const in _CONSTANTS:  # fixed phrases of the facts templates, not result values
            line = line.replace(const, " ")
        crops = _kw(line, _CROP_KW) or q_crops
        methods = _kw(line, _METHOD_KW)
        for u in _BAD_UNITS:
            if u in line.lower() and u not in normalize(question).lower():
                problems.append(f"unit not in facts: {u}")
        for tok in numbers_in(line):
            if tok in set(numbers_in(question)):
                continue
            crop_facts = [f for f in facts if f["value"] is not None and (not crops or f["crop"] in crops)]
            if _is_date_or_count(tok, facts):
                continue
            if methods:
                pool = [f for f in crop_facts if any(f["id"].endswith("." + m) for m in methods)]
                if not _matches(tok, [f["value"] for f in pool]):
                    problems.append(f"number {tok} is not a fact of method {methods} / crop {crops}")
            elif not _matches(tok, [f["value"] for f in crop_facts]):
                problems.append(f"number {tok} is not a fact of crop {crops}")
        negated = any(n in line for n in ["متقولش", "متولش", "ومتولش", "ما تقولش", "مش أحسن", "مش افضل", "مش أفضل", "ما نقدرش", "مينفعش", "لا يثبت", "مش مؤكد أن"])
        if any(b in line.lower() for b in _BETTER) and not negated:
            for c in crops:
                best = min(((f["value"], f["id"].split(".")[-1]) for f in facts
                            if f["id"].startswith(f"{c}.overall.MAE.")))[1]
                if best == "persistence":
                    problems.append(f"claims ML beats persistence for {c} but persistence has lowest overall MAE")
    return problems


def _is_date_or_count(tok, facts):
    """Whole-token match against integer facts (counts) and date parts in fact texts."""
    t = tok.lstrip("-")
    for f in facts:
        if f["kind"] == "count" and f["value"] is not None and t == str(int(f["value"])):
            return True
        if "إلى" in f["text"] and f["kind"] == "count":
            for d in re.findall(r"\d{4}-\d{2}-\d{2}", normalize(f["text"])):
                if t in d.split("-") or t.lstrip("0") in [p.lstrip("0") for p in d.split("-")]:
                    return True
    return False

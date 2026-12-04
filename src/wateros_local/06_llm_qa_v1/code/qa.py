"""Grounded Arabic Q&A over WATER OS evaluation results.
Flow: pick facts -> prompt the LLM with ONLY those facts -> check every number in the answer against the facts ->
if any number is not grounded, drop the LLM answer and return the deterministic fact lines instead (flagged)."""
from facts import load_facts, facts_for, CROP_AR
import re
from grounding import check_answer, semantic_check

SYSTEM = (
    "أنت مساعد لمشروع WATER OS. جاوب بالعربي المصري المبسط. استخدم فقط الحقائق الموجودة في قسم الحقائق. "
    "ممنوع تخترع أي رقم أو تحسبه بنفسك أو تضيف أرقام من خارج الحقائق. لو السؤال محتاج حاجة مش موجودة في الحقائق "
    "(مثل توزيع المياه أو كميات الري)، قول إنها لسه مش متاحة. متقولش إن التعلم الآلي أحسن من الثبات إلا لو الحقائق تقول كده بوضوح، "
    "وانتبه لفترات الثقة اللي بتشمل الصفر."
)


def build_prompt(question, facts):
    lines = "\n".join(f"- [{f['id']}] {f['text']}" for f in facts if f["text"])
    return f"الحقائق:\n{lines}\n\nالسؤال: {question}\nالإجابة:"


FLUFF = ["ممتاز", "قوية", "قوي", "رائع", "يا باشمهندس", "يا هندسة", "أهلاً", "أهلا"]  # evaluative words / greetings not in facts
CAUSE_Q = re.compile(r"(^|\s)(ليه|ليش|لماذا|why|سبب|بسبب ايه|بسبب إيه)(\s|$|؟|\?)", re.I)
NO_CROP_OK = ["حدود", "limit", "عيوب", "optimizer", "اوبتيمايزر", "توزيع", "لتر", "allocation", "اروي", "أروي"]


def _has_crop(q):
    return len(facts_for(q, [{"crop": "wheat", "id": "a"}, {"crop": "rice", "id": "b"}])) == 1


def route(question):
    """Deterministic pre-router (no LLM call). Returns 'cause', 'clarify' or None."""
    q = question.lower()
    if any(w in q for w in ["optimizer", "اوبتيمايزر", "توزيع", "لتر", "allocation", "اروي", "أروي"]):
        return None  # refusal handled by the LLM/mock with the allocation fact
    if CAUSE_Q.search(q):
        return "cause"
    if not _has_crop(q) and not any(w in q for w in NO_CROP_OK):
        return "clarify"
    return None


CAUSAL = ["بسبب", "لأن", "عشان", "يرجع", "السبب", "نتيجة", "because", "due to"]


def ask(question, provider, facts=None):
    facts = facts if facts is not None else load_facts()
    sel = facts_for(question, facts)
    r = route(question)
    if r == "clarify":
        return {"answer": "تقصد القمح ولا الأرز؟ النتائج منفصلة لكل محصول، فقولي أيهما وأجاوبك.", "grounded": True,
                "needs_review": False, "routed": "clarify", "semantic_problems": [], "ungrounded_numbers": [], "fallback": False}
    if r == "cause":
        crops = [c for c in ("wheat", "rice") if any(f["crop"] == c for f in sel) and _has_crop(question)] or []
        lines = "\n".join(f["text"] for f in sel if f["kind"] == "mae" and (not crops or f["crop"] in crops))
        return {"answer": "تحليل الأسباب مش موجود في النتائج المسجلة، فمقدرش أقولك ليه. اللي ثابت هو الأرقام دي:\n" + lines
                + "\nوحدود التقييم: " + [f for f in sel if f["id"] == "scope.note"][0]["text"],
                "grounded": True, "needs_review": False, "routed": "cause", "semantic_problems": [], "ungrounded_numbers": [], "fallback": False}
    prompt = build_prompt(question, sel)
    raw = provider(SYSTEM, prompt, facts=sel, question=question)
    ok, bad = check_answer(raw, sel, question)
    sem = semantic_check(raw, sel, question)
    review = [w for w in CAUSAL + FLUFF if w in raw]  # explanations beyond the facts cannot be machine-checked
    if ok and not sem:
        return {"needs_review": bool(review), "review_words": review, "answer": raw, "grounded": True, "ungrounded_numbers": [], "semantic_problems": [], "fallback": False}
    fb = "\n".join(f["text"] for f in sel if f["text"] and f["kind"] in ("mae", "limit"))
    return {"answer": "الإجابة المولّدة اتلغت لأن فيها رقم أو ادعاء مش مطابق للنتائج. دي الحقائق المسجلة:\n" + fb,
            "grounded": False, "ungrounded_numbers": bad, "semantic_problems": sem, "fallback": True, "rejected_answer": raw}

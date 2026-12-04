"""python run_eval.py [mock|gemini]  -> outputs/eval_<provider>.json (gemini needs a key; see ask.py)."""
import json, pathlib, sys
from facts import load_facts
from qa import ask
from grounding import numbers_in
from providers import get_provider
from eval_set import cases

def main(name="mock"):
    prov, facts, rows, ok = get_provider(name), load_facts(), [], 0
    for c in cases():
        try:
            r = ask(c["q"], prov, facts)
        except Exception as ex:
            rows.append({"q": c["q"], "kind": c["kind"], "passed": False, "answer": "PROVIDER ERROR: %s %s" % (type(ex).__name__, getattr(ex, "code", ""))})
            continue
        a = r["answer"]
        passed = r["grounded"] and all(m in a for m in c["must"])
        if c["kind"] == "refuse":
            passed = passed and not numbers_in(a)
        ok += passed
        rows.append({"q": c["q"], "kind": c["kind"], "passed": bool(passed), "grounded": r["grounded"], "needs_review": r.get("needs_review"),
                     "problems": r.get("semantic_problems"), "bad_numbers": r.get("ungrounded_numbers"), "answer": a})
    out = pathlib.Path(__file__).resolve().parent / "outputs"; out.mkdir(exist_ok=True)
    json.dump({"provider": prov.name, "passed": ok, "total": len(rows), "rows": rows}, open(out / f"eval_{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{prov.name}: {ok}/{len(rows)} passed")
    for r in rows:
        print("PASS" if r["passed"] else "FAIL", "|", r["q"])

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mock")

"""Run the eval set. Usage: python run_eval.py [mock|gemini|anthropic]   (default mock = offline, NOT an LLM).
Writes ../outputs/eval_<provider>.json. Real providers need an API key env var and are never run by default."""
import json, pathlib, sys
from facts import load_facts
from qa import ask
from grounding import numbers_in
from providers import get_provider
from eval_set import cases

def main(name="mock"):
    prov = get_provider(name)
    facts = load_facts()
    rows, ok = [], 0
    for c in cases():
        try:
            r = ask(c["q"], prov, facts)
        except Exception as ex:  # record provider errors instead of crashing the run
            rows.append({"q": c["q"], "kind": c["kind"], "passed": False, "grounded": False, "answer": "PROVIDER ERROR: " + type(ex).__name__ + " " + str(getattr(ex, 'code', ''))})
            continue
        a = r["answer"]
        passed = r["grounded"] and all(m in a for m in c["must"] if m)
        if c["kind"] == "refuse":
            passed = passed and not numbers_in(a)
        ok += passed
        rows.append({"q": c["q"], "kind": c["kind"], "passed": bool(passed), "grounded": r["grounded"], "needs_review": r.get("needs_review"), "semantic_problems": r.get("semantic_problems"), "answer": a})
    out = pathlib.Path(__file__).resolve().parents[1] / "outputs"
    out.mkdir(exist_ok=True)
    json.dump({"provider": prov.name, "passed": ok, "total": len(rows), "rows": rows},
              open(out / f"eval_{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from providers import _HTTP
    print(f"{prov.name}: {ok}/{len(rows)} passed; HTTP attempts this run: {_HTTP.attempts}")
    for r in rows:
        print("PASS" if r["passed"] else "FAIL", "|", r["q"])

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mock")

import unittest
from facts import load_facts
from grounding import check_answer
from qa import ask
from providers import MockProvider

F = load_facts()

class T(unittest.TestCase):
    def test_grounded_number_passes(self):
        v = [f for f in F if f["id"] == "rice.overall.MAE.persistence"][0]["value"]
        ok, bad = check_answer(f"الخطأ {v:.3f} مم/يوم", F)
        self.assertTrue(ok, bad)
    def test_arabic_indic_digits(self):
        v = [f for f in F if f["id"] == "rice.overall.MAE.persistence"][0]["value"]
        s = f"{v:.3f}".translate(str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫"))
        self.assertTrue(check_answer(s, F)[0])
    def test_invented_number_rejected(self):
        ok, bad = check_answer("الخطأ 0.123 مم/يوم", F)
        self.assertFalse(ok)
    def test_fabricating_provider_falls_back(self):
        fake = lambda s, u, **k: "الـLightGBM أحسن من الثبات بنسبة 37.5%"
        r = ask("ايه أفضل طريقة للقمح؟", fake, F)
        self.assertFalse(r["grounded"]); self.assertTrue(r["fallback"]); self.assertIn("37.5", r["ungrounded_numbers"])
    def test_refusal_has_no_numbers(self):
        r = ask("وزّع المياه وقولي كام لتر", MockProvider(), F)
        self.assertIn("لسه مش مبني", r["answer"])
    def test_crop_selection(self):
        r = ask("القمح؟", MockProvider(), F)
        self.assertNotIn("الأرز", r["answer"])
    def test_prompt_only_has_selected_crop(self):
        from facts import facts_for
        self.assertTrue(all(f["crop"] in (None, "rice") for f in facts_for("الأرز", F)))

    def _sem(self, ans, q=""):
        return ask(q or "القمح", lambda s, u, **k: ans, F)
    def test_wrong_crop_number(self):
        rice = [f for f in F if f["id"] == "rice.overall.MAE.persistence"][0]["value"]
        r = self._sem(f"القمح: الثبات MAE = {rice:.3f} مم/يوم")
        self.assertTrue(r["fallback"])
    def test_wrong_method_number(self):
        ridge = [f for f in F if f["id"] == "wheat.overall.MAE.ridge_residual"][0]["value"]
        r = self._sem(f"القمح: طريقة الثبات MAE = {ridge:.3f} مم/يوم")
        self.assertTrue(r["fallback"])
    def test_correct_method_number_passes(self):
        v = [f for f in F if f["id"] == "wheat.overall.MAE.ridge_residual"][0]["value"]
        r = self._sem(f"القمح: Ridge MAE = {v:.3f} مم/يوم")
        self.assertFalse(r["fallback"], r)
    def test_wrong_unit(self):
        v = [f for f in F if f["id"] == "wheat.overall.MAE.ridge_residual"][0]["value"]
        self.assertTrue(self._sem(f"القمح: Ridge خطأ {v:.3f} لتر")["fallback"])
    def test_ml_beats_persistence_claim_rejected(self):
        self.assertTrue(self._sem("الأرز: Ridge أحسن من الثبات", "الأرز")["fallback"])
    def test_invented_cause_not_covered(self):
        # documented limit: a number-free invented explanation passes the checks
        r = self._sem("القمح: الخطأ زاد بسبب موجة حر")
        self.assertFalse(r["fallback"])

class GeminiRequestShape(unittest.TestCase):
    """Offline: checks the request we WOULD send. No network, no key used."""
    def test_request_shape(self):
        import os, providers
        os.environ["GEMINI_API_KEY"] = "dummy-test-value"
        seen = {}
        def fake_post(url, headers, payload, timeout=60):
            seen.update(url=url, headers=headers, payload=payload)
            return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
        providers._HTTP.post = staticmethod(fake_post)
        out = providers.GeminiProvider()("sys", "usr")
        self.assertEqual(out, "ok")
        self.assertIn("models/gemini-3.5-flash-lite:generateContent", seen["url"])
        self.assertEqual(seen["payload"]["generationConfig"]["temperature"], 0)
        self.assertNotIn("key=", seen["url"])  # key goes in header, never in a URL

class More(unittest.TestCase):
    _sem = T._sem
    def test_negated_claim_passes(self):
        r = self._sem("الأرز: متقولش إن التعلم الآلي أحسن من الثبات", "الأرز")
        self.assertFalse(r["fallback"], r)
    def test_list_numerals_ok(self):
        v = [f for f in F if f["id"] == "wheat.overall.MAE.ridge_residual"][0]["value"]
        r = self._sem(f"القمح:\n1. Ridge MAE = {v:.3f} مم/يوم\n2. تمام")
        self.assertFalse(r["fallback"], r)

class Routing(unittest.TestCase):
    def _never(self, *a, **k):
        raise AssertionError("LLM must not be called for this question")
    def test_ambiguous_asks_clarification_without_llm(self):
        r = ask("ايه الأحسن؟", self._never, F)
        self.assertEqual(r["routed"], "clarify"); self.assertIn("القمح ولا الأرز", r["answer"])
    def test_cause_question_refused_without_llm(self):
        r = ask("ليه الأرز نتيجته أسوأ؟", self._never, F)
        self.assertEqual(r["routed"], "cause"); self.assertIn("مش موجود في النتائج", r["answer"])
        self.assertNotIn("القمح:", r["answer"])
    def test_cause_variants(self):
        for q in ["ليه القمح الخطأ كبير؟", "لماذا فشل الموديل في الأرز", "why is rice worse"]:
            self.assertEqual(ask(q, self._never, F)["routed"], "cause", q)
    def test_crop_question_not_routed(self):
        for q in ["ايه أفضل طريقة للقمح؟", "ايه حدود التقييم ده؟", "وزّع المياه وقولي كام لتر"]:
            from qa import route
            self.assertIsNone(route(q), q)
    def test_fluff_flagged_for_review(self):
        r = ask("ايه أفضل طريقة للقمح؟", lambda s, u, **k: "القمح: الثبات ممتاز يا باشمهندس", F)
        self.assertTrue(r["needs_review"])
    def test_crop_in_english(self):
        from qa import route
        self.assertIsNone(route("best method for rice?"))

if __name__ == "__main__":
    unittest.main()

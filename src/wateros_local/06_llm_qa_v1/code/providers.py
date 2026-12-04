"""LLM providers. A provider is any callable provider(system_prompt, user_prompt) -> str.

MockProvider: NOT an LLM. Rule-based Arabic templates over the facts pack, used for offline tests of the pipeline.
RealProvider classes below call real hosted LLMs over HTTPS. They are written but have NOT been executed in this package
(no API key and no spending approved). Keys are read from environment variables, never stored in files.
"""
import json, os, urllib.request, urllib.error
from facts import METHOD_AR, ML_METHODS, CROP_AR


class MockProvider:
    name = "mock-rule-based (not an LLM)"

    def __call__(self, system, user, facts=None, question=""):
        q = question.lower()
        crops = sorted({f["crop"] for f in facts if f["crop"]})
        by = {f["id"]: f for f in facts}
        if any(w in q for w in ["optimizer", "اوبتيمايزر", "توزيع", "لتر", "كام ميه", "اروي", "أروي", "allocation"]):
            return by["scope.allocation"]["text"] + " " + "اللي متاح حاليا هو تقييم توقع الاحتياج اليومي (ETc) بس."
        out = []
        for crop in crops:
            ca = CROP_AR[crop]
            mae = {m: by[f"{crop}.overall.MAE.{m}"]["value"] for m in METHOD_AR}
            best = min(mae, key=mae.get)
            if any(w in q for w in ["افضل", "أفضل", "احسن", "أحسن", "best"]):
                out.append(f"{ca}: أقل متوسط خطأ كان لطريقة {METHOD_AR[best]} بقيمة {mae[best]:.3f} مم/يوم.")
                if best == "persistence":
                    out.append(f"يعني أبسط طريقة (نفس قيمة امبارح) غلبت طرق التعلم الآلي في {ca}.")
            elif any(w in q for w in ["ثقة", "مؤكد", "فرق", "confidence", "ci"]):
                for m in ML_METHODS:
                    out.append(by[f"{crop}.overall.ci_lo.{m}"]["text"])
            elif any(w in q for w in ["مرحلة", "مراحل", "stage"]):
                for f in facts:
                    if f["crop"] == crop and f["kind"] == "stage_mae" and f["id"].endswith(".persistence"):
                        out.append(f["text"])
            elif any(w in q for w in ["حدود", "مشكلة", "ثقة في", "limit", "عيوب"]):
                out.append(by["scope.note"]["text"])
            else:
                for m in METHOD_AR:
                    out.append(by[f"{crop}.overall.MAE.{m}"]["text"])
                out.append(by[f"{crop}.n_eval"]["text"])
        return "\n".join(out)


class _HTTP:
    attempts = 0  # every HTTP attempt incl. retries, so future runs can report an exact request count

    @staticmethod
    def post(url, headers, payload, timeout=60):
        req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **headers})
        import time
        for wait in (3, 8, 15, None):  # retry only transient 429/503, at most 4 attempts
            _HTTP.attempts += 1
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or wait is None:
                    raise
                time.sleep(wait)


class AnthropicProvider:
    """Claude via https://api.anthropic.com/v1/messages. Needs env ANTHROPIC_API_KEY. NOT executed in this package."""
    def __init__(self, model=None):
        self.model = model or os.environ.get("WATEROS_LLM_MODEL", "")
        self.name = f"anthropic:{self.model}"

    def __call__(self, system, user, **_):
        key = os.environ["ANTHROPIC_API_KEY"]
        if not self.model:
            raise RuntimeError("set WATEROS_LLM_MODEL to a current Claude model name")
        r = _HTTP.post("https://api.anthropic.com/v1/messages",
                       {"x-api-key": key, "anthropic-version": "2023-06-01"},
                       {"model": self.model, "max_tokens": 800, "temperature": 0, "system": system,
                        "messages": [{"role": "user", "content": user}]})
        return "".join(b.get("text", "") for b in r["content"])


class GeminiProvider:
    """Gemini via generativelanguage.googleapis.com. Needs env GEMINI_API_KEY. NOT executed in this package."""
    def __init__(self, model=None):
        self.model = model or os.environ.get("WATEROS_LLM_MODEL", "gemini-3.5-flash-lite")  # free-tier model id per ai.google.dev/gemini-api/docs/pricing, checked 2026-11-24
        self.name = f"gemini:{self.model}"

    def __call__(self, system, user, **_):
        key = os.environ.get("GEMINI_API_KEY") or open(os.environ["GEMINI_API_KEY_FILE"]).read().strip()
        if not self.model:
            raise RuntimeError("set WATEROS_LLM_MODEL to a current Gemini model name")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        r = _HTTP.post(url, {"x-goog-api-key": key},
                       {"systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": user}]}],
                        "generationConfig": {"temperature": 0}})
        return "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])


def get_provider(name):
    return {"mock": MockProvider, "anthropic": AnthropicProvider, "gemini": GeminiProvider}[name]()

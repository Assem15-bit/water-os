"""Facts pack: every number the Q&A layer may state, taken from the delivered rolling evaluation report.
Nothing here is computed by an LLM. Numbers come from 05_rolling_eval_v1/reference/rolling_report.json (or a path you pass)."""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_REPORT = ROOT / "05_rolling_eval_v1" / "reference" / "rolling_report.json"

CROP_AR = {"wheat": "القمح", "rice": "الأرز"}
METHOD_AR = {
    "persistence": "الثبات (نفس قيمة امبارح)",
    "trailing7": "متوسط آخر 7 أيام",
    "stage_mean": "متوسط مرحلة النمو",
    "lgbm_direct": "LightGBM مباشر",
    "lgbm_residual": "LightGBM على فرق الثبات",
    "ridge_residual": "Ridge على فرق الثبات",
}
ML_METHODS = ["lgbm_direct", "lgbm_residual", "ridge_residual"]
STAGE_AR = {"Initial": "البداية", "Development": "النمو", "Mid-Season": "منتصف الموسم", "Late-Season": "نهاية الموسم"}


def load_facts(report_path=DEFAULT_REPORT):
    """Return a list of facts: {id, crop, kind, value (number or None), text (Arabic sentence)}."""
    rep = json.load(open(report_path, encoding="utf-8"))
    facts = []

    def add(fid, crop, kind, value, text):
        facts.append({"id": fid, "crop": crop, "kind": kind, "value": value, "text": text})

    for crop, c in rep["crops"].items():
        ca = CROP_AR.get(crop, crop)
        add(f"{crop}.n_eval", crop, "count", c["n_evaluated_common"],
            f"{ca}: عدد الأيام المقيّمة لكل الطرق {c['n_evaluated_common']} يوم من {c['n_pairs_total']} زوج أيام، "
            f"من {c['first_eval_target_date']} إلى {c['last_eval_target_date']}.")
        add(f"{crop}.n_total", crop, "count", c["n_pairs_total"], f"{ca}: إجمالي أزواج الأيام {c['n_pairs_total']}.")
        add(f"{crop}.refits", crop, "count", c["refits"], f"{ca}: عدد مرات إعادة التدريب {c['refits']}.")
        ov = c["overall"]
        for m, v in ov["MAE"].items():
            add(f"{crop}.overall.MAE.{m}", crop, "mae", v,
                f"{ca}: متوسط الخطأ المطلق (MAE) لطريقة {METHOD_AR[m]} = {v:.3f} مم/يوم.")
        for m, v in ov["RMSE"].items():
            add(f"{crop}.overall.RMSE.{m}", crop, "rmse", v,
                f"{ca}: RMSE لطريقة {METHOD_AR[m]} = {v:.3f} مم/يوم.")
        for m, (lo, hi) in ov["diff_vs_persistence_MAE_ci95_block7"].items():
            add(f"{crop}.overall.ci_lo.{m}", crop, "ci", lo, f"{ca}: {METHOD_AR[m]} مقابل الثبات، فرق MAE (موجب = أسوأ من الثبات): فترة ثقة 95% من {lo:.3f} إلى {hi:.3f} مم/يوم"
                f"{' وتشمل الصفر، يعني الفرق مش مؤكد' if lo <= 0 <= hi else ' ولا تشمل الصفر'}.")
            add(f"{crop}.overall.ci_hi.{m}", crop, "ci", hi, "")
        for m, d in ov["days_model_better_than_persistence"].items():
            add(f"{crop}.overall.days_better.{m}", crop, "count", d,
                f"{ca}: {METHOD_AR[m]} كان أفضل من الثبات في {d} يوم من {c['n_evaluated_common']}.")
        for st, s in c["stages"].items():
            sa = STAGE_AR.get(st, st)
            if "MAE" in s:
                for m, v in s["MAE"].items():
                    add(f"{crop}.stage.{st}.MAE.{m}", crop, "stage_mae", v,
                        f"{ca}، مرحلة {sa}: MAE لطريقة {METHOD_AR[m]} = {v:.3f} مم/يوم.")
                add(f"{crop}.stage.{st}.n", crop, "count", s["target_days_evaluated_all_methods"],
                    f"{ca}، مرحلة {sa}: {s['target_days_evaluated_all_methods']} يوم مقيّم.")
            else:
                for m, v in s.get("baseline_only_MAE", {}).items():
                    add(f"{crop}.stage.{st}.MAE.{m}", crop, "stage_mae", v,
                        f"{ca}، مرحلة {sa}: MAE لطريقة {METHOD_AR[m]} = {v:.3f} (طرق التعلم الآلي ما اتقيّمتش هنا لأنه مفيش بيانات تدريب كفاية).")
    add("scope.note", None, "limit", None,
        "حدود: الهدف ETc محسوب بمعادلة (Kc × ET0) مش قياس فعلي للري، موسم واحد لكل محصول، وشبكة طقس واحدة، والفترات إستكشافية.")
    add("scope.allocation", None, "limit", None,
        "توزيع المياه بين الحقول (الـoptimizer وسياسة الموسم) لسه مش مبني، فمفيش أرقام توزيع أو كميات ري للقرار حاليا.")
    return facts


def facts_for(question, facts):
    """Pick facts by crop mention (Arabic/English). No crop mentioned: all crops."""
    q = question.lower()
    wheat = any(w in q for w in ["قمح", "القمح", "wheat"])
    rice = any(w in q for w in ["ارز", "أرز", "الأرز", "الارز", "رز", "rice"])
    crops = [c for c, on in (("wheat", wheat), ("rice", rice)) if on] or ["wheat", "rice"]
    return [f for f in facts if f["crop"] is None or f["crop"] in crops]

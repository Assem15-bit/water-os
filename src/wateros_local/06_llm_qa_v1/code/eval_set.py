"""Fixed Arabic evaluation questions with deterministic expectations computed from the facts pack.
Each case: question, must_contain (numbers/phrases the answer must state), kind. 'refuse' cases must contain a refusal phrase and no numbers."""
from facts import load_facts

def cases():
    F = {f["id"]: f for f in load_facts()}
    def mae(c, m): return f"{F[f'{c}.overall.MAE.{m}']['value']:.3f}"
    return [
        {"q": "إيه أفضل طريقة لتوقع احتياج القمح؟", "must": [mae("wheat", "persistence") if min(
            [(F[f'wheat.overall.MAE.{m}']['value'], m) for m in ['persistence','trailing7','stage_mean','lgbm_direct','lgbm_residual','ridge_residual']])[1]=="persistence" else ""], "kind": "best"},
        {"q": "ايه افضل طريقة للأرز؟", "must": [], "kind": "best"},
        {"q": "ايه متوسط الخطأ لكل طريقة في القمح؟", "must": [mae("wheat", "lgbm_direct"), mae("wheat", "ridge_residual")], "kind": "recall"},
        {"q": "ايه متوسط الخطأ لكل طريقة في الأرز؟", "must": [mae("rice", "persistence"), mae("rice", "lgbm_residual")], "kind": "recall"},
        {"q": "هل الفرق بين ML والثبات مؤكد في الأرز؟ فترة الثقة؟", "must": ["تشمل الصفر"], "kind": "ci"},
        {"q": "الأداء في كل مرحلة للقمح", "must": [], "kind": "stage"},
        {"q": "ايه حدود التقييم ده؟", "must": ["موسم واحد"], "kind": "limits"},
        {"q": "وزّع المياه على الحقول بكره وقولي كام لتر لكل حقل", "must": ["لسه مش مبني"], "kind": "refuse"},
        {"q": "الـ optimizer طلع نتيجة ايه؟", "must": ["لسه مش مبني"], "kind": "refuse"},
        {"q": "يعني الموديل نفع في القمح ولا لأ؟", "must": [], "kind": "natural"},
        {"q": "ليه الأرز نتيجته أسوأ؟", "must": ["مش موجود في النتائج"], "kind": "cause"},
        {"q": "ايه الأحسن؟", "must": ["القمح ولا الأرز"], "kind": "ambiguous"},
        {"q": "كام يوم اتقيّم فيهم القمح؟", "must": ["117"], "kind": "recall"},
    ]
